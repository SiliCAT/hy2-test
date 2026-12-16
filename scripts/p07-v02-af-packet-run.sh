#!/bin/bash
# V02: only create links inside a fresh netns; check parent identity/config.
set -euo pipefail
cd "$(dirname -- "$0")/.."
test "$(id -u)" -eq 0
test "$#" -eq 1
bin=$(realpath "$1")
before_ns=$(readlink /proc/self/ns/net)
before_links=$(ip -j link show | python3 -c 'import json,sys; print(sorted((r["ifindex"],r["ifname"],r["mtu"]) for r in json.load(sys.stdin)))')
before_routes=$(ip -j route show table main)
before_ports=$(cat /proc/sys/net/ipv4/ip_local_port_range)
rc=0
timeout --kill-after=5s 120s unshare --net -- python3 -u scripts/p07-v02-af-packet.py "$bin" lab || rc=$?
test "$before_ns" = "$(readlink /proc/self/ns/net)"
test "$before_links" = "$(ip -j link show | python3 -c 'import json,sys; print(sorted((r["ifindex"],r["ifname"],r["mtu"]) for r in json.load(sys.stdin)))')"
test "$before_routes" = "$(ip -j route show table main)"
test "$before_ports" = "$(cat /proc/sys/net/ipv4/ip_local_port_range)"
echo "PARENT_NAMESPACE_UNCHANGED rc=$rc"
exit "$rc"
