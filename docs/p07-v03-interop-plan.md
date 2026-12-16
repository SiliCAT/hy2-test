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
- After dynamic handshake, apply a namespace-local nft output rule dropping only
  the eight-byte client-to-server UDP control messages (UDP length 16), keeping
  frame traffic available. Transfer in both directions 15s into the experiment;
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
