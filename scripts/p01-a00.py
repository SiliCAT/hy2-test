#!/usr/bin/env python3
"""P01.06: finite A00 checks in isolated loopback and veth namespaces."""
import hashlib
import json
import os
import pathlib
import signal
import subprocess
import sys
import tempfile
import time
import uuid

if len(sys.argv) != 3:
    raise SystemExit("Usage: p01-a00.py BINARY EXPECTED_SHA256")
binary = pathlib.Path(sys.argv[1]).resolve()
if os.geteuid() != 0:
    raise SystemExit("Run inside the dedicated test container as root")
actual = hashlib.sha256(binary.read_bytes()).hexdigest()
if actual != sys.argv[2]:
    raise SystemExit("Binary SHA256 mismatch")
print("dtq SHA256:", actual, flush=True)

namespaces = []
children = []

def interrupted(signum, frame):
    raise SystemExit(128 + signum)

signal.signal(signal.SIGTERM, interrupted)
signal.signal(signal.SIGINT, interrupted)

def ip(*args):
    subprocess.run(["ip", *args], check=True, timeout=10)

def in_ns(ns, *args):
    return ["nsenter", "--net=/run/netns/" + ns, "--", *args]

def nip(ns, *args):
    subprocess.run(in_ns(ns, "ip", *args), check=True, timeout=10)

def new_ns():
    ns = "dtq-a00-" + uuid.uuid4().hex[:12]
    ip("netns", "add", ns)
    namespaces.append(ns)
    nip(ns, "link", "set", "lo", "up")
    return ns

def show(ns):
    for args in (("-j", "link", "show"), ("-j", "addr", "show"),
                 ("-j", "route", "show"), ("-j", "-6", "route", "show")):
        data = subprocess.check_output(in_ns(ns, "ip", *args), timeout=10)
        print(ns, "ip", *args, data.decode().strip(), flush=True)
        if "route" in args and any(r.get("dst") == "default" for r in json.loads(data)):
            raise RuntimeError("unexpected default route")

def start(path, label, ns, mode, bind, peer, tx, rx, env, run, pattern, size):
    o = path / (label + ".json")
    e = path / (label + ".stderr")
    args = [str(binary), "-mode", mode, "-bind", bind, "-peer", peer,
            "-tx-seed", str(tx), "-rx-seed", str(rx), "-pattern", pattern,
            "-size", str(size), "-count", "1000", "-pps", "100",
            "-timeout", "20s", "-start-delay", "3s", "-env", env,
            "-run-id", run]
    with o.open("w") as stdout, e.open("w") as stderr:
        p = subprocess.Popen(in_ns(ns, *args), stdout=stdout, stderr=stderr)
    children.append(p)
    return p, o, e

def ready(child):
    p, _, log = child
    return p.poll() is None and "READY " in log.read_text()

def wait_ready(*items):
    deadline = time.monotonic() + 1
    while time.monotonic() < deadline:
        if all(ready(c) for c in items):
            return
        if any(c[0].poll() is not None for c in items):
            break
        time.sleep(0.02)
    raise RuntimeError("endpoint not READY in time")

def stop(child):
    p, _, _ = child
    if p.poll() is None:
        p.kill()
    p.wait()

def report(child, mode):
    p, o, e = child
    raw = o.read_text()
    print(o.name, "exit", p.returncode, flush=True)
    print(e.read_text(), end="", flush=True)
    print(raw, end="", flush=True)
    if p.returncode != 0:
        raise RuntimeError("endpoint failure")
    r = json.loads(raw)
    if r["status"] != "PASS" or r["mode"] != mode:
        raise RuntimeError("unexpected result")
    if mode in ("send", "duplex"):
        s = r["send"]
        if s["attempted"] != 1000 or s["api_ok"] != 1000 or s["api_error"] != 0:
            raise RuntimeError("send mismatch")
    elif r["send"] is not None:
        raise RuntimeError("receive-only unexpectedly sent")
    if mode in ("recv", "duplex"):
        c = r["recv"]
        if not (c["expected"] == c["raw_received"] == c["valid_received"] ==
                c["unique_valid"] == 1000):
            raise RuntimeError("receive mismatch")
        if any(c[k] != 0 for k in ("duplicate", "missing_unique", "wrong_length",
                                    "content_mismatch_or_unknown", "foreign_peer")):
            raise RuntimeError("receive errors")
    elif r["recv"] is not None:
        raise RuntimeError("send-only unexpectedly received")
    return r

