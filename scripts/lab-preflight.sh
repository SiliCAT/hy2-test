#!/usr/bin/env bash
# W01 Linux network lab admission. Run as root; all network changes in fresh netns.
set -Eeuo pipefail
export LC_ALL=C
unset PYTHONOPTIMIZE
test "$(id -u)" = 0
ROOT=$(cd -- "$(dirname -- "$0")/.." && pwd)
mode=${1:?core or topology}
case "$mode" in core|topology) ;; *) exit 2;; esac
for cmd in ip tc nsenter unshare python3 timeout readlink stat; do
    command -v "$cmd" >/dev/null || { echo "FAIL: missing $cmd" >&2; exit 1; }
done
# Only native Linux LP64 little-endian architectures with matching UAPI.
case "$(uname -m)" in x86_64|aarch64) ;; *) echo "FAIL: unsupported W01 architecture" >&2; exit 1;; esac
python3 -c 'import struct,sys; assert struct.calcsize("P")==8 and sys.byteorder=="little"'
uname -a
cat /etc/os-release
ip -V
tc -V
python3 --version
id hy2-tap
test "$(id -u hy2-tap)" -ne 0
test -c /dev/net/tun
test "$(stat -c '%t:%T' /dev/net/tun)" = a:c8
ls -l /dev/net/tun
parent=$(readlink /proc/self/ns/net)
range_before=$(cat /proc/sys/net/ipv4/ip_local_port_range)
reserved_before=$(cat /proc/sys/net/ipv4/ip_local_reserved_ports)
rc=0
if [[ $mode == core ]]; then
    # Prove that the namespace is fresh before touching its sysctl or interfaces.
    timeout 30s unshare --net -- bash -s -- "$parent" <<'EOF' || rc=$?
set -Eeuo pipefail
export LC_ALL=C
test "$(readlink /proc/self/ns/net)" != "$1"
ip -json link show | python3 -c 'import json,sys; assert [x["ifname"] for x in json.load(sys.stdin)] == ["lo"]'
echo "W01 isolated netns: $(readlink /proc/self/ns/net)"
ip link set lo up
ip tuntap add dev lab-tap mode tap user hy2-tap
ip link set dev lab-tap mtu 4096 addrgenmode none up
# Verify actual non-root TUN attach and root AF_PACKET, not just node existence.
python3 - <<'PY'
import json, pwd, subprocess, socket
u = pwd.getpwnam("hy2-tap")
code = """import os,fcntl,struct
fd=os.open('/dev/net/tun',os.O_RDWR|os.O_CLOEXEC)
try:
    fcntl.ioctl(fd,0x400454ca,struct.pack('16sH22x',b'lab-tap',0x1002))
    with open('/proc/self/status') as f:
        s=dict(line.split(':',1) for line in f if ':' in line)
    assert os.getuid()!=0
    assert all(int(s[k].strip(),16)==0 for k in ('CapPrm','CapEff','CapAmb'))
    print('PASS: nonroot persistent TAP attachment, zero capabilities')
finally:
    os.close(fd)
"""
subprocess.run(["python3","-c",code],user=u.pw_uid,group=u.pw_gid,extra_groups=[],check=True)
l=json.loads(subprocess.check_output(["ip","-details","-json","link","show","dev","lab-tap"]))[0]
assert l["mtu"]==4096 and l["linkinfo"]["info_data"]["persist"]
with socket.socket(socket.AF_PACKET,socket.SOCK_RAW,socket.htons(3)) as s:
    s.bind(("lab-tap",0))
print("PASS: AF_PACKET and persistent MTU4096 TAP")
PY
ip link delete dev lab-tap
range=/proc/sys/net/ipv4/ip_local_port_range
original=$(cat "$range")
trap 'printf "%s\n" "$original" > "$range"' EXIT
test -z "$(cat /proc/sys/net/ipv4/ip_local_reserved_ports)"
printf '40000 40001\n' > "$range"
read -r lo hi < "$range"
test "$lo:$hi" = 40000:40001
python3 - <<'PY'
import socket
with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as held:
    held.bind(("127.0.0.1",40001))
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as probe:
        probe.bind(("127.0.0.1",0))
        assert probe.getsockname()[1]==40000
print("PASS: isolated sysctl write and forced ephemeral allocation")
PY
printf '%s\n' "$original" > "$range"
test "$(cat "$range")" = "$original"
trap - EXIT
EOF
else
    # Preserve E00/P01.01's proven ip netns add + nsenter execution.
    bash "$ROOT/scripts/p01-tap-preflight.sh" || rc=$?
    if (( rc == 0 )); then
        timeout 20s unshare --net -- bash -s -- "$parent" <<'EOF' || rc=$?
set -Eeuo pipefail
test "$(readlink /proc/self/ns/net)" != "$1"
ip -json link show | python3 -c 'import json,sys; assert [x["ifname"] for x in json.load(sys.stdin)] == ["lo"]'
ip link add lab-a type veth peer name lab-b
ip link set lab-a up
ip link set lab-b up
tc qdisc add dev lab-a root netem delay 10ms
tc qdisc add dev lab-b root tbf rate 10mbit burst 32kb latency 50ms
tc qdisc show dev lab-a | grep -F 'netem'
tc qdisc show dev lab-b | grep -F 'tbf'
tc qdisc del dev lab-a root
tc qdisc del dev lab-b root
ip link del lab-a
echo "PASS: isolated netem/TBF configuration and cleanup (not timing calibration)"
EOF
    fi
fi
# Verify that neither test changed the caller's sysctl values.
test "$(readlink /proc/self/ns/net)" = "$parent"
test "$(cat /proc/sys/net/ipv4/ip_local_port_range)" = "$range_before"
test "$(cat /proc/sys/net/ipv4/ip_local_reserved_ports)" = "$reserved_before"
echo "PASS: parent namespace sysctls unchanged"
test "$rc" = 0
echo "PASS: W01 $mode"
