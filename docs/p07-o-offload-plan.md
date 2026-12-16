# P07 O01–O03 — offload architecture comparison (pre-V06)

Status: planned / awaiting CI; no product source, protocol, deployment or
accepted V05 archive changes. Base dc0cd984fac2c51e79465ed4d65d1657d554de18.
Frozen source SHA256 95ffb8b11a72adc5485084692e7b92e5669c04da2a23369e87b45962bf345c3f;
amd64 candidate SHA256 34941812ff433cd832c3bd98a14e391b97b03beb6c32c30fb017517bb48189ef.
Rebuild via inherited recipe; refuse hash mismatch.

## Isolation and common test contract

Seven independent GitHub-hosted Ubuntu 24.04 amd64 jobs; no real Incus,
HY2, public link, host physical interface, production address or instance.
All data-plane bridges and IPs live inside an isolated outer netns, with
two endpoint netns and two adapter netns. Right side always uses the
frozen V05 AF_PACKET client with both peer interfaces normalized. Left
side is the route under test. Isolated UDP interfaces MTU1600, independent
bridge ports and endpoint Ethernet MTU1500. An ordinary two-socket UDP
relay records actual application datagram bytes, preserves source gating
through the controlled endpoint pairs, and never parses or fixes frames.
No direct L2 bypass. Left endpoint TX/GSO/TSO on to generate actual kernel
offload stimulus; reference endpoint off. Multicast snooping disabled for
isolation/corpus, not a production prescription; static neighbours for the
application matrix. Separate actual raw broadcast ARP vector, arbitrary
multi-source MAC, learned and unknown unicast, multicast, 14/42/60/64/
1364/1514 byte frames; the exact source bytes must reach destination and
relay in each direction with no self echo or duplicate. Match FDB learning.
Native ICMP MTU1500 (IPv4 DF 1472, IPv6 1452), UDP with full MTU, real UDP
GSO via UDP_SEGMENT (four distinct datagrams per kernel sendmsg),
connected TCP 32KiB each way IPv4/IPv6. Required positive profiles must
pass application payload checks and exact relay/destination multisets,
with valid IPv4/L4/IPv6 checksums and lengths. Capture actual upstream
AUXDATA and oversized objects; cannot compare a GSO source capture as if
it were an ordinary frame. Record independent socket loss and candidate
summary; rejected profiles are valid observations, not evidence of
successful data-plane qualification. Any integrity violation,
unexpected candidate/reference rejection or missing stimulus is failure,
not a pass. No synthetic metadata. Full dynamic ARP/NDP/DHCP, VLAN
policy, special bridge control frames, real Incus policy/lifecycle and
ARMv5 target dataplane remain outside this pre-V06 matrix.

## O01 — minimal configuration matrix

| Profile | Left host peer | Left adapter peer | Verdict |
|---|---|---|---|
| default | untouched | untouched | observation |
| host-tx | tx/tso/gso off | untouched | observation |
| container-gro | untouched | gro off | observation |
| host-tx-container-gro | tx/tso/gso off | gro off | observation |
| both-all | tx/tso/gso/gro off | tx/tso/gso/gro off | mandatory positive control |

An observation is QUALIFIED only if all application cases and integrity
checks pass with no candidate drops. NOT_QUALIFIED requires actual
upstream partial/oversized evidence plus actual frozen-candidate drops.
Do not infer causal sufficiency on all kernels from an amd64 CI profile.

## O02 — declarative host/guest configuration, not ethtool writes

Real scoped host udev add events on a disconnected temporary veth pair
created twice under the exact stable name, only on the disposable hosted
runner. Use /run/systemd/network/01-p07-offload-lab.link matching only that
name; verify udev's ID_NET_LINK_FILE and actual effective features.
Cleanup and reload even on failure. No traffic attached to this pair.
Separately test the common data plane twice after actual device recreation
with unique new host ifindices; apply host .link and Netplan-generated
guest .link using systemd's real net_setup_link builtin with private
mount/sysfs/udev state. Verify actual features, not only parsed syntax.
Explicit in-netns application is not evidence that a real Incus guest
automatically runs udev; that timing must be checked in V06.

## O03 — MACVTAP passthru

The DUT host bridge is connected to one side of a dedicated veth pair;
the other side (in the lab outer netns) is a lower device for mvt0
MACVTAP passthru, not the bridge device itself. No ethtool writes to either
DUT veth, or to the MACVTAP device. Open the exact kernel-created char
device major/minor from the isolated sysfs in a different netns as hy2-tap,
using private temporary node with 0600 ownership. This emulates the
character-device handoff, not Incus unix-char/AppArmor/cgroup qualification.
A deliberately minimal Python test server selects IFF_TAP|IFF_NO_PI
without IFF_VNET_HDR and TUNSETOFFLOAD(0), confirms flags, identity and no
capabilities, speaks only the common v1 control/data subset to the actual
V05 reference adapter. It is an experimental fixture, not a production
third backend and does not implement the whole Adapter lifecycle.
Prove actual large and partial-checksum skb at the veth lower before
the MACVTAP normalizes it and require full-size valid Ethernet downstream.
If the kernel prevents generating this input, mark the stimulus
unproven instead of assuming normalization. No FD passing or AF_XDP
change. No product code change.

Sources for the test design: Linux drivers/net/tap.c tap_handle_frame,
set_offload, TUNSETIFF; systemd.link(5); Netplan networkd offload keys;
Incus bridged NIC host_name/unix-char. Actual runner identity, complete
features, application logs, runtime evidence, source and binaries are
uploaded independently even on failure.


### R1 observations / R2 refinement

R1 (run 49914518769) exposed a test logger keyword collision after the raw corpus,
a genuine systemd feature gap (aggregate TSO still on, AccECN child feature on)
and a MACVTAP multicast delivery failure after the six unicast frames.
R2 fixes the logger, requires the intended individual checksum/segmentation/GRO
features and records any active residual TCP child instead of treating the
aggregate as proof of failure or equivalence. Standard IPv4/IPv6 data-plane
tests are not evidence of AccECN-specific coverage.
MACVTAP passthru explicitly enables promiscuity on the MACVTAP netdev to cover
arbitrary multicast, not merely on its lower interface. No offload toggles are
applied to the MACVTAP lower veth. The original raw corpus remains unchanged.

### R2 observations / R3 refinement

Run 49915133832: host-tx, both-all and MACVTAP qualified; default
observed not qualified. The two other O01 jobs reached their respective
data-plane outcomes but failed the zero-unready-drop gate (one startup
frame each). Bring endpoint IPs up only after HELLO/ACK, retain the same
strict gate and corpus. O02 real host udev creation/recreation passed
twice, but the lab private config mount failed; use the existing
/run/systemd/network directory (private bind mount) and log full command
stderr for diagnosis. Native profile gates remain unchanged.

### R3 / R4 refinement: fragmented Ethernet payload

R3 O02 private mount error explicitly stated sysfs already mounted.
Unmount only in the private mount namespace, then mount sysfs for the
selected network namespace. No host sysfs or real host configuration change.
Add four actual fragmented IPv4/UDP Ethernet cases (unicast and multicast
in each direction), checking two original fragments versus relay/destination
bytes. For MACVTAP L-R multicast only, independently validate and record
possible kernel IPv4 reassembly: it is a transparency deficiency, not
a successful original Ethernet-frame equivalence. This is an additional
negative classification on top of the ordinary corpus, not a relaxed
checksum or integrity gate. See drivers/net/macvlan.c macvlan_handle_frame
and ip_check_defrag.
