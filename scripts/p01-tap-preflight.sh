#!/usr/bin/env bash
# Execute inside the E00 container as root. Never touches existing NICs.
set -Eeuo pipefail
export LC_ALL=C
test "$(id -u)" = 0
for cmd in ip nsenter python3 timeout mktemp; do command -v "$cmd" >/dev/null; done
echo "===== P01.01-A: TAP device ====="
uname -srmo
if [[ ! -c /dev/net/tun ]]; then
    echo "/dev/net/tun missing or not a character device" >&2
    exit 1
fi
ls -l /dev/net/tun
tmp=$(mktemp -d /tmp/dtq-tap.XXXXXXXX)
ns=dtq-tap-${tmp##*.}
created=0
cleanup() {
    rc=$?
    trap - EXIT
    if (( created )); then
        if ip netns del "$ns" && [[ ! -e "/run/netns/$ns" ]]; then
            echo "Namespace cleanup: PASS"
        else
            echo "Namespace cleanup: FAIL ($ns)" >&2
            rc=1
        fi
    fi
    rmdir -- "$tmp" || rc=1
    echo "P01.01 exit: $rc"
    exit "$rc"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
ip netns add "$ns"
created=1
echo "===== P01.01-B/C: isolated TAP + bridge + frame transfer ====="
# E00 established nsenter rather than ip netns exec (mount namespace issue).
timeout 20s nsenter --net="/run/netns/$ns" -- python3 - <<'PY'
import fcntl
import json
import os
import select
import socket
import struct
import subprocess
import time

def ip(*args):
    subprocess.run(["ip", *args], check=True)

# Linux native LP64 little-endian ifreq; N07.02 checks target UAPI separately.
import platform
import sys
assert platform.machine() in ("x86_64", "aarch64")
assert struct.calcsize("P") == 8 and sys.byteorder == "little"
# IFF_TAP | IFF_NO_PI, nonpersistent descriptor.
fd = os.open("/dev/net/tun", os.O_RDWR | os.O_CLOEXEC)
try:
    fcntl.ioctl(fd, 0x400454ca, struct.pack("16sH22x", b"tap0", 0x0002 | 0x1000))
    print("TUNSETIFF TAP/NO_PI: PASS", flush=True)
    ip("link","add","br0","type","bridge","stp_state","0")
    ip("link","add","brp","type","veth","peer","name","end0")
    for port in ("tap0","brp"):
        ip("link","set",port,"master","br0")
    for dev in ("lo","br0","tap0","brp","end0"):
        ip("link","set",dev,"up")
    print("Bridge attachment: PASS", flush=True)
    # Experimental EtherType, locally administered source MAC, broadcast dst.
    # No IP addresses or default route on this isolated topology.
    a = bytes.fromhex("ffffffffffff02000000000188b5") + bytes([0x5a])*1500
    b = bytes.fromhex("ffffffffffff02000000000288b5") + bytes([0xa5])*1500

    def expect(source, read, wanted):
        deadline = time.monotonic()+3
        while time.monotonic()<deadline:
            ready,_,_=select.select([source],[],[],max(0,deadline-time.monotonic()))
            if not ready:
                break
            data=read()
            if data==wanted:
                return
            # Other bridge traffic is not the expected frame.
            if len(data)>=14 and data[12:14]==wanted[12:14] and data[6:12]==wanted[6:12]:
                raise RuntimeError("matching test EtherType/source but changed bytes")
        raise RuntimeError("expected frame not received")

    with socket.socket(socket.AF_PACKET,socket.SOCK_RAW,socket.htons(0x88b5)) as sock:
        sock.bind(("end0",0x88b5))
        if sock.send(a)!=len(a):
            raise RuntimeError("short packet write")
        expect(fd,lambda:os.read(fd,65536),a)
        print("veth -> bridge -> TAP read: 1514 B exact PASS",flush=True)
        if os.write(fd,b)!=len(b):
            raise RuntimeError("short TAP write")
        expect(sock,lambda:sock.recv(65536),b)
        print("TAP write -> bridge -> veth: 1514 B exact PASS",flush=True)
finally:
    os.close(fd)
links=json.loads(subprocess.check_output(["ip","-j","link","show"]))
if any(x["ifname"]=="tap0" for x in links):
    raise RuntimeError("nonpersistent TAP remains after close")
print("TAP descriptor lifecycle: PASS",flush=True)
PY
echo "P01.01 functional checks: PASS"
