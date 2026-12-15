#!/usr/bin/env python3
"""N07.04.04: native ARMv5 adapter resource observation, fixed modest workload.
Not a maximum-throughput benchmark. One Python observer and one Adapter.
"""
import hashlib
import json
import os
import pwd
import select
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import time

SHA = "677d6cb42006fc1fd5e70c6ca673fd31cc67897b17fbfaa7860492171200d7cc"
TAP = "n0704-res"
PORT = 19002
HELLO, ACK = b"DTQTAP01", b"DTQACK01"
HZ = os.sysconf("SC_CLK_TCK")
PAIR_COUNT = 1000
PAIR_INTERVAL = .02
FRAME_SIZE = 1514
OUT_MAC = b"\x02\x44\x54\x51\x04\x01"
IN_MAC = b"\x02\x44\x54\x51\x04\x02"

def cmd(*args):
    return subprocess.check_output(args, text=True).strip()

def link():
    return json.loads(cmd("ip", "-details", "-json", "link", "show", "dev", TAP))[0]

def identity(l):
    d = l["linkinfo"]["info_data"]
    return (l["ifindex"], l["address"], l["mtu"], d["persist"], d["user"])

def idle(before):
    end = time.monotonic() + 5
    while True:
        l = link()
        if "LOWER_UP" not in l["flags"]:
            break
        assert time.monotonic() < end, "TAP remains attached"
        time.sleep(.05)
    assert identity(l) == before and "UP" in l["flags"], l

def fields(path):
    with open(path) as f:
        return dict(line.split(":", 1) for line in f if ":" in line)

def ticks(pid):
    # stat comm may contain spaces or parentheses: start at final ')' then field 3.
    with open("/proc/%d/stat" % pid) as f:
        tail = f.read().rsplit(")", 1)[1].split()
    return (int(tail[11]), int(tail[12]))  # utime, stime

def memory(pid, phase):
    st = fields("/proc/%d/status" % pid)
    item = {k: st[k].strip() for k in ("VmSize", "VmRSS", "VmHWM", "RssAnon",
            "RssFile", "RssShmem", "VmSwap", "Threads") if k in st}
    try:
        sm = fields("/proc/%d/smaps_rollup" % pid)
        item["smaps_rollup"] = {k: sm[k].strip() for k in ("Rss", "Pss",
            "Pss_Anon", "Pss_File", "Pss_Shmem", "Private_Clean", "Private_Dirty",
            "Shared_Clean", "Shared_Dirty", "Anonymous", "Swap") if k in sm}
    except OSError as e:
        item["smaps_rollup_unavailable"] = str(e)
    print("MEMORY", phase, pid, json.dumps(item, sort_keys=True), flush=True)
    available = fields("/proc/meminfo").get("MemAvailable", "").strip()
    print("SYSTEM_MEMAVAILABLE", phase, available, flush=True)
    if available:
        assert int(available.split()[0]) >= 8192, "BLOCKED: MemAvailable below 8 MiB at sample"

def phase_start(p, phase):
    memory(p.pid, phase + ":start")
    return time.monotonic(), ticks(p.pid), ticks(os.getpid())

def phase_end(p, phase, begin, pairs=0):
    end = time.monotonic()
    a, h = ticks(p.pid), ticks(os.getpid())
    dt = end - begin[0]
    def delta(now, before):
        return [now[0]-before[0], now[1]-before[1]]
    at, ht = delta(a, begin[1]), delta(h, begin[2])
    print("PHASE", json.dumps(dict(phase=phase, seconds=round(dt, 4), clock_ticks_per_s=HZ,
        adapter_user_ticks=at[0], adapter_system_ticks=at[1],
        adapter_cpu_pct_one_core=round(sum(at)/HZ/dt*100, 3),
        harness_user_ticks=ht[0], harness_system_ticks=ht[1],
        harness_cpu_pct_one_core=round(sum(ht)/HZ/dt*100, 3),
        pairs=pairs, frames_each_direction=pairs,
        bytes_each_direction=pairs*FRAME_SIZE,
        measured_pairs_per_s=round(pairs/dt, 3)), sort_keys=True), flush=True)
    memory(p.pid, phase + ":end")

