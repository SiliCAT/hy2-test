# P07 V04 — observed data-plane acceptance closeout

Disposition: V04.01–07 observed matrix CLOSED / PASS. This is a scoped
acceptance of actual exercised behavior, not 100% implementation
branch coverage or production deployment approval.

- V04.01–04: Actions 49825018205, accepted commit 764198ad,
  results/P07/v04-af-packet-dataplane-initial-v0.1.md.
- V04.05–07: Actions 49865639871, accepted commit 059c86d3,
  results/P07/v04-af-packet-supplemental-v0.1.md; archive 94bd463.
- Same frozen candidate across V02–V04: source SHA256
  95ffb8b11a72adc5485084692e7b92e5669c04da2a23369e87b45962bf345c3f,
  static amd64 SHA256
  34941812ff433cd832c3bd98a14e391b97b03beb6c32c30fb017517bb48189ef.

V04 confirms exact raw frame/MTU boundaries, real checksum and VLAN
rejection, actual TCP/UDP dual-stack data plane with full MTU, genuine
GSO superframe rejection, native outgoing filtering, delete/recreate and
explicit restart, and accumulated kernel counters spanning 60s. Normal
live pressure forwarded 2400/2400 frames; artificial paused queue
overflow reconciled 3184 expected drops. See detailed reports for
individual evidence and limits.

Retain open coverage notes: GSO-only counter path not reached (actual
GSO frames rejected by earlier truncation/checksum checks); old-kernel
user-space outgoing fallback not exercised in actual candidate (V01
primitive only); transmit congestion not induced; protocol-valid
BPDU/LLDP, DHCP/ARP/ND resolution, bridge FDB/Incus deployment and live
Hysteria 2 still separate. No code modifications to manufacture counter
hits. V05 begins from this exact source, with distinct architecture and
evidence scope.
