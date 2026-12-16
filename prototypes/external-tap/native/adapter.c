/* P07 V02 candidate. Protocol v1.0, CLI v1.3. Linux only. */
#define _GNU_SOURCE
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <net/if.h>
#include <poll.h>
#include <signal.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>
#include <linux/if_tun.h>
#include <linux/if_packet.h>
#include <linux/if_ether.h>
#include <linux/rtnetlink.h>
#include <linux/capability.h>
#include <net/if_arp.h>
#include <ifaddrs.h>
#include <sys/prctl.h>
#include <sys/syscall.h>
#include <sys/time.h>

enum { MIN_FRAME = 14, MAX_FRAME = 1514, CONTROL_LEN = 8,
       HEARTBEAT_MS = 10000, TIMEOUT_MS = 30000, POLL_MS = 250 };
static const unsigned char hello[] = "DTQTAP01", ack[] = "DTQACK01";
static volatile sig_atomic_t running = 1;

struct options {
    bool client, packet;
    const char *role, *tap, *interface;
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
          "       hy2-adapter server --tap NAME --bind IPv4:PORT --allow-source IPv4\n"
          "       hy2-adapter client|server --interface NAME --port PORT\n"
          "       hy2-adapter client --interface NAME --bind IPv4:PORT --peer IPv4:PORT\n"
          "       hy2-adapter server --interface NAME --bind IPv4:PORT --allow-source IPv4\n", out);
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
        if (strcmp(argv[i], "--tap") == 0 && !o->tap && !o->interface) {
            if (!valid_name(value)) return false;
            o->tap = value;
        } else if (strcmp(argv[i], "--interface") == 0 && !o->tap && !o->interface) {
            if (!valid_name(value)) return false;
            o->interface = value;
            o->packet = true;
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
    if (!o->tap && !o->interface) return false;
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

/* packet backend: one socket, fixed veth, no network configuration writes. */
#ifndef PACKET_IGNORE_OUTGOING
#define PACKET_IGNORE_OUTGOING 23
#endif

struct l2_backend {
    int fd;
    unsigned int index, mtu;
    bool packet, ignore_outgoing, stats_valid;
    uint64_t outgoing, metadata, truncated, oversize, checksum, gso, vlan;
    uint64_t congestion, kernel_packets, kernel_drops;
};

/* Use a single RTM_GETLINK request; no privileged configuration operation.
 * A fresh socket avoids stale responses and bounds each query's lifetime. */
static int veth_info(unsigned int index, unsigned int *mtu)
{
    int fd = socket(AF_NETLINK, SOCK_RAW | SOCK_CLOEXEC, NETLINK_ROUTE);
    if (fd < 0) return -1;
    struct timeval timeout = {.tv_sec = 1};
    if (setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &timeout, sizeof(timeout)) < 0)
        return close_error(fd, errno);
    struct {
        struct nlmsghdr n;
        struct ifinfomsg i;
    } req = {0};
    req.n.nlmsg_len = NLMSG_LENGTH(sizeof(req.i));
    req.n.nlmsg_type = RTM_GETLINK;
    req.n.nlmsg_flags = NLM_F_REQUEST;
    req.n.nlmsg_seq = 1;
    req.i.ifi_family = AF_UNSPEC;
    req.i.ifi_index = (int)index;
    struct sockaddr_nl kernel = {.nl_family = AF_NETLINK};
    if (sendto(fd, &req, req.n.nlmsg_len, 0,
               (struct sockaddr *)&kernel, sizeof(kernel)) < 0)
        return close_error(fd, errno);
    union {
        struct nlmsghdr align;
        unsigned char bytes[32768];
    } buf;
    struct sockaddr_nl source = {0};
    struct iovec iov = {.iov_base = buf.bytes, .iov_len = sizeof(buf.bytes)};
    struct msghdr msg = {.msg_name = &source, .msg_namelen = sizeof(source),
                         .msg_iov = &iov, .msg_iovlen = 1};
    ssize_t n = recvmsg(fd, &msg, 0);
    if (n < 0) return close_error(fd, errno);
    (void)close(fd);
    if ((msg.msg_flags & MSG_TRUNC) || msg.msg_namelen != sizeof(source) ||
        source.nl_family != AF_NETLINK || source.nl_pid != 0) {
        errno = EPROTO; return -1;
    }
    int rem = (int)n;
    for (struct nlmsghdr *h = (struct nlmsghdr *)buf.bytes;
         NLMSG_OK(h, rem); h = NLMSG_NEXT(h, rem)) {
        if (h->nlmsg_seq != 1) continue;
        if (h->nlmsg_type == NLMSG_ERROR &&
            h->nlmsg_len >= NLMSG_LENGTH(sizeof(struct nlmsgerr))) {
            const struct nlmsgerr *e = NLMSG_DATA(h);
            errno = e->error < 0 ? -e->error : EPROTO; return -1;
        }
        if (h->nlmsg_type != RTM_NEWLINK ||
            h->nlmsg_len < NLMSG_LENGTH(sizeof(struct ifinfomsg))) continue;
        const struct ifinfomsg *i = NLMSG_DATA(h);
        if (i->ifi_index != (int)index || i->ifi_type != ARPHRD_ETHER) {
            errno = EINVAL; return -1;
        }
        bool veth = false, carrier = false;
        uint32_t m = 0, master = 0;
        int len = IFLA_PAYLOAD(h);
        for (struct rtattr *a = IFLA_RTA(i); RTA_OK(a, len); a = RTA_NEXT(a, len)) {
            unsigned int type = a->rta_type & NLA_TYPE_MASK;
            if (type == IFLA_MTU && RTA_PAYLOAD(a) == sizeof(m))
                memcpy(&m, RTA_DATA(a), sizeof(m));
            else if (type == IFLA_MASTER && RTA_PAYLOAD(a) == sizeof(master))
                memcpy(&master, RTA_DATA(a), sizeof(master));
            else if (type == IFLA_CARRIER && RTA_PAYLOAD(a) == 1)
                carrier = *(const unsigned char *)RTA_DATA(a) == 1;
            else if (type == IFLA_LINKINFO) {
                int ilen = RTA_PAYLOAD(a);
                for (struct rtattr *ia = RTA_DATA(a); RTA_OK(ia, ilen);
                     ia = RTA_NEXT(ia, ilen)) {
                    if ((ia->rta_type & NLA_TYPE_MASK) == IFLA_INFO_KIND &&
                        RTA_PAYLOAD(ia) == sizeof("veth") &&
                        memcmp(RTA_DATA(ia), "veth", sizeof("veth")) == 0)
                        veth = true;
                }
            }
        }
        if (!veth || master || m < 68 || m > MAX_FRAME - MIN_FRAME) {
            errno = EINVAL; return -1;
        }
        if (!(i->ifi_flags & IFF_UP) || !carrier) {
            errno = ENETDOWN; return -1;
        }
        *mtu = m;
        return 0;
    }
    errno = EPROTO;
    return -1;
}

