# P07 V05 — native amd64/arm64 and ARMv5 cross qualification v0.1

Disposition: V05 defined architecture matrix CLOSED / PASS. Native target
data plane passed on amd64 and arm64. ARMv5 is cross-build, static ISA/ABI
audit and QEMU ARM926 CLI/ABI qualified; **real ARMv5 kernel and packet/TAP
data plane not tested**. Real target deployment and remaining V04 coverage
limitations are not closed by this result.

## Provenance and frozen source

- Branch test/p07-af-packet, accepted commit
  6683459c8f7f1807333934338d1639d739dce87f.
- [Actions run 49868858984](https://github.com/SiliCAT/hy2-test/actions/runs/49868858984),
  all three architecture jobs success. amd64 153673335010, arm64
  153673334568, armv5 153673335138.
- Candidate C blob 6728171e7d5c032b4abc4e83beacb7ca855f8736, SHA256
  95ffb8b11a72adc5485084692e7b92e5669c04da2a23369e87b45962bf345c3f,
  unchanged from V02–V04; neither UDP protocol nor existing test fixtures changed.
- R01 run 49868640928, commit 0f44d581: all three build recipes reached
  new ABI probe but GCC rejected CMSG_NXTHDR in boolean context via
  -Werror=address in the musl macro. R02 materialized the pointer before
  comparing with NULL, same assertion, all warnings still fatal; no
  Adapter/toolchain modification. Both original build recipes retain
  flags, with opt-in V05 ABI probe only.

## Exact candidate identity

| Architecture | Binary | Size B | SHA256 |
|---|---|---:|---|
| amd64 (native) | hy2-adapter-linux-amd64 | 59040 | 34941812ff433cd832c3bd98a14e391b97b03beb6c32c30fb017517bb48189ef |
| arm64 / aarch64 (native) | hy2-adapter-linux-arm64 | 67208 | 651d033b267f187efa1ed6060dd35bd007a05b70aa9afef6a60af5d424c8f3c4 |
| ARMv5TE (cross) | hy2-adapter-linux-armv5 | 54344 | e17dec98961df1f4749cf60818c61c375982af7e91ee039221ab06805a082365 |

All ELF little-endian EXEC, static stripped, no INTERP/NEEDED/DYNAMIC.
LP64 binaries ELF64 x86-64/AArch64, ARMv5 ELF32 ARM flags 0x5000200
EABI5 soft-float. amd64 digest reproduces accepted V02/V03/V04; not a
general toolchain reproducibility claim. Each architecture has its own
candidate.json and SHA256SUMS. CLI v1.3 V02.01 exactly 40/40 per arch.

## Verified layout and constants

| ABI quantity | amd64 | arm64 | ARMv5 |
|---|---:|---:|---:|
| pointer (B) | 8 | 8 | 4 |
| time_t (B) | 8 | 8 | 8 |
| ifreq | 40 | 40 | 32 |
| sockaddr_ll / tpacket_auxdata | 20 / 20 | 20 / 20 | 20 / 20 |
| packet_mreq / tpacket_stats | 16 / 8 | 16 / 8 | 16 / 8 |
| msghdr | 56 | 56 | 28 |
| cmsghdr | 16 | 16 | 12 |
| CMSG_LEN(20) / CMSG_SPACE(20) | 36 / 40 | 36 / 40 | 32 / 32 |
| sockaddr_nl / nlmsghdr / ifinfomsg / rtattr | 12/16/16/4 | 12/16/16/4 | 12/16/16/4 |
| cap_header / cap_data | 8/12 | 8/12 | 8/12 |
| timeval | 16 | 16 | 16 |
| SO_RCVTIMEO | 20 | 20 | 66 |
| PACKET_IGNORE_OUTGOING header | yes | yes | yes |
| TP_STATUS_GSO_TCP header | yes | yes | yes |

Static asserts also check field offsets, packet constants, TUN ioctl
numbers, CAP_NET_RAW, CAP_AMBIENT, and native CMSG traversal. All three
pass; ARMv5 64-bit time_t/16B timeval and SO_RCVTIMEO 66 require real
kernel time64/socket behavior to be checked on target, not inferred
from QEMU user ABI. Compile-time header support does not establish
running target kernel support.

## Native behavior

Both native ELF candidates passed actual nonroot V02.02–04 admission,
bidirectional smoke, wrong configuration and runtime rejection; four
V03.01–04 actual TAP/packet pair combinations, 40 exact frames and
eight expected timeout process exits per arch. Time from receiver
control-block injection to timeout:

| Case | amd64 s | arm64 s |
|---|---:|---:|
| V03.01 | 27.459 | 27.451 |
| V03.02 | 27.453 | 27.444 |
| V03.03 | 27.456 | 27.441 |
| V03.04 | 27.454 | 27.451 |

V04.01–04 all rc=0 on both, exact counters and independent capture:
- MTU1500 11 exact per direction plus sentinel; oversize 1, truncated 2,
  VLAN 4. MTU1350 10 exact per direction plus sentinel; oversize 3, VLAN 4.
- Real UDP/TCP checksum offload: 2 checksum-pending drops, 2 complete
  accepted valid frames on both.
- Both actual dual-stack AF_PACKET pairs: client 20 frames / 11688B,
  server 18 frames / 11536B; real TCP/UDP application equality, full
  MTU ping and independent wire checksums; zero abnormal drops.
- All runtime runners rc=0, parent netns unchanged, staged binary
  cleanup for V03/V04. Full old V03 historical five-script suite and
  V04.05–07 supplemental pressure/GSO were not rerun by V05; their
  accepted evidence remains at prior amd64 runs.

## ARMv5 ISA audit

Pinned inherited OpenWrt 25.12.0 Kirkwood GCC14.3.0 toolchain archive
SHA256 f613aae4e12197da42d4a18a8e5b729d3c6770e48c723b98c7f2090add543a1e.
ARM926 QEMU user ABI/CLI success. Candidate mapping symbols (not
instruction counts): ARM 215, Thumb 0, data 187. Application object
Tag_THUMB_ISA_use Thumb-1; linked ELF Thumb-2 attribute. Independent
archive inspection: libc.a(atomics.o) the Thumb-2 marked contributor,
linked .text size 0x9c, as in N07.03.A. Seven v5TE objdump UNDEFINED
encodings are in __a_barrier_v7 (1), __a_cas_v6 (2), __a_cas_v7 (4);
no claim that every ARM-mode instruction is v5TE. Retain earlier
musl runtime-selected atomics/kuser helper caveat, no ELF rewriting.
Runtime privilege contraction, netlink, ancillary data, timers and
L2/UDP transfer must be tested on the true ARMv5 Linux target.

## Artifacts and independent verification

| Arch | artifact ID | ZIP bytes | ZIP SHA256 | ZIP entries |
|---|---:|---:|---|---:|
| amd64 | 17032842313 | 87891 | 53911989e456c29af594f936958e2e4769a44ca2faafe438ed653406d4767ca0 | 37 |
| arm64 | 17033920162 | 94128 | 542cbf03069c91b808d3353354bce012126a19dd668519e7ef844cda23df5286 | 37 |
| armv5 | 17032194852 | 211848 | 9620fed63560d08b6eb96c02547ad17d4c9eaba9064b9bf162e6663128bab1d6 | 35 |

Artifacts named p07-v05-ARCH-49868858984-1, expiry 2027-01-15.
All three ZIPs independently downloaded and verified against Actions
digest, CRC of every entry, candidate.json (source/commit/size/hash),
SHA256SUMS and extracted binary bytes; independent file/readelf and
artifact verdict.txt inspection. No publication to main or production.

V06 real Incus and actual target-host validation and V07 live HY2
remain next; carry ARMv5 physical-machine admission as separate gate.
