# P07 V04.01–04 — AF_PACKET initial data-plane acceptance v0.1

Status: INITIAL MATRIX ACCEPTED / PASS; V04 remaining cases are not closed.
Branch `test/p07-af-packet`; accepted commit
`764198ad8b2be7548c3ec3cfcb7941c27149c356`.
[Actions run 49825018205](https://github.com/SiliCAT/hy2-test/actions/runs/49825018205),
job 153517494484, conclusion success. All four runners rc=0, final verdict
`V04_INITIAL_MATRIX=PASS`, parent namespaces unchanged and staged binaries
cleaned. Candidate remains identical to accepted V02/V03:
C source SHA256 `95ffb8b11a72adc5485084692e7b92e5669c04da2a23369e87b45962bf345c3f`,
static amd64 binary SHA256 `34941812ff433cd832c3bd98a14e391b97b03beb6c32c30fb017517bb48189ef`.
Artifact `p07-v04-dataplane-amd64-49825018205-1`, ID 17011913655,
52693 bytes, archive digest
`sha256:3711abf5a8cfabd1afe46a8edda15fd7a788cbbd3dc949340721e60ca885ab6b`,
expires 2027-01-15. Evidence is Actions logs and artifact metadata (archive
not independently downloaded).

## V04.01 / V04.02 — complete Ethernet frame and rejection boundaries

| Metric | MTU1500 | MTU1350 |
|---|---:|---:|
| Valid exact bidirectional probes | 22 | 20 |
| Valid L2-to-UDP sentinel after all rejects | 1 | 1 |
| tx_frames / rx_frames | 12 / 11 | 11 / 10 |
| tx_bytes / rx_bytes | 3442 / 3378 | 1928 / 1864 |
| Invalid UDP datagrams | 7 | 7 |
| l2_oversize_drop | 1 | 3 |
| l2_truncated_drop | 2 | 0 |
| l2_vlan_drop | 4 | 4 |
| Kernel rx packets / drops | 17 / 0 | 15 / 0 |

- Positive 14/42/60/64/1364/1514 (1500 only) byte raw frames preserved
  byte-for-byte including MAC and EtherType. All HOST/BROADCAST/MULTICAST/
  OTHERHOST categories observed and reconciled. Reserved-MAC raw probes
  transported; not protocol-valid BPDU/LLDP or a bridge policy result.
- UDP negatives 0/7/8/9/13/1515/65507 bytes, including wrong control length
  and role-inappropriate ACK, rejected. Exact HELLO/ACK handshake and sentinel
  maintained session. No reflected frame or additional copy.
- VLAN tags TPID 8100 and 88a8: each inline-tagged UDP-to-L2 rejected;
  independently captured L2 ingress was stripped to 64 bytes, AUX status
  81 (VLAN_VALID, TPID_VALID), TCI=7 and corresponding TPID. Both rejected.
  Four VLAN drops at each MTU, no delivered partial frame.
- MTU1500: L2 1515B received, counted oversize. L2 1516B and 1518B
  independently received whole at monitor; candidate recvmsg truncated
  beyond 1515B receive capacity, discarded both, exact truncated counter=2.
  1600B raw send returned ENOBUFS, 13B EINVAL: independently not delivered
  to candidate monitor or UDP peer, excluded from candidate counters.
- MTU1350: 1364B positive; 1365B UDP and independently observed L2
  rejected, plus 1368B L2 rejected. L2 1515/1516/1518/1600B returned
  ENOBUFS and 13B EINVAL at the injector, independently not delivered.
  Those are kernel rejects, not Adapter drops.
- All non-exercised abnormal counters, invalid peer change, unready drop,
  and kernel rx drops zero. Summaries agree with separate monitor; no
  inferred candidate drop solely from a kernel rejection.

## V04.03 — real checksum/offload

| Packet | Frame size | TX checksum enabled | TX checksum disabled |
|---|---:|---|---|
| IPv4 UDP (1472-byte actual payload) | 1514 | AUX status 9, CSUMNOTREADY; checksum not valid, rejected | AUX status 1; valid IP/UDP checksum, exact forwarded |
| IPv4 TCP SYN | 74 | AUX status 9, CSUMNOTREADY; checksum not valid, rejected | AUX status 1; valid IP/TCP checksum, exact forwarded |

Real kernel sockets and independent one's-complement verification; no
manufactured metadata, no payload truncation. Two accepted frames / 1588B,
two checksum drops, four kernel rx packets, zero kernel or unexpected drops.
V04.04 separately qualifies actual TCP application data.

## V04.04 — actual AF_PACKET pair, dual stack, direct UDP transport

- Four application UDP transactions: 1472B IPv4 and 1452B IPv6 in both
  directions, byte equality. Four actual TCP application transfers of
  2200B each (IPv4/IPv6 each direction), byte equality.
- IPv4 DF ping 1472B and IPv6 ping 1452B, successful request/reply.
- Wire captures: client-to-server 19 frames / 11622B; server-to-client
  18 frames / 11536B. Exact frame multiset at each endpoint, each
  independently checked payload hash and real protocol checksum:
  IPv4 UDP 2, TCP 14, ICMP 2; IPv6 UDP 2, TCP 15, ICMPv6 2.
  Twelve full 1514B frames (TCP, UDP, ICMP or ICMPv6 both directions).
- Counters matched each capture and inverse direction. Each process
  hello/ack=1, all abnormal counters zero, no kernel rx drops.
- R01 pair separately passed 38 exact frames (20+18). TCP control packet
  scheduling can vary, so count is reconciled against independent capture,
  not hard-coded across runs.

## R01 and next boundary

R01 run 49824700396 (2b3a4a66) built successfully; V04.03/04 passed.
V04.01/02 reached normal transfer, VLAN and threshold rejection but stopped
on unexpected test injector ENOBUFS. R02 changed only test fixture to
recognize that errno on explicitly invalid injections with independent
non-delivery verification, and added probes for genuine truncation. Full
R02 rerun passed without changing Adapter or loosening candidate counters.

The initial V04 data-plane matrix is accepted. Still open: explicit
GSO metadata and reachable candidate GSO rejection path, candidate fallback
for outgoing filtering (V01 primitive only), device deletion/recreation,
long-duration/60s statistics and queue pressure. Actual DHCP/ARP/ND and
bridge FDB/LLDP/BPDU behavior remain to be tested in their appropriate
topology; V06 real Incus and V07 HY2 are not covered by direct UDP.
