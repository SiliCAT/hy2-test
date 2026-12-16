# P07 V03 — TAP regression and backend interoperability acceptance v0.1

Status: CLOSED / PASS. Candidate unchanged from V02 (no new Adapter C changes).
Branch: `test/p07-af-packet`. Accepted commit:
`7a3a6284fb09f22f934ca166a7cb88de03f8a320`.

## Accepted CI identity

- [Actions run 49821254464](https://github.com/SiliCAT/hy2-test/actions/runs/49821254464), job 153503942236, conclusion success.
- Native source SHA256: `95ffb8b11a72adc5485084692e7b92e5669c04da2a23369e87b45962bf345c3f`.
- amd64 static candidate, 59040 bytes, SHA256: `34941812ff433cd832c3bd98a14e391b97b03beb6c32c30fb017517bb48189ef`.
- Artifact `p07-v03-interop-amd64-49821254464-1`, artifact ID 17009924917,
  66486 bytes, archive digest `sha256:73d650807a2638c3f3bd4ad111db5b72eb68aa5e7d8b6100e1a5831b4bb94e7f`,
  expiry 2027-01-15. Evidence source: Actions job logs and artifact metadata;
  archive contents not independently downloaded.

## Acceptance matrix

| Case | Client / server | Exact frames | Pre-ready frames observed and reconciled | Control timeout after rule installation |
|---|---|---:|---:|---:|
| V03.01 | TAP / TAP | 10 | 1 | 27.448 s |
| V03.02 | AF_PACKET / TAP | 10 | 2 | 27.448 s |
| V03.03 | TAP / AF_PACKET | 10 | 1 | 27.446 s |
| V03.04 | AF_PACKET / AF_PACKET | 10 | 1 | 27.445 s |

Five unchanged regression suites (N06E local/collision, N06I client/server,
E07.D06 address) rc=0. Each pair passed 8 64-byte and 2 1514-byte exact frames,
including fixed and dynamic bindings, wrong endpoint rejection, peer replacement,
old endpoint rejection and transfer during control blockage. No duplicate
or reflection; exact frame/byte/invalid/unready/peer counters. Four fixed
clients exit 0; eight dynamic client/server processes exit 1, specifically
control timeout. Each receiving INPUT rule dropped two HELLO messages, the
corresponding client reported three HELLO and one ACK. All AF_PACKET abnormal
drop counters and kernel rx drops zero; normal pre-ready drops kept separate.
The additional TAP pre-ready frame was observed (54 bytes, EtherType 0800);
its protocol was not identified. All four runner exits 0, parent namespace
unchanged, staged executable removed, legacy regressions pass.

## Test-only repairs and boundaries

- R01 run 49817372342, commit ae5e02bb: OUTPUT rule returned EPERM to sendto,
  not a silent network timeout; five legacy tests and each pair's first
  eight exact frames passed.
- R02 run 49819683001, commit 02d502df: receiver INPUT drop and independent
  pre-ready capture; all four runner cases passed, but workflow aggregation
  erroneously required the first JSON key to be case. Replayed case logs
  passed the corrected parser.
- R03 run 49821254464: parsed JSON records by field, not key order; full rerun
  passed. No change to candidate source, protocol, or timeout.

V03 qualifies actual Adapter pairing and control behavior, not real IP
checksums, complete MTU qualification, VLAN, or GSO. Those remain V04; V05
architecture, V06 actual Incus topology and V07 live HY2 are separate.