static int packet_check(const char *name, const struct l2_backend *l2)
{
    unsigned int mtu = 0;
    if (if_nametoindex(name) != l2->index) { errno = ENODEV; return -1; }
    if (veth_info(l2->index, &mtu) < 0) return -1;
    if (mtu != l2->mtu) { errno = EINVAL; return -1; }
    /* Both at admission and periodic checks: a dedicated, unnumbered L2 port. */
    struct ifaddrs *addresses = NULL;
    if (getifaddrs(&addresses) < 0) return -1;
    bool numbered = false;
    for (struct ifaddrs *a = addresses; a; a = a->ifa_next) {
        if (a->ifa_addr && strcmp(a->ifa_name, name) == 0 &&
            (a->ifa_addr->sa_family == AF_INET || a->ifa_addr->sa_family == AF_INET6)) {
            numbered = true; break;
        }
    }
    freeifaddrs(addresses);
    if (numbered) { errno = EADDRINUSE; return -1; }
    return 0;
}

static int packet_privileges(bool drop)
{
    struct __user_cap_header_struct h = {.version = _LINUX_CAPABILITY_VERSION_3};
    struct __user_cap_data_struct d[2] = {{0}};
    if (syscall(SYS_capget, &h, d) < 0) return -1;
    const uint32_t raw = UINT32_C(1) << CAP_NET_RAW;
    if (!drop) {
        /* Never admit a root or more broadly privileged packet process. */
        if (!getuid() || !geteuid() || !(d[0].effective & raw) ||
            ((d[0].effective | d[0].permitted | d[0].inheritable) & ~raw) ||
            d[1].effective || d[1].permitted || d[1].inheritable) {
            errno = EPERM; return -1;
        }
        return 0;
    }
    if (prctl(PR_SET_NO_NEW_PRIVS, 1L, 0L, 0L, 0L) < 0 ||
        prctl(PR_CAP_AMBIENT, PR_CAP_AMBIENT_CLEAR_ALL, 0L, 0L, 0L) < 0)
        return -1;
    memset(d, 0, sizeof(d));
    if (syscall(SYS_capset, &h, d) < 0 || syscall(SYS_capget, &h, d) < 0)
        return -1;
    for (size_t j = 0; j < 2; ++j)
        if (d[j].effective || d[j].permitted || d[j].inheritable) {
            errno = EPERM; return -1;
        }
    if (prctl(PR_GET_NO_NEW_PRIVS, 0L, 0L, 0L, 0L) != 1) {
        errno = EPERM; return -1;
    }
    for (unsigned long cap = 0; cap < 64; ++cap) {
        int v = prctl(PR_CAP_AMBIENT, PR_CAP_AMBIENT_IS_SET, cap, 0L, 0L);
        if (v < 0 && errno == EINVAL && cap > CAP_NET_RAW) break;
        if (v != 0) { errno = EPERM; return -1; }
    }
    /* Actual post-drop admission check, not a claim based only on capget. */
    int probe = socket(AF_PACKET, SOCK_RAW | SOCK_CLOEXEC, 0);
    if (probe >= 0) return close_error(probe, EPERM);
    if (errno != EPERM) return -1;
    return 0;
}

