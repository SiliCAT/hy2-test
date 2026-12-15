#!/usr/bin/env python3
"""R03.I: local UDP contract tests; run as root on dedicated L04 instance.
No HY2, no permanent services, no network configuration changes.
"""
import argparse
import hashlib
import json
import os
import pwd
import signal
import socket
import subprocess
import tempfile
import time

BIN = "/usr/local/libexec/hy2-dtq/adapter.py"
SHA = "3e39cb888249cb78ccdfc0ebd5e38c407339c1bc1b9ccc97ddfdb4e62a65bbe2"
HELLO, ACK = b"DTQTAP01", b"DTQACK01"

def cmd(*args):
    return subprocess.check_output(args, text=True).strip()

def link(name):
    return json.loads(cmd("ip", "-details", "-json", "link", "show", "dev", name))[0]

def identity():
    result = []
    for name in ("tap0", "br-test"):
        l = link(name)
        result.append((l["ifindex"], l["address"], l["mtu"], l.get("master"), l["linkinfo"]["info_data"]))
    # Bridge info_data contains dynamic timers, so retain only static identity.
    result[1] = result[1][:4]
    return result

def idle():
    end = time.monotonic() + 5
    while "LOWER_UP" in link("tap0")["flags"]:
        if time.monotonic() >= end:
            raise AssertionError("TAP still attached")
        time.sleep(.05)
    assert link("tap0")["linkinfo"]["info_data"]["persist"]
    assert link("tap0")["master"] == "br-test"
    assert link("tap0")["linkinfo"]["info_slave_data"]["state"] == "disabled"

def preflight():
    assert os.geteuid() == 0
    with open(BIN, "rb") as f:
        assert hashlib.sha256(f.read()).hexdigest() == SHA
    for port in (19000, 19001, 19002, 19003):
        assert not cmd("ss", "-H", "-uan", "sport", "=", ":" + str(port)), f"UDP conflict {port}"
    t = link("tap0")
    d = t["linkinfo"]["info_data"]
    assert t["mtu"] == link("br-test")["mtu"] == 1500
    assert t["master"] == "br-test" and d["persist"] and d["user"] == "hy2-tap"
    assert [x["ifname"] for x in json.loads(cmd("ip", "-json", "link", "show", "master", "br-test"))] == ["tap0"]
    idle()
    return identity()

def await_match(sock, predicate, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        sock.settimeout(max(.001, end - time.monotonic()))
        try:
            data, addr = sock.recvfrom(65535)
        except socket.timeout:
            break
        if predicate(data, addr):
            return data
    return None

def frame(n, token):
    # Unique test source MAC; destination broadcast, experimental EtherType.
    header = b"\xff"*6 + b"\x02\x44\x54\x51\x00" + bytes([token]) + b"\x88\xb5"
    return (header + hashlib.shake_256(bytes([token])).digest(max(0, n-14)))[:n]

def raw_match(raw, data, incoming=True, seconds=2):
    return await_match(raw, lambda b,a: (a[2] != socket.PACKET_OUTGOING) == incoming and b.startswith(data[:14]), seconds)

def send_local(tx, raw, data):
    assert tx.send(data) == len(data)
    observed = raw_match(raw, data, incoming=False)
    assert observed == data, ("local frame did not reach TAP egress", len(data), observed)
    print("TAP_EGRESS", len(data), hashlib.sha256(data).hexdigest(), flush=True)

class Adapter:
    def __init__(self, role):
        self.role = role
        self.log = tempfile.TemporaryFile()
        u = pwd.getpwnam("hy2-tap")
        try:
            self.proc = subprocess.Popen(
                ["/usr/bin/python3", "-u", BIN, role, "--tap", "tap0"],
                user=u.pw_uid, group=u.pw_gid, extra_groups=[],
                stdout=self.log, stderr=subprocess.STDOUT)
        except BaseException:
            self.log.close()
            raise
    def output(self):
        return os.pread(self.log.fileno(), os.fstat(self.log.fileno()).st_size, 0).decode(errors="replace")
    def events(self, event):
        return [j for line in self.output().splitlines() if line.startswith("{")
                for j in [json.loads(line)] if j.get("event") == event]
    def wait(self, event, seconds=4):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if self.events(event):
                return self.events(event)[-1]
            assert self.proc.poll() is None, self.output()
            time.sleep(.05)
        raise AssertionError(f"missing {event}: {self.output()}")
    def attached(self):
        self.wait("TAP_ATTACHED")
        u = pwd.getpwnam("hy2-tap")
        with open(f"/proc/{self.proc.pid}/status") as f:
            status = dict(line.split(":",1) for line in f if ":" in line)
        assert all(int(x) == u.pw_uid for x in status["Uid"].split())
        assert all(int(status[k].strip(),16) == 0 for k in ("CapPrm","CapEff","CapAmb"))
    def finish(self, sig=None, expected=0):
        if sig is not None:
            assert self.proc.poll() is None
            self.proc.send_signal(sig)
        assert self.proc.wait(timeout=6) == expected, self.output()
        summaries = self.events("SUMMARY")
        assert len(summaries) == 1, self.output()
        return summaries[0]
    def close(self):
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()
        print(self.output(), end="", flush=True)
        self.log.close()

def udp(port=0):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("127.0.0.1", port))
    return s

