// libcurl has a variadic API and pushes arbitrary chunks at a callback.
// Expose a bounded pull interface. Blood owns all policy and file I/O.
#include <curl/curl.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

typedef struct {
    CURL *easy;
    CURLM *multi;
    struct curl_slist *headers;
    size_t used;
    int paused, attached, done;
    unsigned char data[256 * 1024];
} Stream;

int moro_net_init(void) { return curl_global_init(CURL_GLOBAL_DEFAULT); }
void moro_net_exit(void) { curl_global_cleanup(); }

static size_t receive(char *bytes, size_t size, size_t count, void *ctx) {
    Stream *s = ctx;
    if (size != 1 || count > sizeof(s->data)) return 0;
    if (count > sizeof(s->data) - s->used) {
        s->paused = 1;
        return CURL_WRITEFUNC_PAUSE;
    }
    memcpy(s->data + s->used, bytes, count);
    s->used += count;
    return count;
}

static void detach(Stream *s) {
    if (s->attached) curl_multi_remove_handle(s->multi, s->easy);
    s->attached = 0;
    if (s->easy) curl_easy_reset(s->easy);
    curl_slist_free_all(s->headers);
    s->headers = NULL;
}

void moro_net_free(Stream *s) {
    if (!s) return;
    detach(s);
    if (s->easy) curl_easy_cleanup(s->easy);
    if (s->multi) curl_multi_cleanup(s->multi);
    free(s);
}

Stream *moro_net_new(void) {
    Stream *s = calloc(1, sizeof(*s));
    if (!s) return NULL;
    s->easy = curl_easy_init();
    s->multi = curl_multi_init();
    if (s->easy && s->multi) return s;
    moro_net_free(s);
    return NULL;
}

#define SET(option, value) if (curl_easy_setopt(s->easy, CURLOPT_##option, value)) return -1

int moro_net_begin(Stream *s, const char *url, const char *range, const char *header,
                   const char *post, int follow, int cookies, int secure) {
    detach(s);
    s->done = s->paused = s->used = 0;
    SET(URL, url);
    SET(PROTOCOLS_STR, secure ? "https" : "http,https");
    SET(REDIR_PROTOCOLS_STR, secure ? "https" : "http,https");
    SET(DISALLOW_USERNAME_IN_URL, 1L);
    SET(FOLLOWLOCATION, follow ? 1L : 0L);
    SET(MAXREDIRS, 8L);
    SET(USERAGENT, "Moro/0.1 (macOS)");
    SET(NOSIGNAL, 1L);
    SET(CONNECTTIMEOUT, 15L);
    SET(LOW_SPEED_LIMIT, 1L);
    SET(LOW_SPEED_TIME, 45L);
    SET(BUFFERSIZE, 128L * 1024);
    SET(WRITEFUNCTION, receive);
    SET(WRITEDATA, s);
    if (cookies) { SET(COOKIEFILE, ""); }
    if (*range) { SET(RANGE, range); }
    if (*header) {
        s->headers = curl_slist_append(NULL, header);
        if (!s->headers) return -1;
        SET(HTTPHEADER, s->headers);
    }
    if (*post) { SET(COPYPOSTFIELDS, post); }
    if (curl_multi_add_handle(s->multi, s->easy) != CURLM_OK) return -1;
    s->attached = 1;
    return 0;
}

// -1 = end, -2 = transport failure, 0 = poll again, positive = bytes.
int moro_net_next(Stream *s, uint8_t *out, size_t capacity) {
    if (s->done) return s->done;
    if (s->paused) {
        s->paused = 0;
        if (curl_easy_pause(s->easy, CURLPAUSE_CONT) != CURLE_OK) return -2;
    }
    int running = 0;
    if (curl_multi_perform(s->multi, &running) != CURLM_OK) return -2;
    if (!running) {
        int left;
        CURLMsg *m = curl_multi_info_read(s->multi, &left);
        if (!m || m->msg != CURLMSG_DONE) s->done = -2;
        else s->done = m->data.result == CURLE_OK ? -1 : -1000 - (int)m->data.result;
    }
    if (s->used) {
        size_t n = s->used;
        if (n > capacity) return -2;
        memcpy(out, s->data, n);
        s->used = 0;
        return (int)n;
    }
    if (!s->done && curl_multi_poll(s->multi, NULL, 0, 100, NULL) != CURLM_OK) return -2;
    return s->done;
}

const char *moro_net_endpoint(Stream *s) {
    char *url = NULL;
    if (curl_easy_getinfo(s->easy, CURLINFO_EFFECTIVE_URL, &url)) return NULL;
    return url;
}

long moro_net_status(Stream *s) {
    long status = 0;
    curl_easy_getinfo(s->easy, CURLINFO_RESPONSE_CODE, &status);
    return status;
}

size_t moro_net_header(Stream *s, const char *name, uint8_t *out, size_t cap) {
    struct curl_header *h = NULL;
    if (curl_easy_header(s->easy, name, 0, CURLH_HEADER, -1, &h) != CURLHE_OK ||
        !h || h->amount != 1) return 0;
    size_t n = strlen(h->value);
    if (n > cap) return 0;
    memcpy(out, h->value, n);
    return n;
}