def case(path, env, ns_a, ns_b, addr_a, addr_b, mode, pattern, size, repeat):
    run = f"{env}-{mode}-{pattern}-{size}-{repeat}"
    print("===== " + run + " =====", flush=True)
    a = b = None
    try:
        # For one-way operation the receiver must exist before the sender.
        ma, mb = ("send", "recv") if mode == "oneway" else ("duplex", "duplex")
        seed_a, seed_b = repeat * 2, repeat * 2 + 1
        b = start(path, run + "-b", ns_b, mb, addr_b, addr_a, seed_b, seed_a, env, run, pattern, size)
        wait_ready(b)
        a = start(path, run + "-a", ns_a, ma, addr_a, addr_b, seed_a, seed_b, env, run, pattern, size)
        wait_ready(a, b)
        deadline = time.monotonic() + 25
        for child in (a, b):
            child[0].wait(timeout=max(0.01, deadline - time.monotonic()))
        # Print both outputs even when either fails.
        failures = []
        for child, expected in ((a, ma), (b, mb)):
            try:
                r = report(child, expected)
                if r["payload_bytes"] != size or r["pattern"] != pattern or r["run_id"] != run:
                    raise RuntimeError("report identity mismatch")
            except Exception as exc:
                failures.append(str(exc))
        if failures:
            raise RuntimeError("; ".join(failures))
        print(run + ": PASS", flush=True)
    except BaseException:
        for child in (a, b):
            if child is not None:
                stop(child)
                print(child[1].name, child[1].read_text(), child[2].read_text(), flush=True)
        raise
    finally:
        for child in (a, b):
            if child is not None:
                stop(child)

rc = 0
try:
    with tempfile.TemporaryDirectory(prefix="dtq-a00.", dir="/tmp") as tmp:
        path = pathlib.Path(tmp)
        loop = new_ns()
        show(loop)
        for repeat in range(1, 4):
            case(path, "E01", loop, loop, "127.0.0.1:19001", "127.0.0.1:19002",
                 "oneway", "random", 64, repeat)
            case(path, "E01", loop, loop, "127.0.0.1:19001", "127.0.0.1:19002",
                 "duplex", "frame", 1514, repeat)
        left, right = new_ns(), new_ns()
        nip(left, "link", "add", "veth-a", "type", "veth", "peer", "name", "veth-b")
        nip(left, "link", "set", "veth-b", "netns", right)
        for ns, dev, addr in ((left, "veth-a", "10.200.0.1/24"),
                              (right, "veth-b", "10.200.0.2/24")):
            nip(ns, "link", "set", dev, "mtu", "1500", "up")
            nip(ns, "addr", "add", addr, "dev", dev)
            show(ns)
        for repeat in range(1, 4):
            case(path, "E02", left, right, "10.200.0.1:19001", "10.200.0.2:19002",
                 "duplex", "frame", 1514, repeat)
        print("P01.06: 9/9 cases PASS", flush=True)
except BaseException as exc:
    rc = 1
    print("P01.06 failure:", repr(exc), file=sys.stderr, flush=True)
finally:
    for p in children:
        if p.poll() is None:
            p.kill()
        p.wait()
    for ns in reversed(namespaces):
        try:
            ip("netns", "del", ns)
            if os.path.lexists("/run/netns/" + ns):
                raise RuntimeError("namespace path remains")
            print("Namespace cleanup:", ns, "PASS", flush=True)
        except Exception as exc:
            print("Namespace cleanup:", ns, "FAIL", repr(exc), file=sys.stderr, flush=True)
            rc = 1
    print("P01.06 exit:", rc, flush=True)
sys.exit(rc)
