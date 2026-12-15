#!/usr/bin/env bash
# E07.D06: staged candidate, fresh outer netns, no host network writes.
set -Eeuo pipefail
export LC_ALL=C
unset PYTHONOPTIMIZE
test "$(id -u)" = 0
ROOT=$(cd -- "$(dirname -- "$0")/.." && pwd)
test "$#" = 2
BIN=$(realpath -- "$1")
expected=$2
[[ $expected =~ ^[0-9a-f]{64}$ ]] || { echo 'FAIL: invalid expected SHA256' >&2; exit 2; }
printf '%s  %s\n' "$expected" "$BIN" | sha256sum -c -
test -x "$BIN"
python3 -c 'import os; assert hasattr(os,"setns"), "Python 3.12+ os.setns required"'
stage=$(mktemp -d /tmp/dtq-e07d06-bin.XXXXXXXX)
cleanup() {
    local rc=$?
    trap - EXIT
    if rm -rf -- "$stage" && [[ ! -e "$stage" ]]; then
        echo 'PASS: staged executable cleanup'
    else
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
printf '%s  %s\n' "$expected" "$BIN" | sha256sum -c -
runuser -u hy2-tap -- "$BIN" --help
parent=$(readlink /proc/self/ns/net)
before=$(cat /proc/sys/net/ipv4/ip_local_port_range)
reserved=$(cat /proc/sys/net/ipv4/ip_local_reserved_ports)
rc=0
timeout --kill-after=5s 90s unshare --net -- \
    python3 -u "$ROOT/scripts/p07-e07-address.py" "$BIN" "$parent" "$expected" || rc=$?
test "$(readlink /proc/self/ns/net)" = "$parent"
test "$(cat /proc/sys/net/ipv4/ip_local_port_range)" = "$before"
test "$(cat /proc/sys/net/ipv4/ip_local_reserved_ports)" = "$reserved"
echo 'PASS: parent namespace sysctls unchanged'
if (( rc )); then exit "$rc"; fi
echo 'PASS: E07.D06 isolated runner'
