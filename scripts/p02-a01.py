#!/usr/bin/env python3
"""A01: original Hysteria UDP forwarding on an isolated E02 link."""
import hashlib
import json
import os
import pathlib
import secrets
import signal
import subprocess
import sys
import tempfile
import time
import uuid

if len(sys.argv) != 3 or os.geteuid() != 0:
    raise SystemExit("Usage (container root): p02-a01.py HYSTERIA DTQ")
hy, dtq = (pathlib.Path(x).resolve() for x in sys.argv[1:])
for path, expected in (
    (hy, "eb4d9a6a29a04a6c6324d7e557db37f8b59a1d634df8afedf7e2ce4e2d8e587c"),
    (dtq, "9e6a85234a02ae577c443f973234a6d9b35d8fc19263a14985bc16cb512d6160"),
):
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual != expected:
        raise SystemExit("Unexpected binary SHA256: " + str(path))
    print(path.name, "SHA256", actual, flush=True)

namespaces = []
children = []

def interrupted(signum, frame):
    raise SystemExit(128 + signum)

signal.signal(signal.SIGTERM, interrupted)
signal.signal(signal.SIGINT, interrupted)

def run(args, **kw):
    return subprocess.run(args, check=True, timeout=10, **kw)

def nsargs(ns, *args):
    return ["nsenter", "--net=/run/netns/" + ns, "--", *map(str, args)]

def nip(ns, *args):
    run(nsargs(ns, "ip", *args))

def new_ns():
    ns = "dtq-a01-" + uuid.uuid4().hex[:12]
    run(["ip", "netns", "add", ns])
    namespaces.append(ns)
    nip(ns, "link", "set", "lo", "up")
    return ns

def readlog(path, secret=""):
    text = path.read_text(errors="replace")
    return text.replace(secret, "[ephemeral auth redacted]") if secret else text

def start(ns, path, label, *args):
    o, e = path / (label + ".out"), path / (label + ".err")
    with o.open("w") as stdout, e.open("w") as stderr:
        p = subprocess.Popen(nsargs(ns, *args), stdout=stdout, stderr=stderr)
    item = (p, o, e)
    children.append(item)
    return item

def alive(item):
    return item[0].poll() is None

def ready(item, marker, seconds=5):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if not alive(item):
            break
        if marker in readlog(item[1]) + readlog(item[2]):
            return
        time.sleep(0.02)
    raise RuntimeError("process not ready: " + item[1].name + " / " + marker)

def stop(item):
    p = item[0]
    if p.poll() is None:
        p.terminate()
        try:
            p.wait(timeout=3)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()
    else:
        p.wait()

def dump(item, secret=""):
    p, o, e = item
    print("----", o.name, "exit", p.returncode, flush=True)
    print(readlog(o, secret), end="", flush=True)
    print(readlog(e, secret), end="", flush=True)

def finish(item, timeout):
    rc = item[0].wait(timeout=timeout)
    if rc != 0:
        raise RuntimeError("unexpected exit: " + item[1].name + " / " + str(rc))

def show(ns, dev):
    for args in (("-j", "link", "show"), ("-j", "addr", "show"),
                 ("-j", "route", "show"), ("-j", "-6", "route", "show")):
        raw = subprocess.check_output(nsargs(ns, "ip", *args), timeout=10)
        rows = json.loads(raw)
        print(ns, "ip", *args, raw.decode().strip(), flush=True)
        if "route" in args and any(r.get("dst") == "default" for r in rows):
            raise RuntimeError("unexpected default route")
        if "link" in args:
            link = next(x for x in rows if x["ifname"] == dev)
            if link["mtu"] != 1500 or "LOWER_UP" not in link["flags"] or link["qdisc"] != "noqueue":
                raise RuntimeError("unexpected veth state")

# One bootstrap datagram and one acknowledgement. No retry, no relay,
# no bootstrap bytes delivered to the subsequent dtq processes.
BOOT_B = """
import json,socket,sys
token=bytes.fromhex(sys.argv[1])
with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:
    s.bind(('127.0.0.1',19003))
    s.settimeout(5)
    print('BOOT READY',flush=True)
    data,peer=s.recvfrom(65535)
    if data!=token or peer[0]!='127.0.0.1' or peer[1]==0:
        raise RuntimeError('bootstrap payload/source mismatch')
    ack=b'ACK'+token
    if s.sendto(ack,peer)!=len(ack):
        raise RuntimeError('bootstrap ack short write')
    print(json.dumps({'peer_ip':peer[0],'peer_port':peer[1]}),flush=True)
"""
BOOT_A = """
import socket,sys
token=bytes.fromhex(sys.argv[1])
with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:
    s.bind(('127.0.0.1',19001))
    s.settimeout(5)
    if s.sendto(token,('127.0.0.1',19002))!=len(token):
        raise RuntimeError('bootstrap short write')
    data,peer=s.recvfrom(65535)
    if data!=b'ACK'+token or peer!=('127.0.0.1',19002):
        raise RuntimeError('bootstrap ack mismatch')
    print('BOOT ACK PASS',flush=True)
"""

