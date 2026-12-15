#!/usr/bin/env python3
"""N07.04.02: one native ARMv5 adapter at a time, isolated persistent TAP, control only."""
import hashlib
import json
import os
import pwd
import signal
import socket
import subprocess
import sys
import tempfile
import time

SHA = "677d6cb42006fc1fd5e70c6ca673fd31cc67897b17fbfaa7860492171200d7cc"
TAP = "n0704-tap"
PORT = 19002
HELLO, ACK = b"DTQTAP01", b"DTQACK01"

def cmd(*args):
    return subprocess.check_output(args, text=True).strip()

def link():
    return json.loads(cmd("ip", "-details", "-json", "link", "show", "dev", TAP))[0]

def identity(l):
    d = l["linkinfo"]["info_data"]
    return (l["ifindex"], l["address"], l["mtu"], d["persist"], d["user"])

def idle(before):
    deadline = time.monotonic() + 5
    while True:
        l = link()
        if "LOWER_UP" not in l["flags"]:
            break
        assert time.monotonic() < deadline, "TAP remains attached"
        time.sleep(.05)
    assert identity(l) == before and "UP" in l["flags"], l

def status(pid):
    with open("/proc/%d/status" % pid) as f:
        return dict(line.split(":", 1) for line in f if ":" in line)

def observe_memory(p):
    s = status(p.pid)
    print("ADAPTER_MEMORY", p.pid,
          {k: s[k].strip() for k in ("VmSize", "VmRSS", "RssAnon", "RssFile", "VmSwap", "Threads") if k in s},
          flush=True)
    # Diagnostic snapshot, not a resource acceptance threshold or benchmark.

def run(binary, u, before, role):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as peer, tempfile.TemporaryFile() as log:
        peer.bind(("127.0.0.1", PORT if role == "client" else 0))
        p = subprocess.Popen([binary, role, "--tap", TAP, "--port", str(PORT)],
                             user=u.pw_uid, group=u.pw_gid, extra_groups=[],
                             stdout=log, stderr=subprocess.STDOUT)
        def output():
            return os.pread(log.fileno(), os.fstat(log.fileno()).st_size, 0).decode(errors="replace")
        def events(name):
            return [e for l in output().splitlines() if l.startswith("{")
                    for e in [json.loads(l)] if e.get("event") == name]
        def wait(name, seconds=5):
            end = time.monotonic() + seconds
            while time.monotonic() < end:
                e = events(name)
                if e:
                    return e[-1]
                assert p.poll() is None, output()
                time.sleep(.05)
            raise AssertionError("missing " + name + ": " + output())
        def receive(wanted, addr, seconds):
            end = time.monotonic() + seconds
            while time.monotonic() < end:
                peer.settimeout(max(.001, end - time.monotonic()))
                try:
                    b, src = peer.recvfrom(65535)
                except socket.timeout:
                    break
                if b == wanted and src == addr:
                    return time.monotonic()
            raise AssertionError("missing control datagram: " + repr(wanted))
        try:
            e = wait("TAP_ATTACHED")
            addr = tuple(e["bind"])
            assert e["tap"] == TAP and e["ifindex"] == before[0]
            assert addr[0] == "127.0.0.1" and 1 <= addr[1] <= 65535
            assert (addr[1] != PORT if role == "client" else addr[1] == PORT)
            st = status(p.pid)
            assert all(int(x) == u.pw_uid for x in st["Uid"].split())
            assert all(int(x) == u.pw_gid for x in st["Gid"].split())
            assert all(int(st[k].strip(), 16) == 0 for k in ("CapPrm", "CapEff", "CapAmb"))
            assert os.path.samefile("/proc/%d/exe" % p.pid, binary)
            assert identity(link()) == before and "LOWER_UP" in link()["flags"]
            assert not events("READY")
            print("PASS: attached exact native ELF, nonroot, zero caps", role, addr, flush=True)
            if role == "client":
                first = receive(HELLO, addr, 5)
                assert peer.sendto(ACK, addr) == len(ACK)
                wait("DATA_ENABLED")
                second = receive(HELLO, addr, 13)
                assert peer.sendto(ACK, addr) == len(ACK)
                elapsed = second - first
                assert 8 <= elapsed <= 13, elapsed
            else:
                assert peer.sendto(HELLO, addr) == len(HELLO)
                first = receive(ACK, addr, 5)
                wait("DATA_ENABLED")
                time.sleep(10)
                assert peer.sendto(HELLO, addr) == len(HELLO)
                second = receive(ACK, addr, 5)
                elapsed = second - first
            # Allow the last control datagram to be consumed before SIGTERM/SIGINT.
            time.sleep(.5)
            observe_memory(p)
            assert p.poll() is None and identity(link()) == before
            sig = signal.SIGTERM if role == "client" else signal.SIGINT
            p.send_signal(sig)
            assert p.wait(timeout=6) == 0, output()
            ss = events("SUMMARY")
            assert len(ss) == 1, output()
            s = ss[0]
            assert s["hello"] == 2 and s["ack"] == 2, s
            assert s["invalid"] == 0 and s["peer_changes"] == 0, s
            assert s["rx_frames"] == 0 and s["rx_bytes"] == 0, s
            print("PASS: control liveness", role, "interval", round(elapsed, 3), "s", sig.name, flush=True)
        finally:
            if p.poll() is None:
                p.terminate()
                try:
                    p.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    p.kill()
                    p.wait()
            print(output(), end="", flush=True)
    idle(before)
    print("PASS: persistent TAP retained after detach", role, flush=True)

def main():
    assert len(sys.argv) == 4 and os.geteuid() == 0
    binary, parent, user = sys.argv[1:]
    u = pwd.getpwnam(user)
    assert u.pw_uid != 0 and u.pw_gid != 0
    current = os.readlink("/proc/self/ns/net")
    assert parent.startswith("net:[") and current != parent
    assert [l["ifname"] for l in json.loads(cmd("ip", "-json", "link", "show"))] == ["lo"]
    with open(binary, "rb") as f:
        data = f.read()
    assert len(data) == 37960 and hashlib.sha256(data).hexdigest() == SHA
    print("N07.04.02 namespace", current, "parent", parent, "user", user, u.pw_uid, u.pw_gid, flush=True)
    cmd("ip", "link", "set", "lo", "up")
    cmd("ip", "tuntap", "add", "dev", TAP, "mode", "tap", "user", str(u.pw_uid))
    try:
        cmd("ip", "link", "set", "dev", TAP, "mtu", "1500", "addrgenmode", "none", "up")
        l = link()
        print(json.dumps(l, sort_keys=True), flush=True)
        before = identity(l)
        assert before[2] == 1500 and before[3] and str(before[4]) in (user, str(u.pw_uid))
        idle(before)
        for role in ("client", "server"):
            run(binary, u, before, role)
    finally:
        cmd("ip", "link", "delete", "dev", TAP)
        assert [l["ifname"] for l in json.loads(cmd("ip", "-json", "link", "show"))] == ["lo"]
        print("PASS: isolated TAP cleanup", flush=True)
    print("PASS: N07.04.02 ARMv5 native TAP and control BOTH ROLES", flush=True)

if __name__ == "__main__":
    main()
