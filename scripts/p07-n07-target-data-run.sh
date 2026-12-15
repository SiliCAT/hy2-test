#!/usr/bin/env bash
# N07.04.03 ARMv5: reuse N06.I/E, one isolated case per invocation.
set -Eeuo pipefail
export LC_ALL=C
unset PYTHONOPTIMIZE
test "$(id -u)" = 0
test "$#" = 3
case "$(uname -m)" in armv5tel|armv5tejl) ;; *) echo 'FAIL: ARMv5 target required'; exit 2;; esac
ROOT=$(cd -- "$(dirname -- "$0")" && pwd)
BIN=$(realpath -- "$1")
user=$2
mode=$3
case "$mode" in client|server|local|collision) ;; *) exit 2;; esac
test "$(id -u "$user")" -ne 0
test "$(id -g "$user")" -ne 0
for cmd in ip python3 unshare timeout install sha256sum mktemp readlink; do
    command -v "$cmd" >/dev/null
done
if [[ $mode == client || $mode == server ]]; then command -v ss >/dev/null; fi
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
stage=$(mktemp -d /tmp/dtq-n0704-data.XXXXXXXX)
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
echo "===== N07.04.03 $mode ====="
if [[ $mode == local || $mode == collision ]]; then
    # N06.E creates/deletes its own temporary TAP; collision writes only new-netns sysctl.
    timeout --kill-after=5s 110s unshare --net -- \
        python3 -u "$ROOT/p07-n06-edge.py" "$stage/hy2-adapter" "$parent" "$mode" \
        --expected-sha256 "$expected" --user "$user" || rc=$?
else
    timeout --kill-after=5s 110s unshare --net -- \
        bash -s -- "$parent" "$ROOT/p07-n06-interface.py" "$stage/hy2-adapter" "$mode" "$expected" "$user" <<'EOF' || rc=$?
set -Eeuo pipefail
export LC_ALL=C
unset PYTHONOPTIMIZE
test "$(readlink /proc/self/ns/net)" != "$1"
ip -json link show | python3 -c 'import json,sys; assert [x["ifname"] for x in json.load(sys.stdin)] == ["lo"]'
echo "N07.04.03 isolated netns: $(readlink /proc/self/ns/net) parent: $1"
ip link set lo up
ip link add br-test type bridge stp_state 0
ip link set dev br-test mtu 1500 addrgenmode none
ip tuntap add dev tap0 mode tap user "$(id -u "$6")"
ip link set dev tap0 mtu 1500 addrgenmode none master br-test
ip link set dev br-test up
ip link set dev tap0 up
cleanup_topology() {
    local rc=$?
    trap - EXIT
    if ip link del dev tap0 && ip link del dev br-test &&
       ip -json link show | python3 -c 'import json,sys; assert [x["ifname"] for x in json.load(sys.stdin)] == ["lo"]'; then
        echo "PASS: N07.04.03 isolated TAP/Bridge cleanup"
    else
        echo "FAIL: N07.04.03 isolated TAP/Bridge cleanup" >&2
        rc=1
    fi
    exit "$rc"
}
trap cleanup_topology EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
ip -details -json link show dev tap0
ip -details -json link show dev br-test
python3 -u "$2" "$4" "$3" --expected-sha256 "$5" --user "$6"
EOF
fi
test "$(readlink /proc/self/ns/net)" = "$parent"
test "$(cat /proc/sys/net/ipv4/ip_local_port_range)" = "$before"
test "$(cat /proc/sys/net/ipv4/ip_local_reserved_ports)" = "$reserved"
echo 'PASS: parent namespace and port sysctls unchanged'
echo '===== After experiment ====='
grep -E '^(MemTotal|MemAvailable|SwapTotal|SwapFree):' /proc/meminfo
if (( rc )); then exit "$rc"; fi
echo "PASS: N07.04.03 ARMv5 $mode"