def bootstrap(path, left, right, active):
    token = secrets.token_hex(24)
    b = start(right, path, "boot-b", sys.executable, "-c", BOOT_B, token)
    active.append(b)
    ready(b, "BOOT READY", 2)
    a = start(left, path, "boot-a", sys.executable, "-c", BOOT_A, token)
    active.append(a)
    finish(a, 7)
    finish(b, 7)
    if "BOOT ACK PASS" not in readlog(a[1]):
        raise RuntimeError("bootstrap ACK not verified")
    peer = json.loads(readlog(b[1]).splitlines()[-1])
    print("Bootstrap PASS; actual server outbound peer:", peer, flush=True)
    return f"{peer['peer_ip']}:{peer['peer_port']}"

def endpoint(ns, path, label, mode, bind, peer, tx, rx, case_id, pattern, size, delay):
    return start(ns, path, label, dtq, "-mode", mode, "-bind", bind, "-peer", peer,
                 "-tx-seed", tx, "-rx-seed", rx, "-pattern", pattern, "-size", size,
                 "-count", 1000, "-pps", 100, "-timeout", "25s",
                 "-start-delay", delay, "-env", "E02", "-run-id", case_id)

def check(item, mode, case_id, pattern, size, bind, peer, tx, rx):
    p, o, _ = item
    if p.returncode != 0:
        raise RuntimeError("dtq exit: " + o.name)
    r = json.loads(o.read_text())
    expected = {"schema_version":"dtq-a00-v1", "run_id":case_id, "environment_id":"E02",
                "group_id":"A00", "mode":mode, "pattern":pattern, "payload_bytes":size,
                "bind":bind, "peer":peer, "tx_seed":tx, "rx_seed":rx,
                "count_per_direction":1000, "rate_pps":100, "status":"PASS"}
    if any(r.get(k) != v for k,v in expected.items()):
        raise RuntimeError("dtq report identity/status mismatch")
    # Existing dtq labels its native socket backend A00; outer case ID
    # and orchestration evidence identify the end-to-end A01 path.
    if mode in ("send", "duplex"):
        s = r["send"]
        if (s["attempted"],s["api_ok"],s["api_error"]) != (1000,1000,0):
            raise RuntimeError("send count")
    elif r["send"] is not None:
        raise RuntimeError("unexpected sender")
    if mode in ("recv", "duplex"):
        c = r["recv"]
        if any(c[k] != 1000 for k in ("expected","raw_received","valid_received","unique_valid")):
            raise RuntimeError("receive count")
        if any(c[k] != 0 for k in ("duplicate","missing_unique","count_shortfall","excess_count",
                                   "wrong_length","content_mismatch_or_unknown","foreign_peer")):
            raise RuntimeError("receive error")
    elif r["recv"] is not None:
        raise RuntimeError("unexpected receiver")