static int attach_packet(const char *name, struct l2_backend *l2)
{
    if (packet_privileges(false) < 0) return -1;
    l2->index = if_nametoindex(name);
    if (!l2->index) return -1;
    if (veth_info(l2->index, &l2->mtu) < 0 || packet_check(name, l2) < 0) return -1;
    int fd = socket(AF_PACKET, SOCK_RAW | SOCK_CLOEXEC | SOCK_NONBLOCK, 0);
    if (fd < 0) return -1;
    int one = 1;
    if (setsockopt(fd, SOL_PACKET, PACKET_AUXDATA, &one, sizeof(one)) < 0)
        return close_error(fd, errno);
    if (setsockopt(fd, SOL_PACKET, PACKET_IGNORE_OUTGOING, &one, sizeof(one)) == 0)
        l2->ignore_outgoing = true;
    else if (errno != ENOPROTOOPT && errno != EOPNOTSUPP)
        return close_error(fd, errno);
    struct sockaddr_ll a = {.sll_family = AF_PACKET, .sll_ifindex = (int)l2->index,
                            .sll_protocol = htons(ETH_P_ALL)};
    if (bind(fd, (struct sockaddr *)&a, sizeof(a)) < 0) return close_error(fd, errno);
    struct packet_mreq member = {.mr_ifindex = (int)l2->index, .mr_type = PACKET_MR_PROMISC};
    if (setsockopt(fd, SOL_PACKET, PACKET_ADD_MEMBERSHIP, &member, sizeof(member)) < 0)
        return close_error(fd, errno);
    l2->stats_valid = true;
    return fd;
}

static void packet_stats(struct l2_backend *l2)
{
    struct tpacket_stats stats = {0};
    socklen_t len = sizeof(stats);
    if (getsockopt(l2->fd, SOL_PACKET, PACKET_STATISTICS, &stats, &len) < 0 ||
        len != sizeof(stats)) {
        l2->stats_valid = false;
        return;
    }
    l2->kernel_packets += stats.tp_packets;
    l2->kernel_drops += stats.tp_drops;
}

enum { L2_SKIPPED = -2, L2_AGAIN = -3 };

static bool vlan_frame(const unsigned char *buf, size_t len)
{
    return len >= MIN_FRAME && ((buf[12] == 0x81 && buf[13] == 0) ||
                                (buf[12] == 0x88 && buf[13] == 0xa8));
}

