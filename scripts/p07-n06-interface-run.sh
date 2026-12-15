#!/usr/bin/env bash
# W03 portable N06.I driver: root caller, temporary bridge/TAP in fresh netns.
set -Eeuo pipefail
export LC_ALL=C
unset PYTHONOPTIMIZE
test "$(id -u)" = 0
ROOT=$(cd -- "$(dirname -- "$0")/.." && pwd)
BIN=$(realpath -- "${1:?path to native binary}")
role=${2:?client or server}
case "$role" in client|server) ;; *) exit 2;; esac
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
stage=$(mktemp -d /tmp/dtq-n06i-bin.XXXXXXXX)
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
    bash -s -- "$parent" "$ROOT/scripts/p07-n06-interface.py" "$BIN" "$role" "$expected" <<'EOF' || rc=$?
set -Eeuo pipefail
export LC_ALL=C
test "$(readlink /proc/self/ns/net)" != "$1"
ip -json link show | python3 -c 'import json,sys; assert [x["ifname"] for x in json.load(sys.stdin)] == ["lo"]'
echo "W03 isolated netns: $(readlink /proc/self/ns/net), parent: $1"
ip link set lo up
# This is deployment-layer setup, not part of the Adapter.
ip link add br-test type bridge stp_state 0
ip link set dev br-test mtu 1500 addrgenmode none
ip tuntap add dev tap0 mode tap user hy2-tap
ip link set dev tap0 mtu 1500 addrgenmode none master br-test
ip link set dev br-test up
ip link set dev tap0 up
cleanup_topology() {
    local rc=$?
    trap - EXIT
    if ip link del dev tap0 && ip link del dev br-test &&
       ip -json link show | python3 -c 'import json,sys; assert [x["ifname"] for x in json.load(sys.stdin)] == ["lo"]'; then
        echo "PASS: W03 isolated TAP/Bridge cleanup"
    else
        echo "FAIL: W03 isolated TAP/Bridge cleanup" >&2
        rc=1
    fi
    exit "$rc"
}
trap cleanup_topology EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
ip -details -json link show dev tap0
ip -details -json link show dev br-test
python3 -u "$2" "$4" "$3" --expected-sha256 "$5"
EOF
test "$(readlink /proc/self/ns/net)" = "$parent"
test "$(cat /proc/sys/net/ipv4/ip_local_port_range)" = "$before"
test "$(cat /proc/sys/net/ipv4/ip_local_reserved_ports)" = "$reserved"
echo "PASS: parent namespace sysctls unchanged"
if (( rc )); then exit "$rc"; fi
echo "PASS: W03 N06.I isolated runner $role"