def frame(mac, seq):
    return b"\xff"*6 + mac + b"\x88\xb5" + struct.pack("!I", seq) + b"\x5a"*(FRAME_SIZE-18)

def run(binary, u, before, role):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as peer, \
         socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(3)) as raw, \
         socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(3)) as tx, \
         tempfile.TemporaryFile() as log:
        peer.bind(("127.0.0.1", PORT if role == "client" else 0))
        raw.bind((TAP, 0))
        tx.bind((TAP, 0))
        p = subprocess.Popen([binary, role, "--tap", TAP, "--port", str(PORT)],
            user=u.pw_uid, group=u.pw_gid, extra_groups=[], stdout=log, stderr=subprocess.STDOUT)
        def output():
            return os.pread(log.fileno(), os.fstat(log.fileno()).st_size, 0).decode(errors="replace")
        def events(name):
            return [e for l in output().splitlines() if l.startswith("{")
                    for e in [json.loads(l)] if e.get("event") == name]
        def wait(name, seconds=5):
            end = time.monotonic() + seconds
            while time.monotonic() < end:
                es = events(name)
                if es:
                    return es[-1]
                assert p.poll() is None, output()
                time.sleep(.05)
            raise AssertionError("missing " + name + ": " + output())
        try:
            e = wait("TAP_ATTACHED")
            addr = tuple(e["bind"])
            assert e["tap"] == TAP and e["ifindex"] == before[0]
            assert addr[0] == "127.0.0.1" and 1 <= addr[1] <= 65535
            assert (addr[1] != PORT if role == "client" else addr[1] == PORT)
            st = fields("/proc/%d/status" % p.pid)
            assert all(int(x) == u.pw_uid for x in st["Uid"].split())
            assert all(int(x) == u.pw_gid for x in st["Gid"].split())
            assert all(int(st[k].strip(), 16) == 0 for k in ("CapPrm", "CapEff", "CapAmb"))
            assert os.path.samefile("/proc/%d/exe" % p.pid, binary)
            assert identity(link()) == before and "LOWER_UP" in link()["flags"]
            print("PASS: exact native ELF, nonroot, zero caps", role, addr, flush=True)
            ready = False
            hello_seen = 0
            ack_seen = 0
            next_hello = float("inf")
            # One event loop: handle controls, accept exactly one tagged frame in
            # each direction per scheduled pair, ignore untagged background.
            def pump(deadline, want_out=None, want_in=None):
                nonlocal hello_seen, ack_seen, next_hello
                got_out = got_in = False
                while time.monotonic() < deadline:
                    assert p.poll() is None, output()
                    now = time.monotonic()
                    if ready and role == "server" and now >= next_hello:
                        assert peer.sendto(HELLO, addr) == len(HELLO)
                        next_hello = now + 8
                    wait_for = max(0, min(deadline, next_hello) - time.monotonic())
                    readable, _, _ = select.select([peer, raw], [], [], wait_for)
                    for sock in readable:
                        if sock is peer:
                            b, src = peer.recvfrom(65535)
                            if src != addr:
                                continue
                            if role == "client" and b == HELLO:
                                hello_seen += 1
                                if ready:
                                    assert peer.sendto(ACK, addr) == len(ACK)
                            elif role == "server" and b == ACK:
                                ack_seen += 1
                            elif b[6:12] == OUT_MAC:
                                assert want_out is not None and not got_out and b == want_out, "tagged UDP mismatch/duplicate"
                                got_out = True
                        else:
                            b, src = raw.recvfrom(65535)
                            if src[2] != socket.PACKET_OUTGOING and b[6:12] == IN_MAC:
                                assert want_in is not None and not got_in and b == want_in, "tagged TAP mismatch/duplicate"
                                got_in = True
                    if want_out is not None and got_out and got_in:
                        return
                assert want_out is None, "missing tagged frame"
            begin = phase_start(p, "unready_idle")
            pump(time.monotonic() + 5)
            assert not events("READY")
            phase_end(p, "unready_idle", begin)
            ready = True
            if role == "client":
                assert hello_seen >= 1, "initial HELLO missing"
                assert peer.sendto(ACK, addr) == len(ACK)
            else:
                assert peer.sendto(HELLO, addr) == len(HELLO)
                next_hello = time.monotonic() + 8
            wait("DATA_ENABLED")
            begin = phase_start(p, "ready_idle")
            pump(time.monotonic() + 5)
            memory(p.pid, "ready_idle:mid")
            pump(time.monotonic() + 5)
            phase_end(p, "ready_idle", begin)
            begin = phase_start(p, "forwarding")
            next_pair = time.monotonic()
            for i in range(PAIR_COUNT):
                pump(next_pair)
                outbound, inbound = frame(OUT_MAC, i), frame(IN_MAC, i)
                sent = time.monotonic()
                assert tx.send(outbound) == FRAME_SIZE
                assert peer.sendto(inbound, addr) == FRAME_SIZE
                pump(time.monotonic() + 1, outbound, inbound)
                if (i + 1) % 250 == 0 and i + 1 != PAIR_COUNT:
                    memory(p.pid, "forwarding:pair%d" % (i + 1))
                # Do not catch up with bursts after a slow pair or sample.
                next_pair = max(sent + PAIR_INTERVAL, time.monotonic())
            pump(next_pair)
            phase_end(p, "forwarding", begin, PAIR_COUNT)
            assert identity(link()) == before
            assert p.poll() is None
            p.send_signal(signal.SIGTERM if role == "client" else signal.SIGINT)
            assert p.wait(timeout=6) == 0, output()
            ss = events("SUMMARY")
            assert len(ss) == 1, output()
            s = ss[0]
            assert s["rx_frames"] == PAIR_COUNT and s["rx_bytes"] == PAIR_COUNT*FRAME_SIZE, s
            assert s["tx_frames"] >= PAIR_COUNT and s["tx_bytes"] >= PAIR_COUNT*FRAME_SIZE, s
            assert s["invalid"] == 0 and s["peer_changes"] == 0, s
            assert s["hello"] >= 2 and s["ack"] >= 2, s
            print("PASS: tagged pairs exact, summary closed for RX, TX includes possible background", role, flush=True)
            print("CONTROL_OBSERVED", role, "hello", hello_seen, "ack", ack_seen, flush=True)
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
    assert len(sys.argv) == 5 and os.geteuid() == 0
    binary, parent, user, role = sys.argv[1:]
    assert role in ("client", "server")
    u = pwd.getpwnam(user)
    assert u.pw_uid != 0 and u.pw_gid != 0
    current = os.readlink("/proc/self/ns/net")
    assert parent.startswith("net:[") and current != parent
    assert [l["ifname"] for l in json.loads(cmd("ip", "-json", "link", "show"))] == ["lo"]
    with open(binary, "rb") as f:
        data = f.read()
    assert len(data) == 37960 and hashlib.sha256(data).hexdigest() == SHA
    print("N07.04.04", role, "netns", current, "parent", parent, "HZ", HZ,
          "page_size", os.sysconf("SC_PAGE_SIZE"), "pairs", PAIR_COUNT,
          "frame_bytes", FRAME_SIZE, "nominal_pairs_s", 1/PAIR_INTERVAL, flush=True)
    cmd("ip", "link", "set", "lo", "up")
    cmd("ip", "tuntap", "add", "dev", TAP, "mode", "tap", "user", str(u.pw_uid))
    try:
        cmd("ip", "link", "set", "dev", TAP, "mtu", "1500", "addrgenmode", "none", "up")
        l = link()
        before = identity(l)
        assert before[2] == 1500 and before[3] and str(before[4]) in (user, str(u.pw_uid))
        idle(before)
        run(binary, u, before, role)
    finally:
        cmd("ip", "link", "delete", "dev", TAP)
        assert [l["ifname"] for l in json.loads(cmd("ip", "-json", "link", "show"))] == ["lo"]
        print("PASS: isolated TAP cleanup", flush=True)
    print("PASS: N07.04.04 ARMv5 resource observation", role, flush=True)

if __name__ == "__main__":
    main()
