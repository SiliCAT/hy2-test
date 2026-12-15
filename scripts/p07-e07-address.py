#!/usr/bin/env python3
"""E07.D06: direct IPv4 Adapter contract, no HY2; isolated outer netns required."""
import contextlib
import hashlib
import json
import os
import pathlib
import pwd
import re
import signal
import socket
import subprocess
import sys
import tempfile
import time

C, S, BAD_C, BAD_S = "192.0.2.1", "192.0.2.2", "192.0.2.3", "192.0.2.4"
PORT = 19003
HELLO, ACK = b"DTQTAP01", b"DTQACK01"
ETH = 0x88b5
USER = pwd.getpwnam("hy2-tap")
BIN = None

def ip(*args):
    return subprocess.check_output(["ip", *args], text=True).strip()

def links():
    return json.loads(ip("-j", "link", "show"))

def link(name):
    return json.loads(ip("-d", "-j", "link", "show", "dev", name))[0]

def nsid():
    return os.readlink("/proc/self/ns/net")

@contextlib.contextmanager
def inside(pid):
    with open("/proc/self/ns/net", "rb") as orig, open(f"/proc/{pid}/ns/net", "rb") as dest:
        os.setns(dest.fileno(), 0)
        try:
            yield
        finally:
            os.setns(orig.fileno(), 0)

@contextlib.contextmanager
def keeper():
    p = subprocess.Popen(["unshare", "--net", "--", "sleep", "180"])
    try:
        outer = nsid()
        end = time.monotonic() + 5
        while time.monotonic() < end:
            assert p.poll() is None, "namespace keeper exited"
            if os.readlink(f"/proc/{p.pid}/ns/net") != outer:
                break
            time.sleep(.02)
        else:
            raise AssertionError("namespace did not start")
        with inside(p.pid):
            assert [x["ifname"] for x in links()] == ["lo"]
        yield p.pid
    finally:
        if p.poll() is None:
            p.terminate()
            try:
                p.wait(timeout=3)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
        print("namespace keeper reaped", p.pid, flush=True)

def setup(pid, dev, address, alternate):
    with inside(pid):
        ip("link", "set", "lo", "up")
        ip("link", "set", dev, "name", "udp0")
        ip("link", "set", "udp0", "mtu", "1600", "addrgenmode", "none", "up")
        for addr in (address, alternate):
            ip("addr", "add", addr + "/29", "dev", "udp0")
        ip("link", "add", "br-test", "type", "bridge", "stp_state", "0")
        ip("tuntap", "add", "dev", "tap0", "mode", "tap", "user", USER.pw_name)
        ip("link", "add", "brp", "type", "veth", "peer", "name", "end0")
        for dev in ("tap0", "brp"):
            ip("link", "set", dev, "master", "br-test")
        for dev in ("tap0", "brp", "end0", "br-test"):
            ip("link", "set", dev, "mtu", "1500", "addrgenmode", "none", "up")
        assert {x["ifname"] for x in json.loads(ip("-j", "link", "show", "master", "br-test"))} == {"tap0", "brp"}
        assert "master" not in link("udp0")
        assert not ip("-4", "route", "show", "default")
        assert link("tap0")["linkinfo"]["info_data"]["persist"]
        print("namespace", nsid(), "transport", address, "alternate", alternate, flush=True)
        print(ip("-d", "-j", "link", "show"), flush=True)
        return link("tap0")["ifindex"]

def idle(pid, index):
    with inside(pid):
        end = time.monotonic() + 3
        while "LOWER_UP" in link("tap0")["flags"]:
            assert time.monotonic() < end, "TAP FD still attached"
            time.sleep(.05)
        tap = link("tap0")
        assert tap["ifindex"] == index and tap["master"] == "br-test"
        assert tap["linkinfo"]["info_data"]["persist"]
        assert not ip("-4", "route", "show", "default")

def raw(pid):
    with inside(pid):
        s = socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(ETH))
        s.bind(("end0", ETH))
        return s

def udp(pid, host, port=0):
    with inside(pid):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.bind((host, port))
        return s

def receive(sock, predicate, seconds):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        sock.settimeout(max(.001, deadline-time.monotonic()))
        try:
            data, addr = sock.recvfrom(65535)
        except socket.timeout:
            break
        if predicate(data, addr):
            return data, addr
    return None

def frame(size, token):
    header = b"\xff"*6 + b"\x02\x44\x54\x51\x00" + bytes([token]) + ETH.to_bytes(2,"big")
    return header + hashlib.shake_256(bytes([token])).digest(size-14)

