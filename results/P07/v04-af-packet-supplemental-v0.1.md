# P07 V04.05–07 — supplemental AF_PACKET acceptance v0.1

Status: three observed supplemental cases ACCEPTED / PASS. Together with
V04.01–04, seven V04 cases have passed. Coverage limitations remain
explicit below. No candidate C, UDP protocol or original test changes.

## Identity and provenance

- Branch test/p07-af-packet, accepted runtime commit
  059c86d3c85a93977212c902d3c2b984df0bd0a7.
- [Actions run 49865639871](https://github.com/SiliCAT/hy2-test/actions/runs/49865639871),
  job 153661942533, success. All three runners rc=0, final verdict
  V04_SUPPLEMENTAL_OBSERVED_MATRIX=PASS; parent namespaces unchanged,
  staged executable removed, artifact upload success.
- Source SHA256 95ffb8b11a72adc5485084692e7b92e5669c04da2a23369e87b45962bf345c3f;
  static amd64 binary SHA256
  34941812ff433cd832c3bd98a14e391b97b03beb6c32c30fb017517bb48189ef.
  Both exact digest gates passed, identical to V02/V03/V04.01–04.
- Artifact p07-v04-supplemental-amd64-49865639871-1, ID 17032126774,
  49804 bytes, digest
  sha256:ef88feb637dd7716ff7e5cb30da22d350cba9ca2914494f5a30ed9bbcc6fcd7c,
  expiry 2027-01-15. Evidence source: Actions job logs and artifact
  metadata; archive not independently downloaded.
- R01 run 49865483544 stopped at the source identity check because one
  character of the expected digest was transcribed incorrectly. Observed
  source hash was unchanged. R02 repairs only the test expectation, keeping
  the strict digest gate; no runtime claims from R01.

## V04.05 — real TCP GSO and native outgoing filtering

Independent kernel-local TCP sink received exact 12000 / 32768 / 12000
application bytes during OFF / ON / OFF. This local sink generates ACKs
and is an observation fixture; ON traffic is **not** claimed to have
traversed the UDP tunnel. The dedicated Adapter-facing port is unnumbered.

| Phase | Actual ingress frames | Accepted exact UDP frames | Truncated | Checksum pending | GSO metadata |
|---|---:|---:|---:|---:|---:|
| OFF before | 11 | 11 | 0 | 0 | 0 |
| ON | 5 | 0 | 4 | 5 | 4 |
| OFF after | 9 | 9 | 0 | 0 | 0 |
| TCP close | 2 | 2 | 0 | 0 | 0 |

ON: four authentic TCP superframes (7306, 7306, 14546, 2962 bytes)
carried AUXDATA status 265 (USER + CSUMNOTREADY + GSO_TCP).
Their true lengths exceeded 1515B, so the earlier truncation check
discarded all four. The remaining 978B frame had status 9 and was
discarded by checksum check. No ON frame was forwarded. Header macro
TP_STATUS_GSO_TCP (1 << 8) was available at compile time.

Actual summary: tx_frames=22, tx_bytes=25460, kernel_rx_packets=27,
kernel_rx_drops=0, truncated=4, checksum=1, GSO=0, all other abnormal
drops zero. Exact accepted multiset digest
84ee5cd469dd5de0924b90924bc765fd54d620dd15e67c187834f8a2f4f3b733.
Independent local outgoing raw frame hash matched remote once, no
UDP reflection; PACKET_IGNORE_OUTGOING was enabled. All known unsafe
GSO traffic was rejected, but the **dedicated GSO-only counter path was
not reached** because of preceding checks. No artificial metadata.

## V04.06 — deletion, same-name replacement, explicit restart

- In each of two faults, pre-fault exact 64B frame in each direction.
- Deletion at ifindex 3: process exits 1 with poll endpoint I/O error,
  not control timeout. Interface absent, no self-recreation, original
  UDP bind rebindable.
- Replacement while old process deliberately paused: old ifindex 5,
  new ifindex 7; new promisc membership remained 0. Old process exits
  1 with poll endpoint I/O error after resume; it did not retarget.
  Independent probe through replacement before fresh candidate did not
  forward to UDP.
- Explicit restart on index 7 succeeds; one 64B frame each direction,
  exact hashes and stats; exit 0, promisc released, UDP port rebindable.
  All three summaries have one kernel rx packet, zero packet/kernel
  abnormal drops. This confirms the no-hot-rebind policy, not automated
  systemd or Incus lifecycle integration.

## V04.07 — two-window packet statistics and normal bidirectional burst

| Stage | Actual ingress | Exact forwarded | Kernel rx drops |
|---|---:|---:|---:|
| Before 60s (paused) | 2048 | 456 | 1592 |
| After 60s (paused) | 2048 | 456 | 1592 |
| Active live burst (unpaused) | 1200 | 1200 | 0 |
| Sparse and final sentinels | 13 | 13 | 0 |
| Total | 5309 | 2125 | 3184 |

The first overflow was completed 1.367s after start, the second 65.379s.
12 exact sparse probes maintained control and data through the actual
60-second statistics sample/reset boundary. One final exact probe after
pressure. All ingress independently captured without observer drops,
each accepted frame was exact and unique, and two windows reconcile
against the final native counters (3184 = 1592 + 1592, not only the late
window). Total duration 70.113s.

Live burst: 1200 mixed-size frames each direction, 2400 exact delivered,
946800 bytes each direction. 12 HELLO and 12 ACK during active load,
max observed ACK response 0.00213s, elapsed burst measurement 4.272s
(includes drain/test overhead). UDP unaccounted=0, congestion drop=0.
Final summary: hello=ack=28, tx_frames=2125/2328400B,
rx_frames=1200/946800B, kernel_rx_packets=5309, kernel_rx_drops=3184,
invalid/unready/peer change and all Adapter abnormal counters zero.
The 3184 drops are expected fault-injection drops while SIGSTOPped:
not a performance defect or normal-operation loss. No throughput
claim for production, VPS, ARM, or Hysteria 2.

## Consolidated disposition and remaining coverage

V04.01–07 observed safety/data-plane matrix accepted. No change to candidate
needed for the measured cases. Not equivalent to full coverage of every
branch or deployment behavior:

- GSO-only dedicated counter not reached; real oversized GSO rejection
  and checksum-pending rejection verified. Do not count a truncation as
  a hit on l2_gso_drop.
- Modern kernel outgoing filtering verified, V01 userspace fallback
  primitive previously tested; actual candidate on unsupported kernel
  not exercised. TX-congestion/error branch not induced in live burst.
- Protocol-valid BPDU/LLDP, bridge FDB, DHCP/ARP/IPv6 ND dynamic
  negotiation require their appropriate bridge/Incus lab. V05 multi-arch,
  V06 real Incus topology and V07 HY2 transport remain distinct.
