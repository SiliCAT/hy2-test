#!/usr/bin/env bash
# N07.03: official OpenWrt Kirkwood toolchain, ARMv5TE little-endian soft-float.
# Cross-build and QEMU user CLI/ABI only. No emulated TAP qualification.
set -Eeuo pipefail
export LC_ALL=C
umask 022
ROOT=$(cd -- "$(dirname -- "$0")/.." && pwd)
OUT=$(realpath -m -- "${1:-$ROOT/build/native-armv5}")
SRC="$ROOT/prototypes/external-tap/native/adapter.c"
name=openwrt-toolchain-25.12.0-kirkwood-generic_gcc-14.3.0_musl_eabi.Linux-x86_64.tar.zst
url="https://downloads.openwrt.org/releases/25.12.0/targets/kirkwood/generic/$name"
digest=f613aae4e12197da42d4a18a8e5b729d3c6770e48c723b98c7f2090add543a1e
test "$(uname -m)" = x86_64
for cmd in curl tar zstd sha256sum readelf file qemu-arm find realpath timeout; do
    command -v "$cmd" >/dev/null
done
mkdir -p "$OUT/evidence" "$OUT/dist"
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
printf '%s\n%s\n' "$url" "$digest" | tee "$OUT/evidence/toolchain-source.txt"
curl --fail --location --retry 3 --max-time 300 "$url" -o "$tmp/$name"
printf '%s  %s\n' "$digest" "$tmp/$name" | sha256sum -c -
mkdir "$tmp/toolchain"
tar --zstd -xf "$tmp/$name" -C "$tmp/toolchain"
# Exact compiler identity is checked after locating the official archive's bin directory.
find "$tmp/toolchain" -name 'arm*-gcc' -print | tee "$OUT/evidence/compiler-paths.txt"
mapfile -t compilers < <(find "$tmp/toolchain" -path '*/bin/arm-openwrt-linux-muslgnueabi-gcc' -print)
if (( ${#compilers[@]} != 1 )); then
    mapfile -t compilers < <(find "$tmp/toolchain" -path '*/bin/arm-openwrt-linux-gcc' -print)
fi
test "${#compilers[@]}" = 1
CC="${compilers[0]}"
test -x "$CC"
export PATH="$(dirname "$CC"):$PATH"
export STAGING_DIR="$(dirname "$(dirname "$CC")")"
triplet=$("$CC" -dumpmachine)
case "$triplet" in arm*musl*eabi) ;; *) echo "FAIL: unexpected target $triplet"; exit 1;; esac
test "$("$CC" -dumpfullversion)" = 14.3.0
STRIP=$("$CC" -print-prog-name=strip)
OBJDUMP=$("$CC" -print-prog-name=objdump)
libgcc=$("$CC" -print-libgcc-file-name)
libc=$("$CC" -print-file-name=libc.a)
test -f "$libc"
case "$(realpath "$libc")" in "$tmp/toolchain/"*) ;; *) echo "FAIL: libc.a outside pinned toolchain"; exit 1;; esac
flags=(-std=c11 -Os -Wall -Wextra -Wpedantic -Werror -fstack-protector-strong
       -ffunction-sections -fdata-sections -static -Wl,--gc-sections
       -march=armv5te -marm -mfloat-abi=soft -mlittle-endian)
{
    uname -a
    "$CC" --version
    "$CC" -dumpmachine
    "$CC" -print-sysroot
    printf 'libc.a=%s\n' "$libc"
    sha256sum "$libc" "$SRC"
    qemu-arm --version
    printf 'flags: '; printf '%q ' "${flags[@]}"; printf '\n'
} | tee "$OUT/evidence/toolchain.txt"
"$CC" "${flags[@]}" -dM -E -x c /dev/null > "$OUT/evidence/macros.txt"
grep -E '^#define (__ARM_ARCH|__ARM_EABI__|__SOFTFP__|__ARMEL__|__SIZEOF_POINTER__) ' "$OUT/evidence/macros.txt"
grep -Eq '^#define __ARM_ARCH 5$' "$OUT/evidence/macros.txt"
grep -Eq '^#define __ARM_ARCH_5TE__ 1$' "$OUT/evidence/macros.txt"
grep -Eq '^#define __SOFTFP__ 1$' "$OUT/evidence/macros.txt"
grep -Eq '^#define __ARMEL__ 1$' "$OUT/evidence/macros.txt"
grep -Eq '^#define __ARM_EABI__ 1$' "$OUT/evidence/macros.txt"
if grep -q '^#define __ARM_PCS_VFP ' "$OUT/evidence/macros.txt"; then exit 1; fi
if "$CC" "${flags[@]}" -Wl,-Map,"$OUT/evidence/link.map" -v "$SRC" -o "$tmp/adapter" 2>"$OUT/evidence/compiler.log"; then
    :
