/* V05: compile and run with the same toolchain/flags as adapter.c.
 * No device, privilege or packet I/O required; layout/constant checks only.
 */
#define _GNU_SOURCE
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <time.h>
#include <net/if.h>
#include <net/if_arp.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <sys/prctl.h>
#include <sys/ioctl.h>
#include <linux/if_tun.h>
#include <linux/if_packet.h>
#include <linux/if_ether.h>
#include <linux/rtnetlink.h>
#include <linux/capability.h>

#define SIZE(t,n) _Static_assert(sizeof(t)==(n), "size " #t)
#define OFF(t,m,n) _Static_assert(offsetof(t,m)==(n), "offset " #t "." #m)
#define EQ(x,y) _Static_assert((x)==(y), "constant " #x)
#if __SIZEOF_POINTER__ == 8
#define LP64 1
#elif __SIZEOF_POINTER__ == 4
#define LP64 0
#else
#error unsupported pointer size
#endif

SIZE(struct ifreq, LP64 ? 40 : 32);
OFF(struct ifreq, ifr_flags, 16);
EQ(IFNAMSIZ, 16);
EQ(TUNSETIFF, 0x400454caUL);
EQ(TUNGETIFF, 0x800454d2UL);
EQ(SIOCGIFFLAGS, 0x8913UL);
SIZE(time_t, 8);
SIZE(struct sockaddr_ll,20);
OFF(struct sockaddr_ll,sll_family,0);
OFF(struct sockaddr_ll,sll_protocol,2);
OFF(struct sockaddr_ll,sll_ifindex,4);
OFF(struct sockaddr_ll,sll_hatype,8);
OFF(struct sockaddr_ll,sll_pkttype,10);
OFF(struct sockaddr_ll,sll_halen,11);
OFF(struct sockaddr_ll,sll_addr,12);
SIZE(struct tpacket_auxdata,20);
OFF(struct tpacket_auxdata,tp_status,0);
OFF(struct tpacket_auxdata,tp_len,4);
OFF(struct tpacket_auxdata,tp_snaplen,8);
OFF(struct tpacket_auxdata,tp_mac,12);
OFF(struct tpacket_auxdata,tp_net,14);
OFF(struct tpacket_auxdata,tp_vlan_tci,16);
OFF(struct tpacket_auxdata,tp_vlan_tpid,18);
SIZE(struct packet_mreq,16);
OFF(struct packet_mreq,mr_address,8);
SIZE(struct tpacket_stats,8);
SIZE(struct sockaddr_nl,12);
OFF(struct sockaddr_nl,nl_pid,4);
OFF(struct sockaddr_nl,nl_groups,8);
SIZE(struct nlmsghdr,16);
SIZE(struct ifinfomsg,16);
OFF(struct ifinfomsg,ifi_index,4);
OFF(struct ifinfomsg,ifi_flags,8);
SIZE(struct rtattr,4);
SIZE(struct __user_cap_header_struct,8);
SIZE(struct __user_cap_data_struct,12);
SIZE(struct iovec, LP64 ? 16 : 8);
SIZE(struct msghdr, LP64 ? 56 : 28);
OFF(struct msghdr,msg_iov,LP64 ? 16 : 8);
OFF(struct msghdr,msg_control,LP64 ? 32 : 16);
OFF(struct msghdr,msg_controllen,LP64 ? 40 : 20);
OFF(struct msghdr,msg_flags,LP64 ? 48 : 24);
SIZE(struct cmsghdr, LP64 ? 16 : 12);
OFF(struct cmsghdr,cmsg_level, LP64 ? 8 : 4);
OFF(struct cmsghdr,cmsg_type, LP64 ? 12 : 8);
EQ(CMSG_LEN(sizeof(struct tpacket_auxdata)), LP64 ? 36 : 32);
EQ(CMSG_SPACE(sizeof(struct tpacket_auxdata)), LP64 ? 40 : 32);
EQ(AF_PACKET,17);
EQ(SOL_PACKET,263);
EQ(ETH_P_ALL,3);
EQ(ARPHRD_ETHER,1);
EQ(PACKET_OUTGOING,4);
EQ(PACKET_AUXDATA,8);
EQ(PACKET_STATISTICS,6);
EQ(PACKET_ADD_MEMBERSHIP,1);
EQ(PACKET_MR_PROMISC,1);
EQ(TP_STATUS_CSUMNOTREADY,8);
EQ(TP_STATUS_VLAN_VALID,16);
EQ(CAP_NET_RAW,13);
EQ(_LINUX_CAPABILITY_VERSION_3,0x20080522U);
EQ(PR_CAP_AMBIENT,47);
EQ(PR_CAP_AMBIENT_CLEAR_ALL,4);
#ifdef PACKET_IGNORE_OUTGOING
EQ(PACKET_IGNORE_OUTGOING,23);
#define IGNORE_HEADER 1
#else
#define IGNORE_HEADER 0
#endif
#ifdef TP_STATUS_GSO_TCP
EQ(TP_STATUS_GSO_TCP,256);
#define GSO_HEADER 1
#else
#define GSO_HEADER 0
#endif
int main(void)
{
    uint16_t endian=1;
    if (*(const unsigned char *)&endian!=1) return 1;
    union {
        struct cmsghdr align;
        unsigned char bytes[CMSG_SPACE(sizeof(struct tpacket_auxdata))];
    } control={0};
    struct msghdr msg={.msg_control=control.bytes,.msg_controllen=sizeof(control.bytes)};
    struct cmsghdr *c=CMSG_FIRSTHDR(&msg);
    if (!c || (size_t)(CMSG_DATA(c)-control.bytes)!=sizeof(struct cmsghdr)) return 2;
    c->cmsg_level=SOL_PACKET;
    c->cmsg_type=PACKET_AUXDATA;
    c->cmsg_len=CMSG_LEN(sizeof(struct tpacket_auxdata));
    struct tpacket_auxdata aux={.tp_status=TP_STATUS_CSUMNOTREADY,.tp_len=1514,.tp_snaplen=1514};
    memcpy(CMSG_DATA(c),&aux,sizeof(aux));
    struct tpacket_auxdata copy={0};
    memcpy(&copy,CMSG_DATA(c),sizeof(copy));
    /* Materialize the macro result before checking for the terminal NULL;
     * musl macro expansion in a boolean context can trigger -Waddress. */
    struct cmsghdr *next=CMSG_NXTHDR(&msg,c);
    if (copy.tp_status!=8 || copy.tp_len!=1514 || copy.tp_snaplen!=1514 || next!=NULL)
        return 3;
    printf("V05_ABI pointer=%zu time_t=%zu ifreq=%zu sockaddr_ll=%zu tpacket_auxdata=%zu "
           "packet_mreq=%zu tpacket_stats=%zu msghdr=%zu cmsghdr=%zu cmsg_len=%zu cmsg_space=%zu "
           "sockaddr_nl=%zu nlmsghdr=%zu ifinfomsg=%zu rtattr=%zu cap_header=%zu cap_data=%zu "
           "timeval=%zu so_rcvtimeo=%d ignore_header=%d gso_header=%d endian=little\n",
           sizeof(void *),sizeof(time_t),sizeof(struct ifreq),sizeof(struct sockaddr_ll),
           sizeof(struct tpacket_auxdata),sizeof(struct packet_mreq),sizeof(struct tpacket_stats),
           sizeof(struct msghdr),sizeof(struct cmsghdr),(size_t)CMSG_LEN(sizeof(aux)),
           (size_t)CMSG_SPACE(sizeof(aux)),sizeof(struct sockaddr_nl),sizeof(struct nlmsghdr),
           sizeof(struct ifinfomsg),sizeof(struct rtattr),sizeof(struct __user_cap_header_struct),
           sizeof(struct __user_cap_data_struct),sizeof(struct timeval),SO_RCVTIMEO,IGNORE_HEADER,GSO_HEADER);
    puts("V05_ABI_VERDICT=PASS");
    return 0;
}
