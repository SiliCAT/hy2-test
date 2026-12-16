# P07 V05 — multi-architecture build and AF_PACKET ABI qualification

Status: V05 defined matrix ACCEPTED / PASS; see
results/P07/v05-multiarch-qualification-v0.1.md. ARMv5 real target
functional acceptance is still open. V04 observed matrix closed
at the preceding archive commit 94bd463; see results/P07/v04-closeout-v0.1.md.
Frozen candidate source SHA256:
95ffb8b11a72adc5485084692e7b92e5669c04da2a23369e87b45962bf345c3f.
No Adapter C or UDP protocol changes. amd64 must reproduce the accepted V02–04
binary SHA256 34941812ff433cd832c3bd98a14e391b97b03beb6c32c30fb017517bb48189ef.

| Gate | amd64 | arm64 (aarch64) | ARMv5TE |
|---|---|---|---|
| V05.01 toolchain/static ELF | native musl | native musl | pinned OpenWrt Kirkwood GCC14.3.0 musl EABI soft-float |
| V05.02 AF_PACKET/TAP ABI | native run | native run | ARM926 QEMU user run |
| V05.03 CLI v1.3 both backends | native V02.01 | native V02.01 | exact same CLI vector under QEMU ARM926 |
| V05.04 native admission + interoperability | actual V02.02–04 and V03.01–04 | actual V02.02–04 and V03.01–04 | **not tested** |
| V05.05 native core data plane | actual V04.01–04 | actual V04.01–04 | **not tested** |

Reuse existing LP64 native and ARMv5 cross build recipes. The only edits
to those scripts are opt-in P07_V05_ABI=1 probes compiled with the same
flags, include directories, sysroot and execution mode before deleting
the temporary toolchain. Legacy invocations without the option are
unchanged. The probe checks pointer, time_t, ifreq/TUN ioctls, sockaddr_ll,
tpacket_auxdata and offsets, packet_mreq, packets statistics, msghdr and
cmsghdr layout/alignment, netlink, capabilities and UAPI constants. It
checks CMSG_FIRSTHDR/DATA/NXTHDR on the target layout, reports compile-time
PACKET_IGNORE_OUTGOING and TP_STATUS_GSO_TCP availability and actual
SO_RCVTIMEO/timeval representation. This is a layout/constant probe, not
a simulated kernel syscall compatibility test. ARMv5 pinned toolchain
also retains the inherited ELF attributes, link map, disassembly, mapping
symbols and soft-float static EABI5 checks. New Thumb code would require
additional ISA review; no rewriting of ELF attributes. Earlier N07
finding of musl runtime-selected v6/v7 instruction paths still applies
as a caveat, not an assertion of their execution on ARMv5.

Native runtime uses the existing V02 admission, four actual V03 adapter
pair combinations and V04.01–04 core fixtures. Parallel groups are
independent network namespaces on the same native runner, no shared
network configuration. All runs are against the newly built static
candidate, checked by hash and staged by the existing runners. V04.05–07
supplemental stress and lifecycle remain accepted on amd64 only; do not
infer complete arm64 pressure qualification or ARMv5 actual data plane.

Separate matrix jobs retain arch, source/binary SHA256, size, ABI,
toolchain, CLI, native logs and verdict, plus candidate manifest. Failed
job does not cancel other architectures; upload failure evidence too.
Do not classify ARMv5 QEMU CLI or compile-time ABI as real Pogoplug
AF_PACKET/TAP/privilege/MTU/control timer acceptance. Real ARMv5 target
qualification remains an explicit next target-machine activity.

### R01 / R02

R01 run 49868640928: all three builds reached the new ABI probe but
GCC rejected direct boolean use of the musl CMSG_NXTHDR macro with
-Werror=address. R02 materializes the returned pointer before comparing
with NULL; same ABI assertion, compiler warnings stay fatal. No source,
toolchain or candidate build option changes.