else
    rc=$?
    cat "$OUT/evidence/compiler.log" >&2
    exit "$rc"
fi
# N07.03.A: inspect the actual linked code BEFORE stripping mapping symbols.
# The Thumb ISA build attribute describes permission, not executed instructions.
readelf -A "$tmp/adapter" > "$OUT/evidence/unstripped-attributes.txt"
readelf -sW "$tmp/adapter" > "$OUT/evidence/unstripped-symbols.txt"
readelf -SW "$tmp/adapter" > "$OUT/evidence/unstripped-sections.txt"
"$OBJDUMP" -d "$tmp/adapter" > "$OUT/evidence/disassembly.txt"
awk '$NF ~ /^\$[atd](\.|$)/ { print }' \
    "$OUT/evidence/unstripped-symbols.txt" > "$OUT/evidence/mapping-symbols.txt"
# Show application-object attributes independently of linked runtime objects.
"$CC" "${flags[@]}" -c "$SRC" -o "$tmp/adapter.o"
readelf -A "$tmp/adapter.o" > "$OUT/evidence/adapter-object-attributes.txt"
# Archive-wide attributes are diagnostic only; link.map shows selected members.
readelf -A "$libc" > "$OUT/evidence/libc-attributes.txt"
readelf -A "$libgcc" > "$OUT/evidence/libgcc-attributes.txt"
for f in crt1.o crti.o crtn.o crtbeginT.o crtend.o; do
    p=$("$CC" -print-file-name="$f")
    if [[ -f $p ]]; then
        printf '\n===== %s =====\n' "$p"
        readelf -A "$p"
    fi
done > "$OUT/evidence/crt-attributes.txt"
{
    cat "$OUT/evidence/adapter-object-attributes.txt"
    cat "$OUT/evidence/unstripped-attributes.txt"
    awk '
        $NF ~ /^\$a(\.|$)/ {a++}
        $NF ~ /^\$t(\.|$)/ {t++}
        $NF ~ /^\$d(\.|$)/ {d++}
        END {printf "mapping ARM=%d Thumb=%d data=%d\n",a,t,d}
    ' "$OUT/evidence/mapping-symbols.txt"
    for f in libc libgcc crt; do
        echo "===== $f Thumb-2 attribute contributors (archive-wide, not necessarily linked) ====="
        awk '/^File:|^===== /{member=$0} /Tag_THUMB_ISA_use: Thumb-2/{print member; print}' \
            "$OUT/evidence/$f-attributes.txt"
    done
} | tee "$OUT/evidence/isa-audit.txt"
"$STRIP" --strip-unneeded "$tmp/adapter"
BIN="$tmp/adapter"
file "$BIN" | tee "$OUT/evidence/file.txt"
readelf -h -l -d -A -W "$BIN" | tee "$OUT/evidence/elf.txt"
grep -Eq 'Class:[[:space:]]+ELF32' "$OUT/evidence/elf.txt"
grep -Eq 'Data:.*little endian' "$OUT/evidence/elf.txt"
grep -Eq 'Type:[[:space:]]+EXEC' "$OUT/evidence/elf.txt"
grep -Eq 'Machine:[[:space:]]+ARM[[:space:]]*$' "$OUT/evidence/elf.txt"
grep -Eq 'Flags:.*Version5 EABI.*soft-float ABI' "$OUT/evidence/elf.txt"
grep -Eq 'Tag_CPU_arch:[[:space:]]+v5TE[[:space:]]*$' "$OUT/evidence/elf.txt"
if grep -Eq 'INTERP|NEEDED|DYNAMIC|Tag_ABI_VFP_args:.*VFP registers' "$OUT/evidence/elf.txt"; then
    echo 'FAIL: linkage or hard-float ABI'; exit 1