def case(root, left, right, cert, key, name, pattern, size, repeat):
    case_id = f"A01-E02-{name}-{size}-{repeat}"
    path = root / case_id
    path.mkdir(mode=0o700)
    print("===== " + case_id + " =====", flush=True)
    auth = secrets.token_hex(24)
    active = []
    server, client = None, None
    success = False
    try:
        configs = {
            "server": {"listen":"10.200.0.2:19000",
                       "tls":{"cert":str(cert),"key":str(key)},
                       "auth":{"type":"password","password":auth},
                       "disableUDP":False,"udpIdleTimeout":"60s"},
            "client": {"server":"10.200.0.2:19000","auth":auth,
                       "tls":{"sni":"dtq.invalid","ca":str(cert),"insecure":False},
                       "lazy":False,
                       "udpForwarding":[{"listen":"127.0.0.1:19002",
                                         "remote":"127.0.0.1:19003","timeout":"60s"}]}
        }
        for role, cfg in configs.items():
            cfg_path = path / (role + ".yaml")
            cfg_path.write_text(json.dumps(cfg))
            cfg_path.chmod(0o600)
            # Only sanitized config is logged.
            print(role, json.dumps(cfg).replace(auth, "[ephemeral auth redacted]"), flush=True)
        server = start(right, path, "hy-server", hy, "server", "-c", path/"server.yaml",
                       "--disable-update-check", "--log-format", "json", "--log-level", "debug")
        active.append(server)
        ready(server, "server up and running")
        client = start(left, path, "hy-client", hy, "client", "-c", path/"client.yaml",
                       "--disable-update-check", "--log-format", "json", "--log-level", "debug")
        active.append(client)
        ready(client, "UDP forwarding listening")
        peer_b = bootstrap(path, left, right, active)
        if not alive(client) or not alive(server):
            raise RuntimeError("HY2 exited after bootstrap")
        aa, ap, ba = "127.0.0.1:19001", "127.0.0.1:19002", "127.0.0.1:19003"
        sa, sb = repeat * 2, repeat * 2 + 1
        ma, mb = {"forward":("send","recv"), "duplex":("duplex","duplex"),
                  "reverse":("recv","send")}[name]
        delay = "5s" if name == "reverse" else "3s"
        args_a = (left,path,"dtq-a",ma,aa,ap,sa,sb,case_id,pattern,size,delay)
        args_b = (right,path,"dtq-b",mb,ba,peer_b,sb,sa,case_id,pattern,size,delay)
        if name == "reverse":
            a = endpoint(*args_a); active.append(a); ready(a,"READY ",1)
            b = endpoint(*args_b); active.append(b); ready(b,"READY ",1)
        else:
            b = endpoint(*args_b); active.append(b); ready(b,"READY ",1)
            a = endpoint(*args_a); active.append(a); ready(a,"READY ",1)
        deadline = time.monotonic()+30
        for item in (a,b):
            item[0].wait(timeout=max(0.1,deadline-time.monotonic()))
        check(a,ma,case_id,pattern,size,aa,ap,sa,sb)
        check(b,mb,case_id,pattern,size,ba,peer_b,sb,sa)
        if not alive(server) or not alive(client):
            raise RuntimeError("HY2 exited during case")
        success = True
    finally:
        # Terminate only processes started by this case.
        for item in reversed(active):
            stop(item)
        for item in active:
            dump(item,auth)
    if success:
        print(case_id + ": PASS", flush=True)

rc=0
try:
    with tempfile.TemporaryDirectory(prefix="dtq-a01.",dir="/tmp") as tmp:
        root=pathlib.Path(tmp)
        cert,key=root/"cert.pem",root/"key.pem"
        run(["openssl","req","-x509","-newkey","rsa:2048","-nodes",
             "-keyout",str(key),"-out",str(cert),"-days","1","-subj","/CN=dtq.invalid",
             "-addext","subjectAltName=DNS:dtq.invalid",
             "-addext","basicConstraints=critical,CA:TRUE"],
            stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        key.chmod(0o600)
        left,right=new_ns(),new_ns()
        nip(left,"link","add","veth-a","type","veth","peer","name","veth-b")
        nip(left,"link","set","veth-b","netns",right)
        for ns,dev,addr in ((left,"veth-a","10.200.0.1/24"),(right,"veth-b","10.200.0.2/24")):
            nip(ns,"link","set",dev,"mtu","1500","up")
            nip(ns,"addr","add",addr,"dev",dev)
        # Snapshot only after both links are up.
        show(left,"veth-a")
        show(right,"veth-b")
        for repeat in range(1,4):
            case(root,left,right,cert,key,"forward","random",64,repeat)
            case(root,left,right,cert,key,"duplex","frame",1514,repeat)
            case(root,left,right,cert,key,"reverse","frame",1514,repeat)
        print("A01: 9/9 cases PASS",flush=True)
except BaseException as exc:
    rc=1
    print("A01 failure:",repr(exc),file=sys.stderr,flush=True)
finally:
    for item in reversed(children):
        stop(item)
    for ns in reversed(namespaces):
        try:
            pids=subprocess.check_output(["ip","netns","pids",ns],timeout=10).decode().strip()
            if pids:
                raise RuntimeError("unexpected remaining namespace processes: "+pids)
            run(["ip","netns","del",ns])
            if os.path.lexists("/run/netns/"+ns):
                raise RuntimeError("namespace path remains")
            print("Namespace cleanup:",ns,"PASS",flush=True)
        except Exception as exc:
            rc=1
            print("Namespace cleanup:",ns,"FAIL",repr(exc),file=sys.stderr,flush=True)
    print("A01 exit:",rc,flush=True)
sys.exit(rc)
