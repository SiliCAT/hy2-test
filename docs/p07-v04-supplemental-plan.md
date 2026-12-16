# P07 V04.05–07 supplemental data-plane acceptance

Status: observed matrix ACCEPTED, see
results/P07/v04-af-packet-supplemental-v0.1.md. Dedicated GSO-only and
unsupported-kernel fallback coverage distinguished from observed safety. V04.01–04 already
accepted at 764198ad; archive d5165cf. Frozen candidate source SHA256
95ffb8b11a72adc5485084692e7b92e5669c04da2a23369e87b45962bf345c3f;
amd64 binary SHA256
34941812ff433cd832c3bd98a14e391b97b03beb6c32c30fb017517bb48189ef.
Supplemental workflow builds and explicitly verifies both. No Adapter/source,
protocol, old workflows, main branch, Incus, or production changes.

| Case | Purpose | Evidence |
|---|---|---|
| V04.05 | Actual TCP GSO and outgoing rejection | Two isolated namespaces, TCP source and genuine local TCP sink using a lo address (Adapter-facing veth itself unnumbered); independent monitor on veth, real native Adapter and fake UDP peer. Off/on/off TCP flow observed, actual GSO/CSUMNOTREADY/length independently captured, exact forwarded-byte multiset and summary. Independent local outgoing frame reaches remote endpoint but no UDP reflection. |
| V04.06 | Interface lifecycle | Ready+bidirectional data, delete veth, fail without control timeout; replace same named veth with different ifindex while original process paused, old process fails and does not attach to replacement; explicit restart on new ifindex transfers bidirectionally. Verify original UDP bind reusable, promisc state, no self-recreation, cleanup. |
| V04.07 | Pressure and >60s cumulative statistics | Deliberate bounded SIGSTOP queue overflow before and after 60s stats read, independent raw capture, actual unique frames and exact kernel receive/drop reconciliation; control kept alive by sparse positive probes across 64s; active (not paused) mixed-size bidirectional burst with in-band HELLO/ACK RTT; positive post-pressure probe, single exit summary, cleanup. |

V04.05 uses actual kernel TCP, not hand-built GSO ancillary bytes. Large
TCP superframes must be genuinely observed and rejected. The candidate
checks truncation before checksum, checksum before GSO. l2_gso_drop
cannot be credited merely because the observed skb is GSO: record
compile-time UAPI availability, real TP_STATUS_GSO_TCP, and separate
counter coverage. A GSO-only observation without compiled guard is an
explicit failure. If the dedicated path is unobserved, preserve the gap.
The outgoing probe qualifies the running kernel's PACKET_IGNORE_OUTGOING;
the unsupported-kernel userspace fallback is a separate gap (V01 primitive).

V04.07 artificially fills candidate AF_PACKET receive queue while stopped;
this is a fault injection, **not a sustainable throughput test**. Monitor
and UDP receive buffers are enlarged on test sockets only, no global sysctl
changes. Capture rejects duplicate or corrupt data; each independently
observed packet reconciles native cumulative l2_kernel_rx_packets and
l2_kernel_rx_drops. In the live bidirectional burst all control replies
must arrive and no corrupt or duplicated frame is allowed; absent UDP
deliveries and packet congestion are accounted separately, not presumed
zero. No throughput/production performance inference.

## Workflow

.github/workflows/p07-v04-supplemental.yml on Ubuntu 24.04, amd64.
Three independently isolated cases, failure of one does not suppress next.
Mandatory artifact and clean parent namespace on all exits. Pass verdict
means observed matrix passed, **not** automatic closure of unexercised
branches, bridge/Incus or HY2 integration.

### R01 / R02
R01 run 49865483544 stopped in the source identity gate: a transcribed
expected SHA256 had one incorrect character (d instead of b). The observed
candidate source hash was identical to the accepted V02/V03/V04 source.
R02 corrects the expected digest from the frozen source bytes; gate remains
strict. No test reached runtime in R01; no candidate change.
