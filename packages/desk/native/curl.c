// libcurl has a variadic API and pushes arbitrary chunks at a callback.
// Expose a bounded pull interface. Blood owns all policy and file I/O.
#include <curl/curl.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

// A worker can drive several bounded responses with one curl poll.
// Handles remain on that worker; each owns one reference to the pool.
typedef struct {
    CURLM *multi;
    unsigned refs;
} Pool;

typedef struct {
    CURL *easy;
    Pool *pool;
    struct curl_slist *headers;
    size_t used, head, capacity;
    int paused, attached, done;
    unsigned char *target;
    unsigned char data[];
} Stream;

int moro_net_init(void) { return curl_global_init(CURL_GLOBAL_DEFAULT); }
void moro_net_exit(void) { curl_global_cleanup(); }

static size_t receive(char *bytes, size_t size, size_t count, void *ctx) {
    Stream *s = ctx;
    if (size != 1 || count > s->capacity) return 0;
    if (count > s->capacity - s->used) {
        s->paused = 1;
        return CURL_WRITEFUNC_PAUSE;
    }
    memcpy(s->target + s->used, bytes, count);
    s->used += count;
    return count;
}

static void detach(Stream *s) {
    if (s->attached) curl_multi_remove_handle(s->pool->multi, s->easy);
    s->attached = 0;
    if (s->easy) curl_easy_reset(s->easy);
    curl_slist_free_all(s->headers);
    s->headers = NULL;
}

void moro_net_free(Stream *s) {
    if (!s) return;
    detach(s);
    if (s->easy) curl_easy_cleanup(s->easy);
    if (!--s->pool->refs) {
        curl_multi_cleanup(s->pool->multi);
        free(s->pool);
    }
    free(s);
}

static Stream *make_stream(Pool *pool, size_t capacity) {
    if (capacity < CURL_MAX_WRITE_SIZE || capacity > 8 * 1024 * 1024) return NULL;
    Stream *s = calloc(1, sizeof(*s) + capacity);
    if (!s) return NULL;
    s->capacity = capacity;
    s->target = s->data;
    s->pool = pool;
    s->easy = curl_easy_init();
    if (!s->easy) { free(s); return NULL; }
    pool->refs++;
    return s;
}

Stream *moro_net_new(void) {
    Pool *pool = calloc(1, sizeof(*pool));
    if (!pool) return NULL;
    pool->multi = curl_multi_init();
    if (!pool->multi) { free(pool); return NULL; }
    // Separate connections for concurrent streams, even on HTTP/2 hosts.
    // Keep at most eight storage connections and one API connection per pool.
    if (curl_multi_setopt(pool->multi, CURLMOPT_PIPELINING, CURLPIPE_NOTHING) != CURLM_OK ||
        curl_multi_setopt(pool->multi, CURLMOPT_MAXCONNECTS, 9L) != CURLM_OK) {
        curl_multi_cleanup(pool->multi);
        free(pool);
        return NULL;
    }
    Stream *s = make_stream(pool, 256 * 1024);
    if (!s) { curl_multi_cleanup(pool->multi); free(pool); }
    return s;
}

Stream *moro_net_peer(Stream *parent, size_t capacity) {
    return make_stream(parent->pool, capacity);
}

#define SET(option, value) if (curl_easy_setopt(s->easy, CURLOPT_##option, value)) return -1

int moro_net_begin(Stream *s, const char *url, const char *range, const char *header,
                   const char *post, int follow, int cookies, int secure) {
    detach(s);
    s->done = s->paused = s->used = s->head = 0;
    SET(URL, url);
    SET(PRIVATE, s);
    SET(PROTOCOLS_STR, secure ? "https" : "http,https");
    SET(REDIR_PROTOCOLS_STR, secure ? "https" : "http,https");
    SET(DISALLOW_USERNAME_IN_URL, 1L);
    SET(FOLLOWLOCATION, follow ? 1L : 0L);
    SET(MAXREDIRS, 8L);
    SET(USERAGENT, "Moro/0.5 (macOS)");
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
    if (curl_multi_add_handle(s->pool->multi, s->easy) != CURLM_OK) return -1;
    s->attached = 1;
    return 0;
}

static int pump(Stream *s, int *running) {
    if (s->paused && !s->used) {
        s->paused = 0;
        if (curl_easy_pause(s->easy, CURLPAUSE_CONT) != CURLE_OK) return -2;
    }
    if (curl_multi_perform(s->pool->multi, running) != CURLM_OK) return -2;
    int left;
    CURLMsg *m;
    while ((m = curl_multi_info_read(s->pool->multi, &left))) {
        Stream *owner = NULL;
        if (m->msg != CURLMSG_DONE ||
            curl_easy_getinfo(m->easy_handle, CURLINFO_PRIVATE, &owner) != CURLE_OK || !owner)
            return -2;
        owner->done = m->data.result == CURLE_OK ? -1 : -1000 - (int)m->data.result;
    }
    return 0;
}

// -1 = end, -2 = transport failure, 0 = poll again, positive = bytes.
int moro_net_next(Stream *s, uint8_t *out, size_t capacity) {
    // The caller's buffer is valid only for this synchronous pump.
    // Peers and partially drained streams keep their private storage.
    int direct = !s->used && capacity >= s->capacity;
    int running = 0;
    if (direct) s->target = out;
    int rc = pump(s, &running);
    s->target = s->data;
    if (rc) {
        if (direct) s->used = 0;
        return rc;
    }
    // Drain in caller order, including buffered bytes before EOF or an error.
    if (s->used) {
        size_t n = s->used - s->head;
        if (n > capacity) n = capacity;
        if (!direct) memcpy(out, s->data + s->head, n);
        s->head += n;
        if (s->head == s->used) s->head = s->used = 0;
        return (int)n;
    }
    if (!s->done && !running) return -2;
    if (!s->done && curl_multi_poll(s->pool->multi, NULL, 0, 100, NULL) != CURLM_OK) return -2;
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

uint64_t moro_net_retry(Stream *s) {
    curl_off_t delay = 0;
    if (curl_easy_getinfo(s->easy, CURLINFO_RETRY_AFTER, &delay) != CURLE_OK || delay <= 0) return 0;
    return (uint64_t)delay;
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
