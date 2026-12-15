/* E07.D04 candidate. Protocol v1.0, CLI v1.2. Linux only. */
#define _GNU_SOURCE
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <net/if.h>
#include <poll.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>
#include <linux/if_tun.h>

enum { MIN_FRAME = 14, MAX_FRAME = 1514, CONTROL_LEN = 8,
       HEARTBEAT_MS = 10000, TIMEOUT_MS = 30000, POLL_MS = 250 };
static const unsigned char hello[] = "DTQTAP01", ack[] = "DTQACK01";
static volatile sig_atomic_t running = 1;

struct options {
    bool client;
    const char *role, *tap;
    struct sockaddr_in local, peer;
    struct in_addr allow_source;
};
struct counters {
    uint64_t tx_frames, rx_frames, tx_bytes, rx_bytes;
    uint64_t hello, ack, peer_changes, invalid, unready_drop;
};

static void stop_handler(int sig) { (void)sig; running = 0; }

static void usage(FILE *out)
{
    fputs("Usage: hy2-adapter client|server --tap NAME --port PORT\n"
          "       hy2-adapter client --tap NAME --bind IPv4:PORT --peer IPv4:PORT\n"
          "       hy2-adapter server --tap NAME --bind IPv4:PORT --allow-source IPv4\n", out);
}

static bool valid_name(const char *name)
{
    size_t n = strlen(name);
    if (n == 0 || n >= IFNAMSIZ || strcmp(name, ".") == 0 ||
        strcmp(name, "..") == 0) return false;
    for (size_t i = 0; i < n; ++i) {
        unsigned char c = (unsigned char)name[i];
        if (c <= 32 || c >= 127 || c == '/' || c == ':') return false;
    }
    return true;
}

static bool parse_port(const char *s, uint16_t *port, bool allow_zero)
{
    unsigned int p = 0;
    if (!*s) return false;
    for (; *s; ++s) {
        if (*s < '0' || *s > '9') return false;
        p = p * 10U + (unsigned int)(*s - '0');
        if (p > 65535U) return false;
    }
    if (p == 0 && !allow_zero) return false;
    *port = (uint16_t)p;
    return true;
}

/* Explicit numeric unicast IPv4 only; no wildcard, multicast or broadcast. */
static bool parse_address(const char *s, struct in_addr *addr)
{
    if (inet_pton(AF_INET, s, addr) != 1) return false;
    uint32_t n = ntohl(addr->s_addr);
    return (n >> 24) != 0 && n < 0xe0000000U;
}

static bool parse_endpoint(const char *s, struct sockaddr_in *a, bool allow_zero)
{
    const char *colon = strchr(s, ':');
    char ip[INET_ADDRSTRLEN];
    uint16_t port;
    if (!colon || colon == s || (size_t)(colon - s) >= sizeof(ip)) return false;
    memcpy(ip, s, (size_t)(colon - s));
    ip[colon - s] = '\0';
    if (!parse_address(ip, &a->sin_addr) ||
        !parse_port(colon + 1, &port, allow_zero)) return false;
    a->sin_family = AF_INET;
    a->sin_port = htons(port);
    return true;
}

static struct sockaddr_in endpoint(uint16_t port)
{
    struct sockaddr_in a = {0};
    a.sin_family = AF_INET;
    a.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    a.sin_port = htons(port);
    return a;
}

