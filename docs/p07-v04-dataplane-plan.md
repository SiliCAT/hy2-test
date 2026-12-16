# P07 V04 — AF_PACKET data-plane boundary and abnormal-path qualification

Status: initial matrix accepted (V04.01–04); remaining V04 cases open. See
`results/P07/v04-af-packet-dataplane-initial-v0.1.md`. V03 closed
at 7a3a6284fb09f22f934ca166a7cb88de03f8a320; see
`results/P07/v03-af-packet-interop-v0.1.md`.
Use the frozen V02/V03 native candidate; no change to Adapter C, UDP control,
main branch, or production setup. Run on disposable Ubuntu 24.04 amd64 only.

## Initial matrix (V04.01–04)

| Case | Fixture | Required evidence |
|---|---|---|
| V04.01 | One AF_PACKET Adapter, fake UDP peer, real veth MTU1500 | 14/42/60/64/1364/1514-byte bidirectional frame equality and SHA256, known/otherhost/broadcast/multicast, reserved-MAC probes, negative UDP length/control, both VLAN TPIDs, no echo, positive sentinel, exact counters |
| V04.02 | Same, Adapter-facing MTU1350 | 1364-byte positive, 1365-byte UDP negative, 14/42/60/64-byte positives, L2 oversize/truncation attempted and independently observed, same rejects and sentinel |
| V04.03 | Actual kernel IPv4 UDP and TCP SYN, one Adapter and peer | TX checksum enabled: independent AUXDATA CSUMNOTREADY and candidate rejection; disabled: actual valid IP and transport checksum, exact frame delivery, strict counters |
| V04.04 | Two actual AF_PACKET Adapters, separate namespaces, dedicated direct UDP | Real dual-stack UDP application full payload (1472/1452), TCP application 2200B each way, IPv4 DF and IPv6 full-MTU ICMP, compare endpoint frame multiset and SHA256 both directions, verify real transport checksums, exact counters |

The single-Adapter case uses an unnumbered veth peer with MTU2000 only to
attempt genuine oversize ingress; the Adapter-facing MTU is 1500 or 1350.
The independent observer has PACKET_AUXDATA and captures the original
frame or stripped VLAN metadata. If the kernel rejects a transmission or
does not deliver it to the observing socket, preserve that fact; do **not**
count it as a candidate drop. An independently received frame must match the
actual candidate rejection counter. UDP invalid length/control and tagged
frames are sent to an already established endpoint; no control-timeout
substitution for a negative. For the reserved Ethernet MAC probes these
are raw frames, not protocol-valid BPDU or LLDP or bridge forwarding tests.

Offload comparison generates real kernel socket traffic, no handcrafted
checksums, mocked ancillary metadata or candidate patches. The initial matrix
only qualifies directly observed CSUMNOTREADY; GSO and truncation require
separate follow-up if not genuinely observed. The dual-stack pair uses
static neighbor entries and unbridged endpoints; DHCP/ARP/ND dynamic
resolution is not thereby qualified.

Each case runs in a fresh outer network namespace and child namespaces; all
candidate processes are nonroot, with CAP_NET_RAW only for acquisition and
zero effective/permitted/inheritable/ambient capabilities after it. One static
build and executable identity across cases. Verify exact summaries, kernel
drop counts, promisc release, rebindable UDP port, namespace and executable
cleanup. A failed case does not suppress later cases; workflow always uploads
source/build/fixture identity, logs, counters and verdict. Passing the initial
matrix is not a declaration that all of V04 is closed.

## Remaining V04 matrix / observation gaps

- Candidate-specific real oversize/truncation and GSO metadata if initial
  runner kernel cannot present them; no treating kernel rejection as success.
- Outgoing filter fallback (V01 primitive demonstrated; candidate coverage
  separate), device deletion/recreation, extended statistics/60s accumulation,
  pressure/queue behavior, unsupported device/privilege negatives and
  protocol-valid control frame observations as applicable.
- DHCP/ARP/IPv6 ND discovery and reserved BPDU/LLDP handling in real bridge
  context; V06 actual Incus bridge/FDB/DHCP stage remains distinct.
- V05 cross-architecture, V06 actual Incus hosts and V07 Hysteria 2 end to end
  are outside this CI run.

## Workflow

`.github/workflows/p07-v04-dataplane.yml`, push of relevant files on
`test/p07-af-packet` and manual dispatch. Artifact retention 30 days.
No production network access and no external tunnel.

## R01 observations / R02 fixture correction

R01 Actions run 49824700396 (commit 2b3a4a66):
build success; candidate SHA256
34941812ff433cd832c3bd98a14e391b97b03beb6c32c30fb017517bb48189ef.
V04.03 and V04.04 both runner rc=0. Two real checksum-pending packets
were rejected; UDP (1514B) and TCP SYN (74B) with offloads disabled had
verified valid checksums and exact forwarding. Real dual-stack pair matched
38 Ethernet frames (client 20/11688B; server 18/11536B); all expected
full-size UDP/ICMP, TCP application and packet checksum checks passed,
zero abnormal drops. Both parent namespaces and staged files cleaned.

V04.01/02 observed 22/20 positive frame transfers, seven invalid UDP
datagrams, stripped VLAN metadata for both TPIDs and exact rejection
observations and counters (4 VLAN drops each; L2 1515B oversize once
at MTU1500; L2 1365B and UDP 1365B oversize twice at MTU1350).
They stopped only when a larger raw injection returned ENOBUFS to the
test sender (expected-list previously covered EMSGSIZE/EINVAL only).
The final positive sentinel and exact finish assertion did not run,
so these two cases are still unaccepted. R02 accepts ENOBUFS only
on explicitly malformed/over-MTU test injections with independent
non-delivery checks; candidate counters remain strict. Additional
1516/1518B and MTU+18 probes target genuine truncation where the
veth allows the frame. Do not count a failed send as an Adapter drop.
