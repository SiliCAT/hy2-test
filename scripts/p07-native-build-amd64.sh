#!/usr/bin/env bash
# N04 amd64 musl build + static ELF and CLI qualification (Debian/Ubuntu build host).
set -Eeuo pipefail
export LC_ALL=C
umask 022
ROOT=$(cd -- "$(dirname -- "$0")/.." && pwd)
OUT=$(realpath -m -- "${1:-$ROOT/build/native}")
SRC="$ROOT/prototypes/external-tap/native/adapter.c"
test "$(uname -m)" = x86_64
for cmd in gcc musl-gcc readelf strip file sha256sum dpkg-query; do
    command -v "$cmd" >/dev/null || { echo "FAIL: missing $cmd" >&2; exit 1; }
done
triplet=$(gcc -dumpmachine)
test "$triplet" = x86_64-linux-gnu
mkdir -p "$OUT/evidence" "$OUT/dist"
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
# Export only Linux UAPI directories, not the glibc include tree.
mkdir "$tmp/uapi"
for dir in linux asm-generic; do
    test -d "/usr/include/$dir"
    ln -s "/usr/include/$dir" "$tmp/uapi/$dir"
done
test -d "/usr/include/$triplet/asm"
ln -s "/usr/include/$triplet/asm" "$tmp/uapi/asm"
flags=(-std=c11 -Os -Wall -Wextra -Wpedantic -Werror -fstack-protector-strong
       -ffunction-sections -fdata-sections -static -Wl,--gc-sections -isystem "$tmp/uapi")
{
    uname -a
    dpkg-query -W gcc musl musl-dev musl-tools linux-libc-dev binutils
    musl-gcc --version
    sha256sum "$SRC"
    printf 'flags: '; printf '%q ' "${flags[@]}"; printf '\n'
} | tee "$OUT/evidence/toolchain.txt"
if musl-gcc "${flags[@]}" -v "$SRC" -o "$tmp/adapter" 2>"$OUT/evidence/compiler.log"; then
    :
else
    rc=$?
    cat "$OUT/evidence/compiler.log" >&2
    exit "$rc"
fi
strip --strip-unneeded "$tmp/adapter"
BIN="$tmp/adapter"
file "$BIN" | tee "$OUT/evidence/file.txt"
readelf -h -l -d -W "$BIN" | tee "$OUT/evidence/elf.txt"
grep -Eq 'Class:[[:space:]]+ELF64' "$OUT/evidence/elf.txt"
grep -Eq 'Machine:[[:space:]]+Advanced Micro Devices X86-64' "$OUT/evidence/elf.txt"
if grep -Eq 'INTERP|NEEDED|DYNAMIC' "$OUT/evidence/elf.txt"; then
    echo 'FAIL: dynamic linkage found' >&2; exit 1
fi
cat > "$tmp/abi.c" <<'C'
#define _GNU_SOURCE
#include <stddef.h>
#include <stdio.h>
#include <net/if.h>
#include <sys/ioctl.h>
#include <linux/if_tun.h>
int main(void) {
    printf("pointer=%zu ifreq=%zu ifr_flags_offset=%zu IFNAMSIZ=%d\n",
        sizeof(void *), sizeof(struct ifreq), offsetof(struct ifreq, ifr_flags), IFNAMSIZ);
    printf("TUNSETIFF=0x%08lx TUNGETIFF=0x%08lx SIOCGIFFLAGS=0x%08lx\n",
        (unsigned long)TUNSETIFF, (unsigned long)TUNGETIFF, (unsigned long)SIOCGIFFLAGS);
    return 0;
}
C
musl-gcc "${flags[@]}" "$tmp/abi.c" -o "$tmp/abi"
"$tmp/abi" | tee "$OUT/evidence/abi.txt"
expect() {
    local want=$1 rc=0; shift
    "$BIN" "$@" || rc=$?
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
install -m 0755 "$BIN" "$OUT/dist/hy2-adapter-linux-amd64"
(
    cd "$OUT/dist"
    sha256sum hy2-adapter-linux-amd64 > SHA256SUMS
    wc -c hy2-adapter-linux-amd64
    cat SHA256SUMS
) | tee "$OUT/evidence/artifact.txt"
echo 'PASS: N04 amd64 musl build / ELF / ABI / CLI smoke (no TAP dataplane)'