static bool parse_args(int argc, char **argv, struct options *o)
{
    uint16_t port = 0;
    bool have_bind = false, have_peer = false, have_source = false;
    if (argc != 6 && argc != 8) return false;
    if (strcmp(argv[1], "client") == 0) o->client = true;
    else if (strcmp(argv[1], "server") != 0) return false;
    o->role = argv[1];
    for (int i = 2; i < argc; i += 2) {
        const char *value = argv[i + 1];
        if (strcmp(argv[i], "--tap") == 0 && !o->tap) {
            if (!valid_name(value)) return false;
            o->tap = value;
        } else if (strcmp(argv[i], "--port") == 0 && !port) {
            if (!parse_port(value, &port, false)) return false;
        } else if (strcmp(argv[i], "--bind") == 0 && !have_bind) {
            if (!parse_endpoint(value, &o->local, o->client)) return false;
            have_bind = true;
        } else if (strcmp(argv[i], "--peer") == 0 && o->client && !have_peer) {
            if (!parse_endpoint(value, &o->peer, false)) return false;
            have_peer = true;
        } else if (strcmp(argv[i], "--allow-source") == 0 && !o->client && !have_source) {
            if (!parse_address(value, &o->allow_source)) return false;
            have_source = true;
        } else return false;
    }
    if (!o->tap) return false;
    if (port) {
        if (have_bind || have_peer || have_source) return false;
        o->local = endpoint(o->client ? 0 : port);
        o->peer = endpoint(o->client ? port : 0);
        o->allow_source.s_addr = htonl(INADDR_LOOPBACK);
    } else {
        if (!have_bind || (o->client ? !have_peer : !have_source)) return false;
        if (o->client) {
            o->allow_source = o->peer.sin_addr;
            if (o->local.sin_addr.s_addr == o->peer.sin_addr.s_addr &&
                o->local.sin_port == o->peer.sin_port) return false;
        }
    }
    return true;
}

static bool same_peer(const struct sockaddr_in *a, const struct sockaddr_in *b)
{
    return a->sin_family == b->sin_family &&
           a->sin_addr.s_addr == b->sin_addr.s_addr && a->sin_port == b->sin_port;
}

static void print_peer(const struct sockaddr_in *a)
{
    uint32_t ip = ntohl(a->sin_addr.s_addr);
    printf("[\"%u.%u.%u.%u\", %u]", (unsigned int)(ip >> 24),
           (unsigned int)((ip >> 16) & 255), (unsigned int)((ip >> 8) & 255),
           (unsigned int)(ip & 255), (unsigned int)ntohs(a->sin_port));
}

static void print_name(const char *s)
{
    putchar('"');
    for (; *s; ++s) {
        if (*s == '"' || *s == '\\') putchar('\\');
        putchar((unsigned char)*s);
    }
    putchar('"');
}

static void event_start(const struct options *o, const char *event)
{
    printf("{\"event\": \"%s\", \"role\": \"%s\"", event, o->role);
}

static void event_end(void) { puts("}"); fflush(stdout); }

static void ready(const struct options *o, const struct sockaddr_in *peer)
{
    event_start(o, "READY");
    fputs(", \"peer\": ", stdout); print_peer(peer); event_end();
    event_start(o, "DATA_ENABLED"); event_end();
}

static void summary(const struct options *o, const struct counters *c)
{
    event_start(o, "SUMMARY");
    printf(", \"tx_frames\": %" PRIu64 ", \"rx_frames\": %" PRIu64
           ", \"tx_bytes\": %" PRIu64 ", \"rx_bytes\": %" PRIu64
           ", \"hello\": %" PRIu64 ", \"ack\": %" PRIu64
           ", \"peer_changes\": %" PRIu64 ", \"invalid\": %" PRIu64
           ", \"unready_drop\": %" PRIu64,
           c->tx_frames, c->rx_frames, c->tx_bytes, c->rx_bytes,
           c->hello, c->ack, c->peer_changes, c->invalid, c->unready_drop);
    event_end();
}

static int64_t now_ms(void)
{
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC, &t) != 0) return -1;
    return (int64_t)t.tv_sec * 1000 + t.tv_nsec / 1000000;
}

static int close_error(int fd, int error)
{
    (void)close(fd);
    errno = error;
    return -1;
}