static ssize_t packet_recv(struct l2_backend *l2, unsigned char *buf, size_t size)
{
    union {
        struct cmsghdr align;
        unsigned char bytes[CMSG_SPACE(sizeof(struct tpacket_auxdata))];
    } control;
    struct sockaddr_ll from = {0};
    struct iovec iov = {.iov_base = buf, .iov_len = size};
    struct msghdr msg = {.msg_name = &from, .msg_namelen = sizeof(from),
                         .msg_iov = &iov, .msg_iovlen = 1,
                         .msg_control = control.bytes, .msg_controllen = sizeof(control.bytes)};
    ssize_t n = recvmsg(l2->fd, &msg, MSG_TRUNC | MSG_DONTWAIT);
    if (n < 0) return (errno == EAGAIN || errno == EWOULDBLOCK) ? L2_AGAIN : -1;
    if (msg.msg_namelen < offsetof(struct sockaddr_ll, sll_addr) + ETH_ALEN ||
        from.sll_halen != ETH_ALEN || from.sll_family != AF_PACKET ||
        from.sll_ifindex != (int)l2->index || from.sll_hatype != ARPHRD_ETHER) {
        ++l2->metadata; return L2_SKIPPED;
    }
    if (from.sll_pkttype == PACKET_OUTGOING) {
        ++l2->outgoing; return L2_SKIPPED;
    }
    if (from.sll_pkttype != PACKET_HOST && from.sll_pkttype != PACKET_BROADCAST &&
        from.sll_pkttype != PACKET_MULTICAST && from.sll_pkttype != PACKET_OTHERHOST) {
        ++l2->metadata; return L2_SKIPPED;
    }
    if ((msg.msg_flags & (MSG_TRUNC | MSG_CTRUNC)) || (size_t)n > size) {
        ++l2->truncated; return L2_SKIPPED;
    }
    struct tpacket_auxdata aux = {0};
    bool found = false;
    for (struct cmsghdr *h = CMSG_FIRSTHDR(&msg); h; h = CMSG_NXTHDR(&msg, h)) {
        if (h->cmsg_level == SOL_PACKET && h->cmsg_type == PACKET_AUXDATA) {
            if (found || h->cmsg_len != CMSG_LEN(sizeof(aux))) {
                ++l2->metadata; return L2_SKIPPED;
            }
            memcpy(&aux, CMSG_DATA(h), sizeof(aux));
            found = true;
        }
    }
    if (!found) { ++l2->metadata; return L2_SKIPPED; }
    if (aux.tp_snaplen != aux.tp_len || aux.tp_len != (uint32_t)n) {
        ++l2->truncated; return L2_SKIPPED;
    }
    if (aux.tp_status & TP_STATUS_CSUMNOTREADY) {
        ++l2->checksum; return L2_SKIPPED;
    }
#ifdef TP_STATUS_GSO_TCP
    if (aux.tp_status & TP_STATUS_GSO_TCP) {
        ++l2->gso; return L2_SKIPPED;
    }
#endif
    if ((aux.tp_status & TP_STATUS_VLAN_VALID) || vlan_frame(buf, (size_t)n)) {
        ++l2->vlan; return L2_SKIPPED;
    }
    if ((size_t)n > l2->mtu + MIN_FRAME) {
        ++l2->oversize; return L2_SKIPPED;
    }
    return n;
}

static int packet_send(struct l2_backend *l2, const unsigned char *buf, size_t len)
{
    if (len > l2->mtu + MIN_FRAME) { ++l2->oversize; return 1; }
    if (vlan_frame(buf, len)) { ++l2->vlan; return 1; }
    struct sockaddr_ll a = {.sll_family = AF_PACKET, .sll_ifindex = (int)l2->index,
                            .sll_protocol = htons(ETH_P_ALL), .sll_halen = ETH_ALEN};
    memcpy(a.sll_addr, buf, ETH_ALEN);
    ssize_t n;
    do {
        n = sendto(l2->fd, buf, len, MSG_DONTWAIT, (struct sockaddr *)&a, sizeof(a));
    } while (n < 0 && errno == EINTR && running);
    if (n < 0) {
        if (errno == EAGAIN || errno == EWOULDBLOCK || errno == ENOBUFS) {
            ++l2->congestion; return 1;
        }
        return -1;
    }
    if ((size_t)n != len) { errno = EIO; return -1; }
    return 0;
}