def run(role, timeout_test):
    addr = ("127.0.0.1", 19001 if role == "client" else 19003)
    with udp(19002 if role == "client" else 0) as peer, udp() as alt, \
         socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(3)) as raw, \
         socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(3)) as tx:
        raw.bind(("tap0", 0))
        tx.bind(("br-test", 0))
        a = Adapter(role)
        try:
            a.attached()
            if role == "client":
                assert await_match(peer, lambda b,x: b == HELLO and x == addr, 4) == HELLO
            invalid = 0
            received = 0
            received_bytes = 0
            def reject(s, data, observe=True):
                nonlocal invalid
                assert s.sendto(data, addr) == len(data)
                invalid += 1
                if observe:
                    assert raw_match(raw, data, seconds=.4) is None, "unexpected TAP ingress"
            def accept(s, data):
                nonlocal received, received_bytes
                assert s.sendto(data, addr) == len(data)
                observed = raw_match(raw, data)
                assert observed == data, ("TAP ingress mismatch", len(data), observed)
                received += 1
                received_bytes += len(data)
                print("UDP_TO_TAP_PASS", len(data), hashlib.sha256(data).hexdigest(), flush=True)
            def reply(s, data):
                assert await_match(s, lambda b,x: b == data and x == addr, 3) == data
            def establish(s):
                s.sendto(ACK if role == "client" else HELLO, addr)
                if role == "server":
                    reply(s, ACK)
                a.wait("DATA_ENABLED")
            if timeout_test:
                establish(peer)
                t = time.monotonic()
                # Valid data keeps flowing but does not refresh control liveness.
                token = 80
                while a.proc.poll() is None and time.monotonic() - t < 34:
                    if time.monotonic() - t < 27:
                        accept(peer, frame(64, token))
                        token += 1
                    time.sleep(3)
                elapsed = time.monotonic() - t
                summary = a.finish(expected=1)
                assert "RuntimeError: control timeout" in a.output()
                assert 27 <= elapsed <= 36, elapsed
                assert received >= 5 and summary["rx_frames"] == received and summary["rx_bytes"] == received_bytes
                print("PASS: data does not refresh control timeout", role, round(elapsed,2), "s", flush=True)
                return
            reject(peer, b"BADCTRL!", observe=False)
            reject(peer, frame(64, 1))
            if role == "client":
                reject(alt, ACK, observe=False)
            else:
                reject(peer, ACK, observe=False)
            early = frame(64, 2)
            send_local(tx, raw, early)
            assert await_match(peer, lambda b,x: b == early, .7) is None
            assert not a.events("READY")
            establish(peer)
            assert await_match(peer, lambda b,x: b == early, .4) is None, "early frame replayed"
            print("PASS: pre-ready input rejected; local frame not forwarded or replayed", flush=True)

            reject(peer, frame(13, 3))
            accept(peer, frame(14, 4))
            accept(peer, frame(64, 5))
            accept(peer, frame(1514, 6))
            reject(peer, frame(1515, 7))
            reject(alt, frame(64, 8))
            if role == "client":
                reject(alt, ACK, observe=False)
            else:
                reject(peer, ACK, observe=False)
            active = peer
            if role == "server":
                alt.sendto(HELLO, addr)
                reply(alt, ACK)
                ev = a.wait("PEER_CHANGED")
                assert ev["old"] == list(peer.getsockname()) and ev["new"] == list(alt.getsockname()), ev
                reject(peer, frame(64, 9))
                accept(alt, frame(64, 10))
                active = alt
                print("PASS: new peer selected, old peer rejected", flush=True)
            for token, n in ((11, 64), (12, 1514)):
                data = frame(n, token)
                send_local(tx, raw, data)
                reply(active, data)
                if active is alt:
                    assert await_match(peer, lambda b,x: b == data, .3) is None
                print("TAP_TO_UDP_PASS", n, hashlib.sha256(data).hexdigest(), flush=True)
            sig = signal.SIGTERM if role == "client" else signal.SIGINT
            summary = a.finish(sig)
            assert summary["rx_frames"] == received and summary["rx_bytes"] == received_bytes, summary
            assert summary["invalid"] >= invalid, (summary, invalid)
            assert summary["unready_drop"] >= 1
            assert summary["tx_frames"] >= 2 and summary["tx_bytes"] >= 1578
            assert summary["peer_changes"] == (1 if role == "server" else 0)
            print("PASS: boundaries, peer policy, counters, signal", role, sig.name, flush=True)
        finally:
            a.close()

def main():
    p = argparse.ArgumentParser()
    p.add_argument("role", choices=("client", "server"))
    args = p.parse_args()
    before = preflight()
    print("===== R03.I", args.role, "=====", flush=True)
    try:
        run(args.role, False)
        idle()
        assert identity() == before
        run(args.role, True)
    finally:
        idle()
        assert identity() == before
    print("PASS: R03.I", args.role, flush=True)

if __name__ == "__main__":
    main()
