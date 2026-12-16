#!/bin/bash
# V03: exact candidate identity, fresh outer netns, two isolated child netns.
set -Eeuo pipefail
export LC_ALL=C
unset PYTHONOPTIMIZE
cd "$(dirname -- "$0")/.."
test "$(id -u)" = 0
test "$#" = 3
bin=$(realpath "$1")
sha=$2
case "$3" in V03.01|V03.02|V03.03|V03.04) ;; *) exit 2;; esac
[[ $sha =~ ^[0-9a-f]{64}$ ]]
printf '%s  %s\n' "$sha" "$bin" | sha256sum -c -
stage=$(mktemp -d /tmp/dtq-v03-bin.XXXXXXXX)
cleanup() {
    local rc=$?
    trap - EXIT
    if rm -rf -- "$stage" && [[ ! -e "$stage" ]]; then
        echo 'STAGED_EXECUTABLE_CLEANUP PASS'
    else
        rc=1
    fi
    exit "$rc"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
chmod 0755 "$stage"
install -o root -g root -m 0755 "$bin" "$stage/hy2-adapter"
printf '%s  %s\n' "$sha" "$stage/hy2-adapter" | sha256sum -c -
parent=$(readlink /proc/self/ns/net)
links() { ip -j link show | python3 -c 'import json,sys; print(sorted((r["ifindex"],r["ifname"],r["mtu"]) for r in json.load(sys.stdin)))'; }
before_links=$(links)
before_routes=$(ip -j route show table main)
before_ports=$(cat /proc/sys/net/ipv4/ip_local_port_range)
before_reserved=$(cat /proc/sys/net/ipv4/ip_local_reserved_ports)
rc=0
timeout --kill-after=5s 110s unshare --net -- python3 -u scripts/p07-v03-interop.py "$stage/hy2-adapter" "$parent" "$sha" "$3" || rc=$?
test "$parent" = "$(readlink /proc/self/ns/net)"
test "$before_links" = "$(links)"
test "$before_routes" = "$(ip -j route show table main)"
test "$before_ports" = "$(cat /proc/sys/net/ipv4/ip_local_port_range)"
test "$before_reserved" = "$(cat /proc/sys/net/ipv4/ip_local_reserved_ports)"
echo "PARENT_NAMESPACE_UNCHANGED rc=$rc"
exit "$rc"