fi
cat > "$tmp/abi.c" <<'C'
#define _GNU_SOURCE
#include <stddef.h>
#include <stdio.h>
#include <time.h>
#include <net/if.h>
#include <sys/ioctl.h>
#include <linux/if_tun.h>
_Static_assert(sizeof(void *) == 4, "ILP32 required");
_Static_assert(sizeof(struct ifreq) == 32, "ifreq ABI mismatch");
_Static_assert(offsetof(struct ifreq, ifr_flags) == 16, "ifr_flags offset mismatch");
_Static_assert(IFNAMSIZ == 16, "IFNAMSIZ mismatch");
_Static_assert(TUNSETIFF == 0x400454caUL, "TUNSETIFF mismatch");
_Static_assert(TUNGETIFF == 0x800454d2UL, "TUNGETIFF mismatch");
_Static_assert(SIOCGIFFLAGS == 0x8913UL, "SIOCGIFFLAGS mismatch");
int main(void) {
    printf("pointer=%zu ifreq=%zu ifr_flags_offset=%zu IFNAMSIZ=%d time_t=%zu\n",
        sizeof(void *), sizeof(struct ifreq), offsetof(struct ifreq, ifr_flags), IFNAMSIZ, sizeof(time_t));
    printf("TUNSETIFF=0x%08lx TUNGETIFF=0x%08lx SIOCGIFFLAGS=0x%08lx\n",
        (unsigned long)TUNSETIFF, (unsigned long)TUNGETIFF, (unsigned long)SIOCGIFFLAGS);
    return 0;
}
C
"$CC" "${flags[@]}" "$tmp/abi.c" -o "$tmp/abi"
timeout 10s qemu-arm -cpu arm926 "$tmp/abi" | tee "$OUT/evidence/abi.txt"
# Optional V05 ABI audit; use the exact pinned target toolchain and ARM926.
if [[ ${P07_V05_ABI:-0} == 1 ]]; then
    "$CC" "${flags[@]}" "$ROOT/scripts/p07-v05-af-packet-abi.c" -o "$tmp/v05-abi"
    timeout 10s qemu-arm -cpu arm926 "$tmp/v05-abi" | tee "$OUT/evidence/v05-af-packet-abi.txt"
fi
expect() {
    local want=$1 rc=0; shift
    timeout 10s qemu-arm -cpu arm926 "$BIN" "$@" || rc=$?
    test "$rc" = "$want"
    printf 'PASS: exit %s for' "$rc"; printf ' %q' "$@"; printf '\n'
}
{
    expect 0 --help
    expect 2
    expect 2 client
    expect 2 client --tap tap0 --port 0
    expect 2 server --tap tap0 --port 65536
    expect 2 server --tap tap0 --port -1
    expect 2 client --tap tap0 --port 19002x
    expect 2 client --tap abcdefghijklmnop --port 19002
    expect 2 client --tap tap0 --tap tap1
    expect 2 unknown --tap tap0 --port 19002
    test ! -e /sys/class/net/dtq-no-such-if
    expect 1 client --tap dtq-no-such-if --port 19002
    # E07.D04 explicit IPv4 CLI, before opening TAP.
    expect 2 client --tap tap0 --bind 0.0.0.0:0 --peer 192.0.2.1:19002
    expect 2 client --tap tap0 --bind 192.0.2.2:0 --peer 192.0.2.1:0
    expect 2 client --tap tap0 --bind 192.0.2.2:19002 --peer 192.0.2.2:19002
    expect 2 client --tap tap0 --bind 192.0.2.2:0 --peer example.invalid:19002
    expect 2 client --tap tap0 --bind 192.0.2.2:0 --peer 224.0.0.1:19002
    expect 2 client --tap tap0 --bind 192.0.2.2:0 --peer 192.0.2.1:65536
    expect 2 client --tap tap0 --port 19002 --peer 192.0.2.1:19002
    expect 2 client --tap tap0 --bind 192.0.2.2:0 --allow-source 192.0.2.1
    expect 2 server --tap tap0 --bind 192.0.2.2:0 --allow-source 192.0.2.1
    expect 2 server --tap tap0 --bind 192.0.2.2:19003 --allow-source 192.0.2.0/24
    expect 2 server --tap tap0 --bind 192.0.2.2:19003 --peer 192.0.2.1:19002
    expect 2 server --tap tap0 --bind 192.0.2.2:19003 --bind 192.0.2.1:19003
    expect 1 client --tap dtq-no-such-if --bind 192.0.2.2:0 --peer 192.0.2.1:19002
    expect 1 server --tap dtq-no-such-if --bind 192.0.2.2:19003 --allow-source 192.0.2.1
    expect 1 client --tap dtq-no-such-if --bind 192.0.2.2:19002 --peer 192.0.2.1:19002
    test ! -e /sys/class/net/dtq-no-such-if
} 2>&1 | tee "$OUT/evidence/cli.txt"
install -m 0755 "$BIN" "$OUT/dist/hy2-adapter-linux-armv5"
(
    cd "$OUT/dist"
    sha256sum hy2-adapter-linux-armv5 > SHA256SUMS
    wc -c hy2-adapter-linux-armv5
    cat SHA256SUMS
) | tee "$OUT/evidence/artifact.txt"
# CLI v1.2 is a new candidate, not the frozen N07 binary.
# Historical exact-hash reproduction remains at the N07 source commit.
echo 'PASS: E07.D04 new ARMv5 candidate identity recorded (not N07 frozen ELF)'
echo 'PASS: N07.03 ARMv5TE soft-float cross-build / ELF / ABI / QEMU CLI (no real TAP dataplane)'
