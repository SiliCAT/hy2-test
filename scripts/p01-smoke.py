#!/usr/bin/env python3
"""Bounded local functional CLI check, not a performance benchmark."""
import json
import pathlib
import subprocess
import sys
import time

binary = str(pathlib.Path(sys.argv[1]).resolve())
out = pathlib.Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
children = []

def start(name, *args):
    stdout = out / (name + ".json")
    stderr = out / (name + ".stderr")
    with stdout.open("w") as o, stderr.open("w") as e:
        p = subprocess.Popen([binary, *args], stdout=o, stderr=e)
    children.append(p)
    return p, stdout, stderr

def ready(child):
    p, _, log = child
    return p.poll() is None and "READY " in log.read_text()

def finish(child, expected):
    p, stdout, _ = child
    rc = p.wait(timeout=15)
    print(stdout.name, "exit", rc, flush=True)
    if rc != expected:
        raise RuntimeError(f"unexpected exit {rc}, expected {expected}")
    return json.loads(stdout.read_text())

def require(condition, message):
    if not condition:
        raise RuntimeError(message)

try:
    common = ("-mode", "duplex", "-pattern", "frame", "-size", "1514",
              "-count", "20", "-pps", "100", "-timeout", "8s",
              "-start-delay", "3s", "-env", "CI-loopback", "-run-id", "ci-duplex")
    a = start("duplex-a", *common, "-bind", "127.0.0.1:19001",
              "-peer", "127.0.0.1:19002", "-tx-seed", "1", "-rx-seed", "2")
    b = start("duplex-b", *common, "-bind", "127.0.0.1:19002",
              "-peer", "127.0.0.1:19001", "-tx-seed", "2", "-rx-seed", "1")
    deadline = time.monotonic() + 2
    while time.monotonic() < deadline and not (ready(a) and ready(b)):
        time.sleep(0.02)
    require(ready(a) and ready(b), "both endpoints not ready before send delay")
    for child in (a, b):
        r = finish(child, 0)
        require(r["status"] == "PASS" and r["payload_bytes"] == 1514, "duplex status/size")
        require(r["send"]["api_ok"] == 20 and r["send"]["api_error"] == 0, "send count")
        c = r["recv"]
        require(c["raw_received"] == c["valid_received"] == c["unique_valid"] == 20,
                "receive count")
        require(all(c[k] == 0 for k in ("duplicate", "missing_unique", "wrong_length",
                                       "content_mismatch_or_unknown", "foreign_peer")), "receive errors")
    print("CI duplex: 20/20 per direction, 1514 B PASS", flush=True)
    missing = start("missing", "-mode", "recv", "-bind", "127.0.0.1:19003",
                    "-peer", "127.0.0.1:19004", "-pattern", "frame", "-size", "1514",
                    "-count", "1", "-timeout", "1s", "-start-delay", "0s",
                    "-env", "CI-loopback", "-run-id", "ci-missing")
    r = finish(missing, 1)
    require(r["status"] == "FAIL" and r["recv"]["missing_unique"] == 1 and
            r["recv"]["raw_received"] == 0, "missing data must fail")
    print("CI negative: missing frame rejected PASS", flush=True)
finally:
    for p in children:
        if p.poll() is None:
            p.kill()
        p.wait()