static int attach_tap(const char *name, unsigned int *index)
{
    struct ifreq ifr = {0};
    *index = if_nametoindex(name);
    if (!*index) return -1;
    memcpy(ifr.ifr_name, name, strlen(name) + 1);
    int ctl = socket(AF_INET, SOCK_DGRAM | SOCK_CLOEXEC, 0);
    if (ctl < 0) return -1;
    if (ioctl(ctl, SIOCGIFFLAGS, &ifr) < 0) return close_error(ctl, errno);
    (void)close(ctl);
    if (!(ifr.ifr_flags & IFF_UP)) { errno = ENETDOWN; return -1; }

    /* Pre-check is not an atomic attach-only guarantee for privileged callers. */
    int fd = open("/dev/net/tun", O_RDWR | O_CLOEXEC);
    if (fd < 0) return -1;
    memset(&ifr, 0, sizeof(ifr));
    memcpy(ifr.ifr_name, name, strlen(name) + 1);
    ifr.ifr_flags = IFF_TAP | IFF_NO_PI;
    if (ioctl(fd, TUNSETIFF, &ifr) < 0) return close_error(fd, errno);
    memset(&ifr, 0, sizeof(ifr));
    /* musl ioctl takes int; preserve the Linux 32-bit request bit pattern. */
    if (ioctl(fd, (int)TUNGETIFF, &ifr) < 0) return close_error(fd, errno);
    unsigned int flags = (unsigned short)ifr.ifr_flags;
    if (strncmp(ifr.ifr_name, name, IFNAMSIZ) != 0 ||
        if_nametoindex(name) != *index ||
        (flags & TUN_TYPE_MASK) != IFF_TAP || !(flags & IFF_PERSIST) ||
        (flags & (IFF_MULTI_QUEUE | IFF_VNET_HDR)))
        return close_error(fd, EINVAL);
    /* TUNGETIFF IFF_NO_PI overlaps another returned flag; don't infer it. */
    return fd;
}

static int bind_udp(const struct options *o, struct sockaddr_in *actual)
{
    for (int attempt = 0; attempt < 16; ++attempt) {
        int fd = socket(AF_INET, SOCK_DGRAM | SOCK_CLOEXEC, 0);
        if (fd < 0) return -1;
        struct sockaddr_in local = o->local;
        if (bind(fd, (struct sockaddr *)&local, sizeof(local)) < 0)
            return close_error(fd, errno);
        socklen_t len = sizeof(*actual);
        if (getsockname(fd, (struct sockaddr *)actual, &len) < 0)
            return close_error(fd, errno);
        if (len != sizeof(*actual) || actual->sin_family != AF_INET ||
            actual->sin_addr.s_addr != local.sin_addr.s_addr || !actual->sin_port ||
            (local.sin_port && actual->sin_port != local.sin_port))
            return close_error(fd, EINVAL);
        if (!o->client || !same_peer(actual, &o->peer)) return fd;
        /* Avoid binding our own target if HY2 has not opened it yet. */
        (void)close(fd);
    }
    errno = EADDRINUSE;
    return -1;
}

static int forward(int fd, const unsigned char *buf, size_t len,
                   const struct sockaddr_in *peer)
{
    ssize_t n;
    do {
        n = peer ? sendto(fd, buf, len, 0, (const struct sockaddr *)peer, sizeof(*peer))
                 : write(fd, buf, len);
    } while (n < 0 && errno == EINTR && running);
    if (n < 0) return -1;
    if ((size_t)n != len) { errno = EIO; return -1; }
    return 0;
}

static bool frame_length(ssize_t n) { return n >= MIN_FRAME && n <= MAX_FRAME; }

