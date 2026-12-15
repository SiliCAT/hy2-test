#!/usr/bin/env bash
# N07.04.04 ARMv5 resource observation, one role per isolated invocation.
set -Eeuo pipefail
export LC_ALL=C
unset PYTHONOPTIMIZE
test "$(id -u)" = 0
test "$#" = 3
case "$(uname -m)" in armv5tel|armv5tejl) ;; *) echo 'FAIL: ARMv5 target required'; exit 2;; esac
ROOT=$(cd -- "$(dirname -- "$0")" && pwd)
BIN=$(realpath -- "$1")
user=$2
role=$3
case "$role" in client|server) ;; *) exit 2;; esac
test "$(id -u "$user")" -ne 0
test "$(id -g "$user")" -ne 0
for cmd in ip python3 unshare timeout install sha256sum mktemp readlink; do
    command -v "$cmd" >/dev/null
done
test -c /dev/net/tun
python3 -c 'import struct,sys,socket; assert struct.calcsize("P")==4 and sys.byteorder=="little" and hasattr(socket,"AF_PACKET")'
echo '===== Before experiment ====='
grep -E '^(MemTotal|MemAvailable|SwapTotal|SwapFree):' /proc/meminfo
available=$(awk '$1=="MemAvailable:"{print $2}' /proc/meminfo)
# Conservative entry gate, not a proof of adequate peak memory.
if [[ ! $available =~ ^[0-9]+$ ]] || (( available < 16384 )); then
    echo 'BLOCKED: less than 16 MiB MemAvailable before experiment' >&2
    exit 1
fi
expected=677d6cb42006fc1fd5e70c6ca673fd31cc67897b17fbfaa7860492171200d7cc
printf '%s  %s\n' "$expected" "$BIN" | sha256sum -c -
test "$(wc -c < "$BIN")" = 37960
stage=$(mktemp -d /tmp/dtq-n0704-resource.XXXXXXXX)
cleanup() {
    local rc=$?
    trap - EXIT
    if rm -rf -- "$stage" && [[ ! -e $stage ]]; then echo 'PASS: temporary candidate cleanup'; else rc=1; fi
    exit "$rc"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
install -o root -g root -m 0755 "$BIN" "$stage/hy2-adapter"
chmod 0755 "$stage"
printf '%s  %s\n' "$expected" "$stage/hy2-adapter" | sha256sum -c -
parent=$(readlink /proc/self/ns/net)
before=$(cat /proc/sys/net/ipv4/ip_local_port_range)
reserved=$(cat /proc/sys/net/ipv4/ip_local_reserved_ports)
rc=0
timeout --kill-after=5s 100s unshare --net -- \
    python3 -u "$ROOT/p07-n07-target-resource.py" "$stage/hy2-adapter" "$parent" "$user" "$role" || rc=$?
test "$(readlink /proc/self/ns/net)" = "$parent"
test "$(cat /proc/sys/net/ipv4/ip_local_port_range)" = "$before"
test "$(cat /proc/sys/net/ipv4/ip_local_reserved_ports)" = "$reserved"
echo 'PASS: parent namespace and port sysctls unchanged'
echo '===== After experiment ====='
grep -E '^(MemTotal|MemAvailable|SwapTotal|SwapFree):' /proc/meminfo
exit "$rc"
