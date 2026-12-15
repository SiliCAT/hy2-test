#!/usr/bin/env python3
"""N06.E: isolated native boundary tests. Must run in a NEW network namespace."""
import argparse
import hashlib
import json
import os
import pwd
import re
import signal
import socket
import subprocess
import tempfile
import time

SHA = "69c549119dd7ea9f4e9383ca05abae4e53ddabeff8566d33a8a10b7ba5c6a97f"
HELLO, ACK = b"DTQTAP01", b"DTQACK01"
TAP = "n06e-tap"
PORT = 19002
TEST_USER = "hy2-tap"
RANGE = "/proc/sys/net/ipv4/ip_local_port_range"
RESERVED = "/proc/sys/net/ipv4/ip_local_reserved_ports"

def cmd(*args):
    return subprocess.check_output(args, text=True).strip()

def link():
    return json.loads(cmd("ip", "-details", "-json", "link", "show", "dev", TAP))[0]

def idle(before):
    end = time.monotonic() + 5
    while "LOWER_UP" in link()["flags"]:
        assert time.monotonic() < end, "TAP still attached"
        time.sleep(.05)
    l = link()
    assert (l["ifindex"], l["address"], l["mtu"]) == before
    assert l["linkinfo"]["info_data"]["persist"]
    assert "UP" in l["flags"]

def udp(port=0):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.bind(("127.0.0.1", port))
        return s
    except BaseException:
        s.close()
        raise

def match(sock, predicate, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        sock.settimeout(max(.001, end-time.monotonic()))
        try:
            b, a = sock.recvfrom(65535)
        except socket.timeout:
            break
        if predicate(b, a):
            return b, a
    return None

class Adapter:
    def __init__(self, binary, role, port):
        self.bin = binary
        self.role = role
        self.port = port
        self.log = tempfile.TemporaryFile()
        u = pwd.getpwnam(TEST_USER)
        try:
            self.p = subprocess.Popen([binary, role, "--tap", TAP, "--port", str(port)],
                                      user=u.pw_uid, group=u.pw_gid, extra_groups=[],
                                      stdout=self.log, stderr=subprocess.STDOUT)
        except BaseException:
            self.log.close()
            raise
    def __enter__(self):
        return self
    def output(self):
        return os.pread(self.log.fileno(), os.fstat(self.log.fileno()).st_size, 0).decode(errors="replace")
    def events(self, name):
        return [e for line in self.output().splitlines() if line.startswith("{")
                for e in [json.loads(line)] if e.get("event") == name]
    def wait(self, name, seconds=4):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            e = self.events(name)
            if e: return e[-1]
            assert self.p.poll() is None, self.output()
            time.sleep(.05)
        raise AssertionError("missing " + name + ": " + self.output())
    def attached(self):
        e = self.wait("TAP_ATTACHED")
        addr = tuple(e["bind"])
        assert e["tap"] == TAP and e["ifindex"] == link()["ifindex"]
        assert addr[0] == "127.0.0.1" and 1 <= addr[1] <= 65535
        assert (addr[1] != self.port if self.role == "client" else addr[1] == self.port)
        u = pwd.getpwnam(TEST_USER)
        with open("/proc/%d/status" % self.p.pid) as f:
            status = dict(l.split(":", 1) for l in f if ":" in l)
        assert all(int(x) == u.pw_uid for x in status["Uid"].split())
        assert all(int(status[k].strip(), 16) == 0 for k in ("CapPrm", "CapEff", "CapAmb"))
        assert os.path.samefile("/proc/%d/exe" % self.p.pid, self.bin)
        print("PASS: native identity, nonroot, zero caps, bind", addr, flush=True)
        return addr
    def finish(self, rc, sig=None):
        if sig is not None:
            assert self.p.poll() is None, self.output()
            self.p.send_signal(sig)
        assert self.p.wait(timeout=6) == rc, self.output()
        es = self.events("SUMMARY")
        assert len(es) == 1, self.output()
        return es[0]
    def __exit__(self, *args):
        if self.p.poll() is None:
            self.p.terminate()
            try:
                self.p.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.p.kill()
                self.p.wait()
        print(self.output(), end="", flush=True)
        self.log.close()

def establish(a, peer, addr):
    if a.role == "client":
        assert match(peer, lambda b,x: b == HELLO and x == addr, 4)
        peer.sendto(ACK, addr)
    else:
        peer.sendto(HELLO, addr)
        assert match(peer, lambda b,x: b == ACK and x == addr, 4)
    a.wait("DATA_ENABLED")

def frame(n, token):
    return (b"\xff"*6 + b"\x02\x44\x54\x51\x01" + bytes([token]) + b"\x88\xb5"
            + hashlib.shake_256(bytes([token])).digest(n-14))

def jumbo(binary, role, before):
    with udp(PORT if role == "client" else 0) as peer, \
         socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(3)) as raw, \
         socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(3)) as tx, \
         Adapter(binary, role, PORT) as a:
        addr = a.attached()
        raw.bind((TAP, 0))
        tx.bind((TAP, 0))
        establish(a, peer, addr)
        # Direct TAP egress. Observe packet socket egress and application counters.
        for token, n in enumerate((1514, 1515, 2048, 4096, 1514), 1):
            data = frame(n, token)
            assert tx.send(data) == n
            observed = match(raw, lambda b,x: x[2] == socket.PACKET_OUTGOING and b.startswith(data[:14]), 2)
            assert observed and observed[0] == data, ("TAP egress", n)
            got = match(peer, lambda b,x: b.startswith(data[:14]), .5 if n > 1514 else 3)
            if n > 1514:
                assert got is None, ("oversized or truncated frame escaped", n, got)
                print("TAP_OVERSIZE_REJECT", role, n, hashlib.sha256(data).hexdigest(), flush=True)
            else:
                assert got == (data, addr), ("valid frame mismatch", n, got)
                print("TAP_VALID_PASS", role, n, hashlib.sha256(data).hexdigest(), flush=True)
        s = a.finish(0, signal.SIGTERM)
        assert s["invalid"] == 3 and s["tx_frames"] == 2 and s["tx_bytes"] == 3028, s
        assert s["rx_frames"] == 0 and s["peer_changes"] == 0, s
    idle(before)
    print("PASS: N06.E jumbo", role, flush=True)

