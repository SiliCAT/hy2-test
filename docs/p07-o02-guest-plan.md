# O02 深入：guest-owned offload normalization (pre-V06)

Goal: preserve frozen V05 AF_PACKET and Ethernet boundaries while removing
all DUT outer-host veth feature overrides/stable-name requirements.
No Incus production changes. Native GitHub-hosted amd64 job; parent network,
link and route snapshots immutable. V05 source/binary hashes fixed.

Hypothesis: guest bridge -> guest-owned veth TX -> adapter-facing veth RX.
Linux validate_xmit_skb has to normalize unsupported GSO/checksum before
sending to a netdev, so a second locally owned TX boundary may replace
host veth management. This does not require BPF/XDP/MACVTAP or code changes.
Only the usual Incus bridged NIC and guest network configuration are needed.

Profiles:
- direct-guest-all: existing direct ingress; guest .link requests TX/RX
  checksum, TSO, GSO, GRO off; unchanged outer veth (negative expectation).
- local-default: internal bridge/veth without feature changes (negative).
- local-tx: only local bridge-egress veth tx/tso/gso off via ethtool.
- local-declarative: same internal forwarding path using real udev
  net_setup_link, two full teardown/recreation cycles; mapped guest root
  0 -> 100000, 65536 UID/GIDs; guest netdev creation and builtin called
  in guest user/net namespace. Parent netns entry denied. The harness
  prepares fresh private sysfs and runtime mounts solely for udev.
- local-duplex: both outer DUT ports untouched; both guests have their own
  local normalizer, source endpoint stimuli enabled both ways; two cycles.
- networkd: Netplan virtual-ethernets/bridge generates actual .netdev,
  .network and .link, actual isolated networkd process creates topology;
  scoped real builtin processes .link. networkd and private D-Bus are
  isolated; no claim automatically triggered guest udev or actual Incus boot.

Pass: all previous O01/O02/O03 R4 raw (20) and IPv4 fragment (8)
Ethernet SHA256/length/no echo/FDB plus native 16 IPv4/IPv6 applications,
UDP_SEGMENT, checksum, relay/destination exact multiset, zero drops and
zero pending checksum/oversize after candidate local normalization.
Mandatory pre-normalization actual pending checksum and oversized skb at
homenet0; host feature dictionaries unchanged (including defaults on).
Negative control must show actual offload input and actual adapter drops.
Real guest userns scope and lifecycle evidence logged where applicable.
No real Incus AppArmor/cgroup/cloud-init boot proven in this fixture.

R1 observations (49920536881): the adapter monitor must not independently
add a promiscuity reference (the frozen fixture verifies precisely one).
Runner root lacks the requested subuid/subgid allocation; map guest UID
range directly from initial fixture root without mutating host account
configuration. Netplan rejects transmit-checksum-offload on virtual-ethernets;
use generated topology plus native .link for the local TX boundary.
R2 corrects those test setup issues; no product changes or reduced frame gate.

R2 run 49920837238: five data-plane profiles passed the workflow;
direct guest all-off and local bridge default are real negative controls.
Mapped guest .link and fully bilateral mapped guest both qualified across
two recreations, both outer host defaults unchanged. Networkd job generated
the correct Netplan topology, but timed out before topology state; its log
was empty. R3 replaces the forked D-Bus startup with explicit socket wait
and console logging; all previous strict tests remain.

R3 run 49921343854: all five prior data-plane profiles reproduced. Isolated
networkd actually created both netdevs; logs showed waiting for udev
initialization because the standalone fixture was not identified as a
container. R4 writes standard container runtime marker only in private
tmpfs /run and verifies detection, reproducing the networkd container
path without a host udev daemon. This is emulation of the guest runtime
environment, not an actual Incus instance.

R5 adds explicit AccECN data plane to the bilateral mapped-root profile.
Endpoint TCP ECN option sysctls set AccECN for IPv4/IPv6; require actual
SYN AE/CWR/ECE request, AccECN option kind 172 or 174 in established TCP
in both directions, 32KiB each direction payload equality, wire checksum,
frame length and relay/destination exactness. Require actual oversized
and partial pre-boundary stimulus and none after each guest normalizer.
No DUT host offload changed, no synthetic flag injection.
