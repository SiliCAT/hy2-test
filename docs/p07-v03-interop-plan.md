# P07 V03 — TAP regression and backend interoperability

Status: IMPLEMENTED / awaiting Actions evidence. Baseline:
`c2a69727e1d002b1ac8d82ccf6000f744f2332b3` (V02 closed).
No Adapter C source, UDP protocol, old scripts, production deployment or main branch changes.

## Acceptance

- Build once using the existing amd64 musl build script; retain source and binary SHA256.
- Run unchanged N06.E local/collision, N06.I client/server and E07.D06 address
  suites against that exact newly built candidate. The legacy tests retain their
  original boundary checks; new V04 boundary work is not started.
- V03.01 TAP/TAP, V03.02 AF_PACKET/TAP, V03.03 TAP/AF_PACKET,
  V03.04 AF_PACKET/AF_PACKET. Each uses an outer fresh namespace and two child
  namespaces, separate L2 interfaces and a dedicated IPv4 UDP veth.
- Each pair: nonroot identity (TAP no capabilities; packet NET_RAW only during
  attach), frozen log schema for TAP, pre-ready server data gating; wrong source
  IP/port and control rejection, explicit same-port fixed bind, real replacement
  client with dynamic port and server PEER_CHANGED, old port rejected.
- Exact bidirectional 64B and legacy 1514B sample frames; no duplicate or
  reflection, exact frame/byte/invalid/unready/peer-change counters. These are
  synthetic Ethernet payloads, not true TCP/UDP checksum or MTU qualification.
- After dynamic handshake, apply an INPUT rule in the receiving server namespace, dropping only
  the eight-byte client-to-server UDP control messages (UDP length 16), keeping
  frame traffic available. This silently discards in-flight controls rather than
  returning EPERM to the sending process as the original OUTPUT rule did.
  Independently observe Adapter-facing pre-ready frames (including bridge-originated
  traffic) and reconcile their count with unready_drop; the injected probe must
  appear exactly once. Transfer in both directions 15s into the experiment;
  both real processes must exit 1 for control timeout near the original 30s
  deadline. Confirm rule packet count, one SUMMARY per process, no peer
  replacement after the intended switch, bound UDP ports rebindable, packet
  promiscuity released, TAP persistent identity unchanged and namespaces reaped.
- A failing combination does not suppress subsequent combinations; fail overall
  unless every historical regression and all four pair verdicts pass. Upload
  candidate, source and executable identity, toolchain, topology, all logs and
  verdicts including failures.

## Workflow

`.github/workflows/p07-v03-interop.yml` runs on Ubuntu 24.04 amd64, branch
`test/p07-af-packet`; no Hysteria 2, no production interfaces, no ARM or Incus.
V04 full data-plane boundary, real checksums, VLAN and offload, V05 architectures,
V06 Incus and V07 live HY2 remain separate.

## R01 observed failure / R02 test-only correction

Run 49817372342 (commit ae5e02bb): all five unchanged legacy suites passed.
Each pair passed eight exact frames (including 1514-byte samples), fixed/dynamic
endpoints, rejects and PEER_CHANGED. All four stopped at the same control-blocked
probe because an OUTPUT drop made HELLO sendto fail with EPERM. TAP servers also
reported two pre-ready drops while the synthetic injection accounted for one;
packet servers reported one. R02 moves the drop to receiver INPUT and records
the independent pre-ready capture, maintaining exact counter reconciliation
rather than weakening the assertion. Source/UDP protocol/timers are unchanged.
R02 is not accepted until the new Actions evidence passes.
