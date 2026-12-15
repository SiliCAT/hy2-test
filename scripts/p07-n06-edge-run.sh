#!/usr/bin/env bash
# Portable N06.E driver: root caller, temporary network namespace per invocation.
set -Eeuo pipefail
export LC_ALL=C
unset PYTHONOPTIMIZE
test "$(id -u)" = 0
ROOT=$(cd -- "$(dirname -- "$0")/.." && pwd)
BIN=$(realpath -- "${1:?path to frozen native binary}")
mode=${2:?local or collision}
case "$mode" in local|collision) ;; *) exit 2;; esac
printf '%s  %s\n' \
    69c549119dd7ea9f4e9383ca05abae4e53ddabeff8566d33a8a10b7ba5c6a97f \
    "$BIN" | sha256sum -c -
test -x "$BIN"
parent=$(readlink /proc/self/ns/net)
before=$(cat /proc/sys/net/ipv4/ip_local_port_range)
reserved=$(cat /proc/sys/net/ipv4/ip_local_reserved_ports)
rc=0
timeout --kill-after=5s 90s unshare --net -- \
    python3 -u "$ROOT/scripts/p07-n06-edge.py" "$BIN" "$parent" "$mode" || rc=$?
test "$(readlink /proc/self/ns/net)" = "$parent"
test "$(cat /proc/sys/net/ipv4/ip_local_port_range)" = "$before"
test "$(cat /proc/sys/net/ipv4/ip_local_reserved_ports)" = "$reserved"
echo "PASS: parent namespace sysctls unchanged"
if (( rc )); then exit "$rc"; fi
echo "PASS: N06.E isolated runner $mode"