def ingress(sock, payload, expect=True):
    got = receive(sock, lambda data, addr: addr[2] != socket.PACKET_OUTGOING and data.startswith(payload[:14]), 3 if expect else .4)
    if expect:
        assert got is not None and got[0] == payload, ("frame missing or corrupt", len(payload), got)
        print("PASS exact ingress", len(payload), hashlib.sha256(payload).hexdigest(), flush=True)
    else:
        assert got is None, "rejected source delivered to TAP"

def exchange(tx, rx, size, token):
    payload = frame(size, token)
    assert tx.send(payload) == len(payload)
    ingress(rx, payload)

def control(sock, payload, target, reply=None):
    assert sock.sendto(payload, target) == len(payload)
    if reply is not None:
        got = receive(sock, lambda data, addr: data == reply and addr == target, 3)
        assert got is not None, "control response missing"

class Adapter:
    def __init__(self, pid, role, index, *args):
        self.role = role
        self.log = tempfile.TemporaryFile()
        try:
            with inside(pid):
                self.proc = subprocess.Popen([BIN, role, "--tap", "tap0", *args],
                    user=USER.pw_uid, group=USER.pw_gid, extra_groups=[],
                    stdout=self.log, stderr=subprocess.STDOUT)
            ev = self.wait("TAP_ATTACHED")
            assert ev["tap"] == "tap0" and ev["ifindex"] == index
            self.bind = tuple(ev["bind"])
            assert os.readlink(f"/proc/{self.proc.pid}/ns/net") == os.readlink(f"/proc/{pid}/ns/net")
            status = dict(x.split(":",1) for x in pathlib.Path(f"/proc/{self.proc.pid}/status").read_text().splitlines() if ":" in x)
            assert all(int(x) == USER.pw_uid for x in status["Uid"].split())
            assert all(int(x) == USER.pw_gid for x in status["Gid"].split())
            assert all(int(status[k],16)==0 for k in ("CapPrm","CapEff","CapAmb"))
            assert os.path.samefile(f"/proc/{self.proc.pid}/exe", BIN)
            print("PASS nonroot zero effective/permitted/ambient caps", role, self.bind, flush=True)
        except BaseException:
            self.close()
            raise

    def output(self):
        return os.pread(self.log.fileno(), os.fstat(self.log.fileno()).st_size, 0).decode(errors="replace")

    def events(self, name):
        return [j for line in self.output().splitlines() if line.startswith("{")
                for j in [json.loads(line)] if j["event"] == name]

    def wait(self, name, seconds=4):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            events = self.events(name)
            if events:
                return events[-1]
            assert self.proc.poll() is None, self.output()
            time.sleep(.05)
        raise AssertionError(f"missing {name}: {self.output()}")

    def ready(self, peer):
        assert self.wait("READY", 15)["peer"] == list(peer)
        self.wait("DATA_ENABLED")

    def stop(self):
        assert self.proc.poll() is None, self.output()
        self.proc.terminate()
        assert self.proc.wait(timeout=4) == 0, self.output()
        summaries = self.events("SUMMARY")
        assert len(summaries) == 1, self.output()
        return summaries[0]

    def close(self):
        if hasattr(self, "proc") and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()
        print(self.output(), end="", flush=True)
        self.log.close()

