#!/usr/bin/env python3
"""Linux amd64 experimental single-peer TAP <-> UDP adapter."""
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
    p.add_argument("--tap", default="tap0")
    p.add_argument("--activate-file", required=True,
                   help="local barrier created after both TAP links are configured")
    args = p.parse_args()
    name = args.tap.encode("ascii")
    if not 1 <= len(name) <= 15:
        p.error("invalid TAP name")
    client = args.role == "client"
    peer = ("127.0.0.1", 19002) if client else None
    counts = dict(tx_frames=0, rx_frames=0, tx_bytes=0, rx_bytes=0,
                  hello=0, ack=0, peer_changes=0, invalid=0, unready_drop=0)
    running = True
    established = False
    data_enabled = False
    if os.path.exists(args.activate_file):
        p.error("activation barrier must not exist at startup")
    last_control = time.monotonic()
    next_hello = last_control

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
    fd = os.open("/dev/net/tun", os.O_RDWR | os.O_CLOEXEC)
    try:
        # Linux amd64 ifreq layout, nonpersistent IFF_TAP | IFF_NO_PI.
        fcntl.ioctl(fd, 0x400454ca, struct.pack("16sH22x", name, 0x0002 | 0x1000))
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.bind(("127.0.0.1", 19001 if client else 19003))
            log("TAP_CREATED", tap=args.tap, bind=sock.getsockname())
            while running:
                now = time.monotonic()
                if now - last_control >= CONTROL_TIMEOUT:
                    raise RuntimeError("control timeout")
                if client and now >= next_hello:
                    send(sock, HELLO, peer)
                    counts["hello"] += 1
                    next_hello = now + HEARTBEAT
                # Control-plane readiness is not TAP/link readiness.
                # The test runner shares this local file across both netns.
                if established and not data_enabled and os.path.isfile(args.activate_file):
                    data_enabled = True
                    log("DATA_ENABLED")
                inputs = [sock, fd] if data_enabled else [sock]
                ready, _, _ = select.select(inputs, [], [], 0.25)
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
                        continue
                    if client and source == peer and data == ACK:
                        last_control = time.monotonic()
                        counts["ack"] += 1
                        if not established:
                            established = True
                            log("READY", peer=peer)
                        continue
                    if not established or source != peer or not MIN_FRAME <= len(data) <= MAX_FRAME:
                        counts["invalid"] += 1
                        continue
                    # The peer may observe the barrier before this select loop
                    # does; check it again at the actual receive boundary.
                    if not os.path.isfile(args.activate_file):
                        raise RuntimeError("data received before topology activation")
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
