// libcurl has a variadic API and pushes arbitrary chunks at a callback.
// Expose a bounded pull interface. Blood owns all policy and file I/O.
#include <curl/curl.h>
#include <errno.h>
#include <poll.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

// One worker owns all the handles in a pool. libcurl tells us which
// sockets to watch and when to run the next timer, even during DNS.
typedef struct {
    CURLM *multi;
    unsigned refs;
    struct pollfd *sockets;
    nfds_t count, allocated;
    uint64_t deadline;
    int running;
    size_t read_limit;
} Pool;

static uint64_t now_ms(void) {
    return clock_gettime_nsec_np(CLOCK_MONOTONIC) / 1000000;
}

static int schedule_timer(CURLM *multi, long delay, void *ctx) {
    (void)multi;
    Pool *p = ctx;
    p->deadline = delay < 0 ? UINT64_MAX : now_ms() + (uint64_t)delay;
    return 0;
}

static int observe_socket(CURL *easy, curl_socket_t fd, int what, void *ctx, void *data) {
    (void)easy;
    (void)data;
    Pool *p = ctx;
    nfds_t i = 0;
    while (i < p->count && p->sockets[i].fd != fd) i++;
    if (what == CURL_POLL_REMOVE || what == CURL_POLL_NONE) {
        if (i < p->count) p->sockets[i] = p->sockets[--p->count];
        return 0;
    }
    if (i == p->count) {
        if (p->count == p->allocated) {
            nfds_t cap = p->allocated + 16;
            if (cap < p->allocated) return -1;
            struct pollfd *more = realloc(p->sockets, cap * sizeof(*p->sockets));
            if (!more) return -1;
            p->sockets = more;
            p->allocated = cap;
        }
        p->count++;
    }
    short events = what == CURL_POLL_IN ? POLLIN : what == CURL_POLL_OUT ? POLLOUT : POLLIN | POLLOUT;
    p->sockets[i] = (struct pollfd){.fd = fd, .events = events};
    return 0;
}

// libcurl calls observe_socket() synchronously during each socket action.
// Never hold a pointer to a poll entry across such a call.
static int advance(Pool *p, int buffered) {
    uint64_t now = now_ms();
    if (p->deadline <= now) {
        p->deadline = UINT64_MAX;
        return curl_multi_socket_action(p->multi, CURL_SOCKET_TIMEOUT, 0, &p->running) == CURLM_OK ? 0 : -2;
    }
    // Do not block while the caller has bytes to drain. Keep servicing
    // other streams so a late quota response is visible immediately.
    // Between packets return to Blood at least every 100 ms for cancellation.
    if (buffered && !p->count) return 0;
    uint64_t ms = buffered ? 0 : p->deadline - now;
    int n = poll(p->sockets, p->count, ms > 100 ? 100 : (int)ms);
    if (n < 0) return errno == EINTR ? 0 : -2;
    while (n-- > 0) {
        // A callback can remove a socket, move another into its slot or
        // register a new one. Only the original ready bits still apply.
        nfds_t i = 0;
        while (i < p->count && !p->sockets[i].revents) i++;
        if (i == p->count) break;
        short bits = p->sockets[i].revents;
        p->sockets[i].revents = 0;
        int mask = 0;
        if (bits & (POLLIN | POLLHUP)) mask |= CURL_CSELECT_IN;
        if (bits & POLLOUT) mask |= CURL_CSELECT_OUT;
        if (bits & (POLLERR | POLLNVAL)) mask |= CURL_CSELECT_ERR;
        if (curl_multi_socket_action(p->multi, p->sockets[i].fd, mask, &p->running) != CURLM_OK) return -2;
    }
    return 0;
}

typedef struct {
    CURL *easy;
    Pool *pool;
    struct curl_slist *headers;
    size_t used, head, capacity;
    int paused, attached, done, headers_complete;
    unsigned char *target;
    unsigned char data[];
} Stream;

int moro_net_init(void) { return curl_global_init(CURL_GLOBAL_DEFAULT); }
void moro_net_exit(void) { curl_global_cleanup(); }

static size_t receive(char *bytes, size_t size, size_t count, void *ctx) {
    Stream *s = ctx;
    if (size != 1 || count > s->capacity) return 0;
    if (count > s->capacity - s->used ||
        (s->pool->read_limit && s->used + count > s->pool->read_limit)) {
        s->paused = 1;
        return CURL_WRITEFUNC_PAUSE;
    }
    memcpy(s->target + s->used, bytes, count);
    s->used += count;
    return count;
}

// The status line can precede Retry-After by several packets. Signal a
// complete header block even when the server stalls or drops its error body.
// libcurl supplies complete lines, including interim and redirect responses.
static size_t headers(char *line, size_t size, size_t count, void *ctx) {
    Stream *s = ctx;
    if (size != 1) return 0;
    if (count >= 5 && !memcmp(line, "HTTP/", 5)) s->headers_complete = 0;
    if ((count == 2 && !memcmp(line, "\r\n", 2)) || (count == 1 && line[0] == '\n'))
        s->headers_complete = 1;
    return count;
}

