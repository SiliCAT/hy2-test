#!/usr/bin/env python3
"""N02 candidate: three required configuration elements; Linux amd64 reference."""
import argparse
import fcntl
import json
import os
import select
import signal
import socket
import struct
import time

HELLO = b"DTQTAP01"
ACK = b"DTQACK01"
# Eight-byte control datagrams cannot be complete Ethernet frames.
MIN_FRAME, MAX_FRAME = 14, 1514
HEARTBEAT, CONTROL_TIMEOUT = 10.0, 30.0

def main():
    p = argparse.ArgumentParser()
    p.add_argument("role", choices=("client", "server"))
    p.add_argument("--tap", required=True)
    p.add_argument("--port", type=int, required=True)
    args = p.parse_args()
    if not 1 <= args.port <= 65535:
        p.error("port must be in 1..65535")
    name = args.tap.encode("ascii")
    if not 1 <= len(name) <= 15 or b"\x00" in name:
        p.error("invalid TAP name")
    client = args.role == "client"
    peer = ("127.0.0.1", args.port) if client else None
    counts = dict(tx_frames=0, rx_frames=0, tx_bytes=0, rx_bytes=0,
                  hello=0, ack=0, peer_changes=0, invalid=0, unready_drop=0)
    running = True
    established = False

    def stop(signum, frame):
        nonlocal running
        running = False

    def log(event, **kw):
        print(json.dumps(dict(event=event, role=args.role, **kw)), flush=True)

    def send(sock, data, addr):
        if sock.sendto(data, addr) != len(data):
            raise RuntimeError("short UDP write")

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    # Check before opening: the system, not the adapter, owns devices.
    # For a privileged caller this is not an atomic attach-only guarantee.
    try:
        ifindex = socket.if_nametoindex(args.tap)
    except OSError:
        p.error("system TAP does not exist: " + args.tap)
    ifr = struct.pack("16sH22x", name, 0)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as ctl:
        flags = struct.unpack_from("H", fcntl.ioctl(ctl, 0x8913, ifr), 16)[0]
        if not flags & 1:  # SIOCGIFFLAGS / IFF_UP
            p.error("system TAP is administratively down: " + args.tap)
    fd = os.open("/dev/net/tun", os.O_RDWR | os.O_CLOEXEC)
    try:
        # Linux amd64 ifreq layout, IFF_TAP | IFF_NO_PI.
        fcntl.ioctl(fd, 0x400454ca, struct.pack("16sH22x", name, 0x1002))
        actual_name, flags = struct.unpack_from("16sH", fcntl.ioctl(fd, 0x800454d2, bytes(40)))
        # TUNGETIFF: verify type, persistence and single queue / no vnet header.
        if (actual_name.rstrip(b"\x00") != name
                or socket.if_nametoindex(args.tap) != ifindex
                or flags & 0x000f != 0x0002 or not flags & 0x0800
                or flags & (0x0100 | 0x4000)):
            raise RuntimeError("attached TAP does not match system device")
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.bind(("127.0.0.1", 0 if client else args.port))
            log("TAP_ATTACHED", tap=args.tap, ifindex=ifindex, bind=sock.getsockname())
            last_control = time.monotonic()
            next_hello = last_control
            while running:
                now = time.monotonic()
                if now - last_control >= CONTROL_TIMEOUT:
                    raise RuntimeError("control timeout")
                if client and now >= next_hello:
                    send(sock, HELLO, peer)
                    counts["hello"] += 1
                    next_hello = now + HEARTBEAT
                # Local TAP is already attached; discard frames until control is established.
                ready, _, _ = select.select([sock, fd], [], [], 0.25)
                if not running:
                    break
                if sock in ready:
                    data, source = sock.recvfrom(65535)
                    if source[0] != "127.0.0.1":
                        counts["invalid"] += 1
                        continue
                    if not client and data == HELLO:
                        if peer is not None and source != peer:
                            counts["peer_changes"] += 1
                            log("PEER_CHANGED", old=peer, new=source)
                        peer = source
                        last_control = time.monotonic()
                        counts["hello"] += 1
                        send(sock, ACK, peer)
                        counts["ack"] += 1
                        if not established:
                            established = True
                            log("READY", peer=peer)
                            log("DATA_ENABLED")
                        continue
                    if client and source == peer and data == ACK:
                        last_control = time.monotonic()
                        counts["ack"] += 1
                        if not established:
                            established = True
                            log("READY", peer=peer)
                            log("DATA_ENABLED")
                        continue
                    if not established or source != peer or not MIN_FRAME <= len(data) <= MAX_FRAME:
                        counts["invalid"] += 1
                        continue
                    if os.write(fd, data) != len(data):
                        raise RuntimeError("short TAP write")
                    counts["rx_frames"] += 1
                    counts["rx_bytes"] += len(data)
                if fd in ready:
                    frame = os.read(fd, 65535)
                    if not MIN_FRAME <= len(frame) <= MAX_FRAME:
                        counts["invalid"] += 1
                        continue
                    if not established:
                        counts["unready_drop"] += 1
                        continue
                    send(sock, frame, peer)
                    counts["tx_frames"] += 1
                    counts["tx_bytes"] += len(frame)
    finally:
        os.close(fd)
        log("SUMMARY", **counts)

if __name__ == "__main__":
    main()