static int run(const struct options *o)
{
    struct counters c = {0};
    unsigned int index = 0;
    struct sockaddr_in local = {0}, peer = o->peer;
    bool established = false;
    int tap = attach_tap(o->tap, &index);
    if (tap < 0) { perror("attach TAP"); return 1; }
    int udp = bind_udp(o, &local);
    const char *error = "bind UDP";
    int rc = 1;
    if (udp < 0) goto failed;

    event_start(o, "TAP_ATTACHED");
    fputs(", \"tap\": ", stdout); print_name(o->tap);
    printf(", \"ifindex\": %u, \"bind\": ", index);
    print_peer(&local); event_end();
    error = "clock_gettime";
    int64_t last = now_ms();
    if (last < 0) goto failed;
    int64_t next = last;

    /* One extra byte makes any truncated oversize input invalid, not 1514B. */
    unsigned char buf[MAX_FRAME + 1];
    struct pollfd fds[2] = {{.fd = udp, .events = POLLIN},
                            {.fd = tap, .events = POLLIN}};
    while (running) {
        error = "clock_gettime";
        int64_t now = now_ms();
        if (now < 0) goto failed;
        if (now - last >= TIMEOUT_MS) {
            fputs("control timeout\n", stderr);
            goto done;
        }
        if (o->client && now >= next) {
            error = "send HELLO";
            if (forward(udp, hello, CONTROL_LEN, &peer) < 0) goto failed;
            ++c.hello;
            next = now + HEARTBEAT_MS;
        }
        int nready = poll(fds, 2, POLL_MS);
        if (!running) break;
        if (nready < 0) {
            if (errno == EINTR) continue;
            error = "poll"; goto failed;
        }
        if ((fds[0].revents | fds[1].revents) & (POLLERR | POLLHUP | POLLNVAL)) {
            errno = EIO; error = "poll endpoint"; goto failed;
        }
        if (fds[0].revents & POLLIN) {
            struct sockaddr_in source = {0};
            socklen_t slen = sizeof(source);
            ssize_t n = recvfrom(udp, buf, sizeof(buf), 0, (struct sockaddr *)&source, &slen);
            if (n < 0) {
                if (errno == EINTR) continue;
                error = "recvfrom"; goto failed;
            }
            if (slen != sizeof(source) || source.sin_family != AF_INET ||
                source.sin_addr.s_addr != o->allow_source.s_addr) {
                ++c.invalid; continue;
            }
            if (!o->client && n == CONTROL_LEN && memcmp(buf, hello, CONTROL_LEN) == 0) {
                if (peer.sin_port && !same_peer(&peer, &source)) {
                    ++c.peer_changes;
                    event_start(o, "PEER_CHANGED");
                    fputs(", \"old\": ", stdout); print_peer(&peer);
                    fputs(", \"new\": ", stdout); print_peer(&source); event_end();
                }
                peer = source;
                error = "clock_gettime";
                last = now_ms(); if (last < 0) goto failed;
                ++c.hello;
                error = "send ACK";
                if (forward(udp, ack, CONTROL_LEN, &peer) < 0) goto failed;
                ++c.ack;
                if (!established) { established = true; ready(o, &peer); }
                continue;
            }
            if (o->client && same_peer(&source, &peer) &&
                n == CONTROL_LEN && memcmp(buf, ack, CONTROL_LEN) == 0) {
                error = "clock_gettime";
                last = now_ms(); if (last < 0) goto failed;
                ++c.ack;
                if (!established) { established = true; ready(o, &peer); }
                continue;
            }
            if (!established || !same_peer(&source, &peer) || !frame_length(n)) {
                ++c.invalid; continue;
            }
            error = "write TAP";
            if (forward(tap, buf, (size_t)n, NULL) < 0) goto failed;
            ++c.rx_frames; c.rx_bytes += (uint64_t)n;
        }
        if (running && (fds[1].revents & POLLIN)) {
            ssize_t n = read(tap, buf, sizeof(buf));
            if (n < 0) {
                if (errno == EINTR) continue;
                error = "read TAP"; goto failed;
            }
            if (!frame_length(n)) { ++c.invalid; continue; }
            if (!established) { ++c.unready_drop; continue; }
            error = "send frame";
            if (forward(udp, buf, (size_t)n, &peer) < 0) goto failed;
            ++c.tx_frames; c.tx_bytes += (uint64_t)n;
        }
    }
    rc = 0;
    goto done;
failed:
    if (!running && errno == EINTR) rc = 0;
    else perror(error);
done:
    if (udp >= 0) (void)close(udp);
    (void)close(tap);
    summary(o, &c);
    return rc;
}

int main(int argc, char **argv)
{
    struct options o = {0};
    if (argc == 2 && strcmp(argv[1], "--help") == 0) { usage(stdout); return 0; }
    if (!parse_args(argc, argv, &o)) { usage(stderr); return 2; }
    struct sigaction sa = {0};
    sa.sa_handler = stop_handler;
    if (sigemptyset(&sa.sa_mask) != 0 ||
        sigaction(SIGTERM, &sa, NULL) != 0 || sigaction(SIGINT, &sa, NULL) != 0) {
        perror("sigaction"); return 1;
    }
    return run(&o);
}