static void summary(const struct options *o, const struct counters *c,
                    const struct l2_backend *l2)
{
    event_start(o, "SUMMARY");
    printf(", \"tx_frames\": %" PRIu64 ", \"rx_frames\": %" PRIu64
           ", \"tx_bytes\": %" PRIu64 ", \"rx_bytes\": %" PRIu64
           ", \"hello\": %" PRIu64 ", \"ack\": %" PRIu64
           ", \"peer_changes\": %" PRIu64 ", \"invalid\": %" PRIu64
           ", \"unready_drop\": %" PRIu64,
           c->tx_frames, c->rx_frames, c->tx_bytes, c->rx_bytes,
           c->hello, c->ack, c->peer_changes, c->invalid, c->unready_drop);
    if (l2->packet) {
        printf(", \"l2_outgoing_drop\": %" PRIu64 ", \"l2_metadata_drop\": %" PRIu64
               ", \"l2_truncated_drop\": %" PRIu64 ", \"l2_oversize_drop\": %" PRIu64
               ", \"l2_checksum_drop\": %" PRIu64 ", \"l2_gso_drop\": %" PRIu64
               ", \"l2_vlan_drop\": %" PRIu64 ", \"l2_tx_congestion_drop\": %" PRIu64,
               l2->outgoing, l2->metadata, l2->truncated, l2->oversize, l2->checksum,
               l2->gso, l2->vlan, l2->congestion);
        if (l2->stats_valid)
            printf(", \"l2_kernel_rx_packets\": %" PRIu64 ", \"l2_kernel_rx_drops\": %" PRIu64,
                   l2->kernel_packets, l2->kernel_drops);
        else fputs(", \"l2_kernel_rx_packets\": null, \"l2_kernel_rx_drops\": null", stdout);
    }
    event_end();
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
    struct l2_backend l2 = {.fd = -1, .packet = o->packet};
    struct sockaddr_in local = {0}, peer = o->peer;
    bool established = false;
    l2.fd = o->packet ? attach_packet(o->interface, &l2) : attach_tap(o->tap, &l2.index);
    if (l2.fd < 0) { perror(o->packet ? "attach packet" : "attach TAP"); return 1; }
    int udp = bind_udp(o, &local);
    const char *error = "bind UDP";
    int rc = 1;
    if (udp < 0) goto failed;

    if (o->packet) {
        error = "packet admission recheck";
        if (packet_check(o->interface, &l2) < 0) goto failed;
        error = "drop packet privileges";
        if (packet_privileges(true) < 0) goto failed;
        event_start(o, "PACKET_ATTACHED");
        fputs(", \"interface\": ", stdout); print_name(o->interface);
        printf(", \"ifindex\": %u, \"mtu\": %u, \"ignore_outgoing\": %s"
               ", \"promiscuous\": true, \"capabilities_dropped\": true"
               ", \"no_new_privs\": true, \"bind\": ", l2.index, l2.mtu,
               l2.ignore_outgoing ? "true" : "false");
    } else {
        event_start(o, "TAP_ATTACHED");
        fputs(", \"tap\": ", stdout); print_name(o->tap);
        printf(", \"ifindex\": %u, \"bind\": ", l2.index);
    }
    print_peer(&local); event_end();
    error = "clock_gettime";
    int64_t last = now_ms();
    if (last < 0) goto failed;
    int64_t next = last, next_check = last + 1000, next_stats = last + 60000;

    /* One extra byte makes any truncated oversize input invalid, not 1514B. */
    unsigned char buf[MAX_FRAME + 1];
    struct pollfd fds[2] = {{.fd = udp, .events = POLLIN},
                            {.fd = l2.fd, .events = POLLIN}};
    while (running) {
        error = "clock_gettime";
        int64_t now = now_ms();
        if (now < 0) goto failed;
        if (o->packet && now >= next_check) {
            error = "packet link recheck";
            if (packet_check(o->interface, &l2) < 0) goto failed;
            next_check = now + 1000;
        }
        if (o->packet && now >= next_stats) {
            packet_stats(&l2);
            next_stats = now + 60000;
        }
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
            error = o->packet ? "send packet" : "write TAP";
            int sent = o->packet ? packet_send(&l2, buf, (size_t)n)
                                 : forward(l2.fd, buf, (size_t)n, NULL);
            if (sent < 0) goto failed;
            if (sent > 0) continue;
            ++c.rx_frames; c.rx_bytes += (uint64_t)n;
        }
        if (running && (fds[1].revents & POLLIN)) {
            ssize_t n = o->packet ? packet_recv(&l2, buf, sizeof(buf))
                                  : read(l2.fd, buf, sizeof(buf));
            if (n == L2_SKIPPED || n == L2_AGAIN) continue;
            if (n < 0) {
                if (errno == EINTR) continue;
                error = o->packet ? "recv packet" : "read TAP"; goto failed;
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
    if (o->packet) packet_stats(&l2);
    (void)close(l2.fd);
    summary(o, &c, &l2);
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
