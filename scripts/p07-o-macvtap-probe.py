#!/usr/bin/env python3
"""O03 only: a deliberately small MACVTAP/UDP server fixture, not a product."""
import fcntl
import json
import os
import select
import signal
import socket
import struct
import sys

def emit(event, **fields):
    print(json.dumps(dict(event=event, **fields), sort_keys=True), flush=True)

def main():
    node, expected_name, host, port, allowed = sys.argv[1:]
    assert os.geteuid() != 0
    fd = os.open(node, os.O_RDWR | os.O_NONBLOCK | os.O_CLOEXEC)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        # MACVTAP is already attached to its netdev; ioctl selects the queue ABI.
        # No IFF_VNET_HDR; no checksum/segmentation offloads requested.
        fcntl.ioctl(fd, 0x400454ca, struct.pack("16sH22x", expected_name.encode(), 0x1002))
        fcntl.ioctl(fd, 0x400454d0, 0)
        info = fcntl.ioctl(fd, 0x800454d2, bytes(40))
        name, flags = struct.unpack_from("16sH", info)
        assert name.rstrip(b"\0").decode() == expected_name
        assert not flags & 0x4000, hex(flags)
        sock.bind((host, int(port)))
        status = dict(l.split(":",1) for l in open("/proc/self/status") if ":" in l)
        caps = {k:status[k].strip() for k in ("CapInh","CapPrm","CapEff","CapAmb","CapBnd","NoNewPrivs")}
        assert all(int(caps[k],16)==0 for k in caps if k.startswith("Cap"))
        assert caps["NoNewPrivs"]=="1"
        emit("MACVTAP_ATTACHED", bind=sock.getsockname(), flags=flags, name=expected_name,
             offload_request=0, caps=caps, device=os.fstat(fd).st_rdev)
        stop = False
        def stopped(*_):
            nonlocal stop
            stop = True
        signal.signal(signal.SIGTERM, stopped)
        signal.signal(signal.SIGINT, stopped)
        peer = None
        stats = dict(tx_frames=0,rx_frames=0,tx_bytes=0,rx_bytes=0,invalid=0,unready_drop=0)
        while not stop:
            readable,_,_ = select.select([fd,sock],[],[],.15)
            if sock in readable:
                b,addr = sock.recvfrom(65535)
                if addr[0]==allowed and b==b"DTQTAP01":
                    first = peer is None
                    peer = addr
                    sock.sendto(b"DTQACK01",peer)
                    if first:
                        emit("READY",peer=peer)
                        emit("DATA_ENABLED")
                elif addr!=peer or not 14<=len(b)<=1514 or b[12:14] in (b"\x81\x00",b"\x88\xa8"):
                    stats["invalid"]+=1
                else:
                    assert os.write(fd,b)==len(b)
                    stats["rx_frames"]+=1
                    stats["rx_bytes"]+=len(b)
            if fd in readable:
                try:
                    b=os.read(fd,65536)
                except BlockingIOError:
                    continue
                assert b, "MACVTAP queue closed"
                if not 14<=len(b)<=1514 or b[12:14] in (b"\x81\x00",b"\x88\xa8"):
                    stats["invalid"]+=1
                elif peer is None:
                    stats["unready_drop"]+=1
                else:
                    assert sock.sendto(b,peer)==len(b)
                    stats["tx_frames"]+=1
                    stats["tx_bytes"]+=len(b)
        emit("SUMMARY",**stats)
    finally:
        sock.close()
        os.close(fd)

if __name__=="__main__":
    main()