static void detach(Stream *s) {
    if (s->attached) curl_multi_remove_handle(s->pool->multi, s->easy);
    s->attached = 0;
    if (s->easy) curl_easy_reset(s->easy);
    curl_slist_free_all(s->headers);
    s->headers = NULL;
}

static void free_pool(Pool *pool) {
    curl_multi_cleanup(pool->multi);
    free(pool->sockets);
    free(pool);
}

void moro_net_free(Stream *s) {
    if (!s) return;
    detach(s);
    if (s->easy) curl_easy_cleanup(s->easy);
    if (!--s->pool->refs) free_pool(s->pool);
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
    if (curl_multi_setopt(pool->multi, CURLMOPT_SOCKETDATA, pool) != CURLM_OK ||
        curl_multi_setopt(pool->multi, CURLMOPT_SOCKETFUNCTION, observe_socket) != CURLM_OK ||
        curl_multi_setopt(pool->multi, CURLMOPT_TIMERDATA, pool) != CURLM_OK ||
        curl_multi_setopt(pool->multi, CURLMOPT_TIMERFUNCTION, schedule_timer) != CURLM_OK ||
        curl_multi_setopt(pool->multi, CURLMOPT_PIPELINING, CURLPIPE_NOTHING) != CURLM_OK ||
        curl_multi_setopt(pool->multi, CURLMOPT_MAXCONNECTS, 9L) != CURLM_OK) {
        free_pool(pool);
        return NULL;
    }
    Stream *s = make_stream(pool, 256 * 1024);
    if (!s) free_pool(pool);
    return s;
}

Stream *moro_net_peer(Stream *parent, size_t capacity) {
    return make_stream(parent->pool, capacity);
}

#define SET(option, value) if (curl_easy_setopt(s->easy, CURLOPT_##option, value)) return -1

int moro_net_begin(Stream *s, const char *url, const char *range, const char *header,
                   const char *post, int follow, int cookies, int secure) {
    detach(s);
    s->headers_complete = s->done = s->paused = s->used = s->head = 0;
    SET(URL, url);
    SET(PRIVATE, s);
    SET(PROTOCOLS_STR, secure ? "https" : "http,https");
    SET(REDIR_PROTOCOLS_STR, secure ? "https" : "http,https");
    SET(DISALLOW_USERNAME_IN_URL, 1L);
    SET(FOLLOWLOCATION, follow ? 1L : 0L);
    SET(MAXREDIRS, 8L);
    SET(USERAGENT, "Moro/0.6.0 (macOS)");
    SET(NOSIGNAL, 1L);
    SET(CONNECTTIMEOUT, 15L);
    SET(LOW_SPEED_LIMIT, 1L);
    SET(LOW_SPEED_TIME, 45L);
    SET(BUFFERSIZE, 128L * 1024);
    SET(SUPPRESS_CONNECT_HEADERS, 1L);
    SET(HEADERFUNCTION, headers);
    SET(HEADERDATA, s);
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

static int pump(Stream *s) {
    if (s->paused && !s->used) {
        s->paused = 0;
        if (curl_easy_pause(s->easy, CURLPAUSE_CONT) != CURLE_OK) return -2;
    }
    if (advance(s->pool, s->used || s->done)) return -2;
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
    if (direct) s->target = out;
    int rc = pump(s);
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
    if (!s->done && !s->pool->running) return -2;
    return s->done;
}

// A limited read also bounds prefetch on peers sharing this pump. Allow
// one whole libcurl callback even when the caller wants a smaller slice.
int moro_net_slice(Stream *s, uint8_t *out, size_t capacity) {
    s->pool->read_limit = capacity < CURL_MAX_WRITE_SIZE ? CURL_MAX_WRITE_SIZE : capacity;
    int result = moro_net_next(s, out, capacity);
    s->pool->read_limit = 0;
    return result;
}

const char *moro_net_endpoint(Stream *s) {
    char *url = NULL;
    if (curl_easy_getinfo(s->easy, CURLINFO_EFFECTIVE_URL, &url)) return NULL;
    return url;
}

long moro_net_status(Stream *s) {
    if (!s->headers_complete && !s->done) return 0;
    long status = 0;
    curl_easy_getinfo(s->easy, CURLINFO_RESPONSE_CODE, &status);
    return status;
}

// Both counters are relative to the same completed request. The caller
// samples before resetting the easy handle for another range.
uint64_t moro_net_timing(Stream *s, uint64_t *body_us) {
    curl_off_t first = 0, total = 0;
    *body_us = 0;
    if (curl_easy_getinfo(s->easy, CURLINFO_STARTTRANSFER_TIME_T, &first) != CURLE_OK ||
        curl_easy_getinfo(s->easy, CURLINFO_TOTAL_TIME_T, &total) != CURLE_OK ||
        first <= 0 || total <= first) return 0;
    *body_us = (uint64_t)(total - first);
    return (uint64_t)first;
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