def zero_summary(s):
    assert all(s[k] == 0 for k in ("tx_frames","rx_frames","tx_bytes","rx_bytes",
                                    "hello","ack","peer_changes","invalid","unready_drop")), s

def collision(binary, before):
    # Only in the verified fresh network namespace. Never change host sysctls.
    with open(RANGE) as f:
        original = f.read().strip()
    with open(RESERVED) as f:
        reserved = f.read().strip()
    assert not reserved, ("unexpected reserved ports in fresh namespace", reserved)
    target, alternate = 40000, 40001
    try:
        with open(RANGE, "w") as f:
            f.write("%d %d\n" % (target, alternate))
        assert cmd("cat", RANGE).split() == [str(target), str(alternate)]
        with udp(alternate):
            # Verify kernel allocation premise independently before invoking Adapter.
            with udp() as probe:
                assert probe.getsockname()[1] == target
            with Adapter(binary, "client", target) as a:
                s = a.finish(1)
                zero_summary(s)
                assert not a.events("TAP_ATTACHED") and not a.events("READY")
                assert "bind UDP:" in a.output(), a.output()
            idle(before)
            with udp(target):
                pass
        print("PASS: N06.E forced own-target collision fails safely", flush=True)
        # When target is occupied by the actual local peer, the alternative is available.
        with udp(target) as peer, Adapter(binary, "client", target) as a:
            addr = a.attached()
            assert addr[1] == alternate, addr
            establish(a, peer, addr)
            a.finish(0, signal.SIGINT)
        idle(before)
        print("PASS: N06.E alternate port usable", flush=True)
    finally:
        with open(RANGE, "w") as f:
            f.write(original + "\n")
        assert cmd("cat", RANGE).split() == original.split()

def delayed_peer(binary, before):
    # No listener at first; then bind and ACK a subsequent HELLO before timeout.
    with Adapter(binary, "client", PORT) as a:
        addr = a.attached()
        time.sleep(1)
        assert a.p.poll() is None and not a.events("READY"), a.output()
        with udp(PORT) as peer:
            assert match(peer, lambda b,x: b == HELLO and x == addr, 13)
            peer.sendto(ACK, addr)
            a.wait("DATA_ENABLED")
            s = a.finish(0, signal.SIGTERM)
            assert s["hello"] >= 2 and s["ack"] == 1, s
    idle(before)
    print("PASS: N06.E delayed local UDP listener", flush=True)

def busy_server(binary, before):
    with udp(PORT), Adapter(binary, "server", PORT) as a:
        s = a.finish(1)
        zero_summary(s)
        assert not a.events("TAP_ATTACHED") and not a.events("READY")
        assert "bind UDP:" in a.output()
    idle(before)
    print("PASS: N06.E occupied server port fails safely", flush=True)

def main():
    global TEST_USER
    p = argparse.ArgumentParser()
    p.add_argument("binary")
    p.add_argument("parent_netns", help="readlink /proc/self/ns/net before unshare")
    p.add_argument("mode", choices=("local", "collision", "all"))
    p.add_argument("--expected-sha256", default=SHA)
    p.add_argument("--user", default=TEST_USER, help="existing non-root TAP owner and process identity")
    args = p.parse_args()
    u = pwd.getpwnam(args.user)
    if u.pw_uid == 0 or u.pw_gid == 0:
        p.error("non-root UID and GID required")
    TEST_USER = u.pw_name
    if not re.fullmatch(r"[0-9a-f]{64}", args.expected_sha256):
        p.error("invalid expected SHA256")
    binary = os.path.abspath(args.binary)
    assert os.geteuid() == 0 and args.parent_netns.startswith("net:[")
    current = os.readlink("/proc/self/ns/net")
    assert current != args.parent_netns, "refuse to run in original network namespace"
    assert [l["ifname"] for l in json.loads(cmd("ip", "-json", "link", "show"))] == ["lo"], "not a fresh namespace"
    with open(binary, "rb") as f:
        assert hashlib.sha256(f.read()).hexdigest() == args.expected_sha256, "candidate SHA256 mismatch"
    print("N06.E isolated namespace", current, "parent", args.parent_netns, flush=True)
    cmd("ip", "link", "set", "lo", "up")
    cmd("ip", "tuntap", "add", "dev", TAP, "mode", "tap", "user", str(u.pw_uid))
    try:
        cmd("ip", "link", "set", "dev", TAP, "mtu", "4096", "addrgenmode", "none", "up")
        l = link()
        before = (l["ifindex"], l["address"], l["mtu"])
        assert before[2] == 4096 and str(l["linkinfo"]["info_data"]["user"]) in (u.pw_name, str(u.pw_uid))
        idle(before)
        if args.mode in ("local", "all"):
            for role in ("client", "server"):
                jumbo(binary, role, before)
            busy_server(binary, before)
            delayed_peer(binary, before)
        if args.mode in ("collision", "all"):
            collision(binary, before)
    finally:
        cmd("ip", "link", "delete", "dev", TAP)
    assert [l["ifname"] for l in json.loads(cmd("ip", "-json", "link", "show"))] == ["lo"]
    print("PASS: N06.E", args.mode, flush=True)

if __name__ == "__main__":
    main()
