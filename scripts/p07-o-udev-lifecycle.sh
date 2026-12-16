#!/bin/bash
# O02 separately checks actual systemd-udevd add events on an entirely disconnected
# temporary pair in the disposable GitHub-hosted VM. Never run on a target host.
set -Eeuo pipefail
export LC_ALL=C
test "$(id -u)" = 0
test "${GITHUB_ACTIONS:-}" = true
host=p07offloadh
peer=p07offloadp
conf=/run/systemd/network/01-p07-offload-lab.link
test ! -e "$conf"
test ! -e "/sys/class/net/$host"
test ! -e "/sys/class/net/$peer"
systemctl is-active systemd-udevd.service
mkdir -p /run/systemd/network
cleanup() {
    local rc=$?
    trap - EXIT
    if ip link show "$host" >/dev/null 2>&1; then ip link del "$host" || rc=1; fi
    rm -f "$conf" || rc=1
    udevadm control --reload || rc=1
    exit "$rc"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
cat > "$conf" <<EOF
[Match]
OriginalName=$host

[Link]
TransmitChecksumOffload=no
TCPSegmentationOffload=no
TCP6SegmentationOffload=no
GenericSegmentationOffload=no
GenericReceiveOffload=no
LargeReceiveOffload=no
EOF
cat "$conf"
udevadm control --reload
previous=0
for cycle in 1 2; do
    # Pair has no bridge, IP or carrier traffic; no change to live runner NIC.
    ip link add "$host" type veth peer name "$peer"
    udevadm settle --timeout=15
    # Poll only observed values; never manually invoke ethtool -K in this test.
    for ((n=0; n<50; n++)); do
        f=$(ethtool -k "$host")
        if grep -q '^tx-checksumming: off' <<<"$f" &&
           grep -q '^\s*tx-tcp-segmentation: off' <<<"$f" &&
           grep -q '^\s*tx-tcp6-segmentation: off' <<<"$f" &&
           grep -q '^generic-segmentation-offload: off' <<<"$f" &&
           grep -q '^generic-receive-offload: off' <<<"$f"; then break; fi
        sleep .2
    done
    echo "$f"
    for key in tx-checksumming tx-tcp-segmentation tx-tcp6-segmentation generic-segmentation-offload generic-receive-offload; do
        grep -q "^[[:space:]]*${key}: off" <<<"$f"
    done
    if grep -q '^[[:space:]]*tx-udp-segmentation:' <<<"$f"; then
        grep -q '^[[:space:]]*tx-udp-segmentation: off' <<<"$f"
    fi
    if ! grep -q '^tcp-segmentation-offload: off' <<<"$f"; then
        echo "O02_FEATURE_GAP tcp-segmentation-offload aggregate still on"
        grep -E '^[[:space:]]*tx-tcp.*: on' <<<"$f"
    fi
    udevadm info --query=property --path="/sys/class/net/$host" | tee /dev/stderr | grep -F "ID_NET_LINK_FILE=$conf"
    idx=$(cat "/sys/class/net/$host/ifindex")
    test "$idx" != "$previous"
    previous=$idx
    echo "UDEV_AUTO_RECREATION_PASS cycle=$cycle ifindex=$idx"
    ip link del "$host"
    udevadm settle --timeout=15
done
