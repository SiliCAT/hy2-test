#!/usr/bin/env bash
# Portable N06.E driver: root caller, temporary network namespace per invocation.
set -Eeuo pipefail
export LC_ALL=C
unset PYTHONOPTIMIZE
test "$(id -u)" = 0
ROOT=$(cd -- "$(dirname -- "$0")/.." && pwd)
BIN=$(realpath -- "${1:?path to native binary}")
mode=${2:?local or collision}
case "$mode" in local|collision) ;; *) exit 2;; esac
# Explicit candidate identity; omitted third argument retains frozen baseline.
expected=${3-69c549119dd7ea9f4e9383ca05abae4e53ddabeff8566d33a8a10b7ba5c6a97f}
if (( $# > 3 )) || [[ ! $expected =~ ^[0-9a-f]{64}$ ]]; then
    echo "FAIL: invalid expected SHA256" >&2
    exit 2
fi
printf 'Expected candidate SHA256: %s\n' "$expected"
printf '%s  %s\n' \
    "$expected" \
    "$BIN" | sha256sum -c -
test -x "$BIN"
# A 0755 file is not executable by the service user if a parent directory
# is private (e.g. the hosted runner's home). Do not relax workspace ACLs.
command -v namei >/dev/null
command -v runuser >/dev/null
namei -l "$BIN"
stage=$(mktemp -d /tmp/dtq-n06e-bin.XXXXXXXX)
cleanup() {
    local rc=$?
    trap - EXIT
    if rm -rf -- "$stage" && [[ ! -e "$stage" ]]; then
        echo "PASS: staged executable cleanup"
    else
        echo "FAIL: staged executable cleanup" >&2
        rc=1
    fi
    exit "$rc"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
install -o root -g root -m 0755 "$BIN" "$stage/hy2-adapter"
chmod 0755 "$stage"
BIN="$stage/hy2-adapter"
printf '%s  %s\n' \
    "$expected" \
    "$BIN" | sha256sum -c -
namei -l "$BIN"
runuser -u hy2-tap -- "$BIN" --help
echo "PASS: staged binary executable as hy2-tap"
parent=$(readlink /proc/self/ns/net)
before=$(cat /proc/sys/net/ipv4/ip_local_port_range)
reserved=$(cat /proc/sys/net/ipv4/ip_local_reserved_ports)
rc=0
timeout --kill-after=5s 90s unshare --net -- \
    python3 -u "$ROOT/scripts/p07-n06-edge.py" "$BIN" "$parent" "$mode" --expected-sha256 "$expected" || rc=$?
test "$(readlink /proc/self/ns/net)" = "$parent"
test "$(cat /proc/sys/net/ipv4/ip_local_port_range)" = "$before"
test "$(cat /proc/sys/net/ipv4/ip_local_reserved_ports)" = "$reserved"
echo "PASS: parent namespace sysctls unchanged"
if (( rc )); then exit "$rc"; fi
echo "PASS: N06.E isolated runner $mode"
