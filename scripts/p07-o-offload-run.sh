#!/bin/bash
# Keep all bridges, IPs, private sysfs, device nodes and configuration in a disposable namespace.
set -Eeuo pipefail
export LC_ALL=C
unset PYTHONOPTIMIZE
cd "$(dirname -- "$0")/.."
test "$(id -u)" = 0
test "$#" = 3
bin=$(realpath "$1")
sha=$2
profile=$3
case "$profile" in default|host-tx|container-gro|host-tx-container-gro|both-all|declarative|macvtap) ;; *) exit 2;; esac
[[ $sha =~ ^[0-9a-f]{64}$ ]]
printf '%s  %s\n' "$sha" "$bin" | sha256sum -c -
stage=$(mktemp -d /tmp/p07-offload.XXXXXXXX)
cleanup() {
    local rc=$?
    trap - EXIT
    if rm -rf -- "$stage" && [[ ! -e "$stage" ]]; then
        echo STAGE_CLEANUP_PASS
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
install -o root -g root -m 0644 scripts/p07-o-macvtap-probe.py "$stage/macvtap-probe.py"
printf '%s  %s\n' "$sha" "$stage/hy2-adapter" | sha256sum -c -
parent=$(readlink /proc/self/ns/net)
links() { ip -j link show | python3 -c 'import json,sys; print(sorted((r["ifindex"],r["ifname"],r["mtu"]) for r in json.load(sys.stdin)))'; }
before_links=$(links)
before_routes=$(ip -j route show table main)
before_routes6=$(ip -j -6 route show table main)
rc=0
timeout --kill-after=8s 150s unshare --net --mount --propagation private -- bash -ceu '
    mount -t sysfs sysfs /sys
    exec python3 -u scripts/p07-o-offload.py "$@"
' lab "$stage/hy2-adapter" "$parent" "$sha" "$profile" "$stage" || rc=$?
test "$parent" = "$(readlink /proc/self/ns/net)"
test "$before_links" = "$(links)"
test "$before_routes" = "$(ip -j route show table main)"
test "$before_routes6" = "$(ip -j -6 route show table main)"
echo "PARENT_NAMESPACE_UNCHANGED rc=$rc"
exit "$rc"
