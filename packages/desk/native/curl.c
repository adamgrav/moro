// libcurl has a variadic API and pushes arbitrary chunks at a callback.
// Expose a bounded pull interface. Blood owns all policy and file I/O.
#include <curl/curl.h>
#include <errno.h>
#include <poll.h>
#include <stdint.h>
#include <stdio.h>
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
    int path;
    char proxy[48];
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

// The choice belongs to the pool. A peer can never escape its parent
// through a reset, a redirect or a cached connection. No account data or
// caller-supplied URLs are accepted by the proxy adapter.
enum { INHERIT, DIRECT, CONNECT, SOCKS5H };
Stream *moro_net_new(int path, uint64_t port) {
    if (path < INHERIT || path > SOCKS5H || port > 65535 ||
        (path >= CONNECT) != (port != 0)) return NULL;
    Pool *pool = calloc(1, sizeof(*pool));
    if (!pool) return NULL;
    pool->path = path;
    if (path >= CONNECT) {
        const char *scheme = path == CONNECT ? "http" : "socks5h";
        int n = snprintf(pool->proxy, sizeof(pool->proxy), "%s://127.0.0.1:%u", scheme, (unsigned)port);
        if (n <= 0 || (size_t)n >= sizeof(pool->proxy)) { free(pool); return NULL; }
    }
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
    if (s->pool->path == DIRECT) {
        SET(PROXY, "");
    } else if (s->pool->path >= CONNECT) {
        SET(PROXY, s->pool->proxy);
        SET(NOPROXY, "");
        SET(PROXYTYPE, s->pool->path == CONNECT ? (long)CURLPROXY_HTTP : (long)CURLPROXY_SOCKS5_HOSTNAME);
        if (s->pool->path == CONNECT) { SET(HTTPPROXYTUNNEL, 1L); }
    }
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

static int poll_pool(Pool *pool, int buffered) {
    if (advance(pool, buffered)) return -2;
    int left;
    CURLMsg *m;
    while ((m = curl_multi_info_read(pool->multi, &left))) {
        Stream *owner = NULL;
        if (m->msg != CURLMSG_DONE ||
            curl_easy_getinfo(m->easy_handle, CURLINFO_PRIVATE, &owner) != CURLE_OK || !owner)
            return -2;
        owner->done = m->data.result == CURLE_OK ? -1 : -1000 - (int)m->data.result;
    }
    return 0;
}

static int pump(Stream *s) {
    if (s->paused && !s->used) {
        s->paused = 0;
        if (curl_easy_pause(s->easy, CURLPAUSE_CONT) != CURLE_OK) return -2;
    }
    return poll_pool(s->pool, s->used || s->done);
}

// Observe the pool without resuming paused payloads or issuing new work.
// Blood bounds how long to allow for replies on outstanding ranges.
int moro_net_observe(Stream *s) { return poll_pool(s->pool, 1); }
int moro_net_awaiting(Stream *s) { return s->attached && !s->done && !s->headers_complete; }
int moro_net_complete(Stream *s) { return s->done == -1 && s->used == 0; }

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

// Origin and CONNECT codes are separate namespaces. A proxy-generated
// 429 or 509 cannot impose a provider wait. Check only on a failed pump.
long moro_net_proxy_failure(Stream *s) {
    // Peers may still be negotiating while a different stream is read.
    // Wait for a completed transfer error before inspecting the tunnel.
    if (s->done > -1000) return 0;
    long reply = 0;
    curl_easy_getinfo(s->easy, CURLINFO_HTTP_CONNECTCODE, &reply);
    if (reply > 0 && (reply < 200 || reply >= 300)) return reply;
    if (s->pool->path < CONNECT) return 0;
    switch (-s->done - 1000) {
        case CURLE_COULDNT_RESOLVE_PROXY:
        case CURLE_COULDNT_CONNECT:
            return -1;
        case CURLE_PROXY:
            // SOCKS handshake errors include explicit refusals. An
            // ambiguous tunnel failure must never authorize failover.
            return -2;
        case CURLE_RECV_ERROR:
        case CURLE_SEND_ERROR:
        case CURLE_GOT_NOTHING:
        case CURLE_OPERATION_TIMEDOUT: {
            curl_off_t ready = 0;
            curl_easy_getinfo(s->easy, CURLINFO_PRETRANSFER_TIME_T, &ready);
            // An accepted CONNECT tunnel can still stall before the
            // origin TLS handshake. It has not carried a request yet.
            if (!ready) {
                // A local port can silently drop SYNs instead of refusing
                // them. Require positive OS evidence of connection loss.
                // A timeout during negotiation stays ambiguous.
                long error = 0, proxy = 0;
                curl_off_t connected = 0;
                if (!reply && s->done == -1000 - CURLE_OPERATION_TIMEDOUT &&
                    curl_easy_getinfo(s->easy, CURLINFO_OS_ERRNO, &error) == CURLE_OK && error == ETIMEDOUT &&
                    curl_easy_getinfo(s->easy, CURLINFO_CONNECT_TIME_T, &connected) == CURLE_OK && !connected &&
                    curl_easy_getinfo(s->easy, CURLINFO_PROXY_ERROR, &proxy) == CURLE_OK && !proxy)
                    return -1;
                return -2;
            }
            return 0;
        }
        default: return 0;
    }
}

// libcurl's ordinary retry counter excludes proxy CONNECT. Fetch only
// the last CONNECT block, never an origin, redirect or trailer. libcurl
// already trims field values. Return the delay, not the header contents.
uint64_t moro_net_proxy_delay(Stream *s) {
    struct curl_header *h = NULL;
    if (curl_easy_header(s->easy, "Retry-After", 0, CURLH_CONNECT, -1, &h) != CURLHE_OK ||
        !h || h->amount != 1 || !*h->value) return 0;
    const char *value = h->value;
    if (!value[strspn(value, "0123456789")]) return strtoull(value, NULL, 10);
    time_t when = curl_getdate(value, NULL), now = time(NULL);
    return now >= 0 && when > now ? (uint64_t)(when - now) : 0;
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