def run_fixed(cp, sp, ci, si):
    with contextlib.ExitStack() as stack:
        cr, sr = stack.enter_context(raw(cp)), stack.enter_context(raw(sp))
        server = Adapter(sp, "server", si, "--bind", f"{S}:{PORT}", "--allow-source", C)
        stack.callback(server.close)
        assert server.bind == (S, PORT)
        # Same port, different source IP: no valid HELLO or response.
        wrong_c = stack.enter_context(udp(cp, BAD_C, PORT))
        control(wrong_c, HELLO, server.bind)
        assert receive(wrong_c, lambda data, addr: True, .4) is None
        assert not server.events("READY")
        client = Adapter(cp, "client", ci, "--peer", f"{S}:{PORT}", "--bind", f"{C}:{PORT}")
        stack.callback(client.close)
        assert client.bind == (C, PORT)
        server.ready(client.bind)
        client.ready(server.bind)
        print("PASS same UDP port on different IPv4 endpoints", flush=True)
        exchange(cr, sr, 64, 1)
        exchange(cr, sr, 1514, 2)
        exchange(sr, cr, 64, 3)
        exchange(sr, cr, 1514, 4)

        wrong_s = stack.enter_context(udp(sp, BAD_S, PORT))
        other_c = stack.enter_context(udp(cp, C))
        other_s = stack.enter_context(udp(sp, S))
        for sock, target, sink, token in (
            (wrong_c, server.bind, sr, 5), (other_c, server.bind, sr, 6),
            (wrong_s, client.bind, cr, 7), (other_s, client.bind, cr, 8)):
            payload = frame(64, token)
            control(sock, payload, target)
            ingress(sink, payload, False)
        control(wrong_c, HELLO, server.bind)
        assert receive(wrong_c, lambda data, addr: True, .4) is None
        control(wrong_s, ACK, client.bind)
        control(other_s, ACK, client.bind)
        assert not server.events("PEER_CHANGED")
        assert len(client.events("READY")) == 1
        exchange(cr, sr, 1514, 9)
        exchange(sr, cr, 1514, 10)
        cs = client.stop()
        assert cs["invalid"] >= 4 and cs["peer_changes"] == 0
        assert cs["tx_frames"] >= 3 and cs["rx_frames"] >= 3
        idle(cp, ci)

        # Valid HELLO from same allowed IP, new source port, changes peer.
        old = stack.enter_context(udp(cp, C, PORT))
        control(other_c, HELLO, server.bind, ACK)
        ev = server.wait("PEER_CHANGED")
        assert ev["old"] == [C, PORT] and ev["new"] == list(other_c.getsockname())
        payload = frame(64, 11)
        control(old, payload, server.bind)
        ingress(sr, payload, False)
        payload = frame(1514, 12)
        control(other_c, payload, server.bind)
        ingress(sr, payload)
        payload = frame(1514, 13)
        assert sr.send(payload) == len(payload)
        got = receive(other_c, lambda data, addr: data.startswith(payload[:14]), 3)
        assert got == (payload, server.bind)
        assert receive(old, lambda data, addr: data.startswith(payload[:14]), .4) is None
        ss = server.stop()
        assert ss["peer_changes"] == 1 and ss["invalid"] >= 5
        assert ss["rx_frames"] >= 4 and ss["tx_frames"] >= 4
        idle(sp, si)
        print("PASS source IP/port rejection, dynamic peer, fixed bind, persistent TAP", flush=True)

def run_dynamic(cp, sp, ci, si):
    with contextlib.ExitStack() as stack:
        cr, sr = stack.enter_context(raw(cp)), stack.enter_context(raw(sp))
        server = Adapter(sp, "server", si, "--allow-source", C, "--bind", f"{S}:{PORT}")
        stack.callback(server.close)
        client = Adapter(cp, "client", ci, "--bind", f"{C}:0", "--peer", f"{S}:{PORT}")
        stack.callback(client.close)
        assert client.bind[0] == C and 1 <= client.bind[1] <= 65535
        assert server.bind == (S, PORT)
        client.ready(server.bind)
        server.ready(client.bind)
        exchange(cr, sr, 1514, 20)
        exchange(sr, cr, 1514, 21)
        for a in (client, server):
            summary = a.stop()
            assert summary["tx_frames"] >= 1 and summary["rx_frames"] >= 1
            assert summary["peer_changes"] == 0
        idle(cp, ci)
        idle(sp, si)
        print("PASS explicit dynamic bind and full frame in both directions", flush=True)

def interrupted(sig, _frame):
    raise SystemExit(128 + sig)

def main():
    global BIN
    assert os.geteuid() == 0 and USER.pw_uid != 0 and USER.pw_gid != 0
    BIN, parent, expected = sys.argv[1:]
    assert re.fullmatch("[0-9a-f]{64}", expected)
    assert hashlib.sha256(pathlib.Path(BIN).read_bytes()).hexdigest() == expected
    assert nsid() != parent and [x["ifname"] for x in links()] == ["lo"]
    outer = nsid()
    signal.signal(signal.SIGTERM, interrupted)
    signal.signal(signal.SIGINT, interrupted)
    with keeper() as cp, keeper() as sp:
        assert os.readlink(f"/proc/{cp}/ns/net") != os.readlink(f"/proc/{sp}/ns/net")
        ip("link", "add", "dtq-c", "type", "veth", "peer", "name", "dtq-s")
        ip("link", "set", "dtq-c", "netns", str(cp))
        ip("link", "set", "dtq-s", "netns", str(sp))
        ci = setup(cp, "dtq-c", C, BAD_C)
        si = setup(sp, "dtq-s", S, BAD_S)
        run_fixed(cp, sp, ci, si)
        run_dynamic(cp, sp, ci, si)
        for pid in (cp, sp):
            with inside(pid):
                ip("link", "del", "tap0")
                ip("link", "del", "brp")
                ip("link", "del", "br-test")
                assert {x["ifname"] for x in links()} <= {"lo", "udp0"}
    assert nsid() == outer and [x["ifname"] for x in links()] == ["lo"]
    print("PASS: E07.D06 cross-namespace Adapter IPv4 contract; topology cleanup", flush=True)

if __name__ == "__main__":
    main()
