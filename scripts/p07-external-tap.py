#!/usr/bin/env python3
"""P07 prototype: real bridged TAP hosts over pinned original HY2."""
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

if len(sys.argv) != 4 or os.geteuid() != 0:
    raise SystemExit("Usage (container root): p07-external-tap.py HYSTERIA ADAPTER ADAPTER_SHA256")
hy, adapter = (pathlib.Path(x).resolve() for x in sys.argv[1:3])
for p, expected in ((hy, "eb4d9a6a29a04a6c6324d7e557db37f8b59a1d634df8afedf7e2ce4e2d8e587c"),
                    (adapter, sys.argv[3])):
    actual = hashlib.sha256(p.read_bytes()).hexdigest()
    if actual != expected:
        raise SystemExit("SHA256 mismatch: " + str(p))
    print(p.name, "SHA256", actual, flush=True)

namespaces, children = [], []
auth = secrets.token_hex(24)

def interrupt(signum, frame):
    raise SystemExit(128 + signum)

signal.signal(signal.SIGTERM, interrupt)
signal.signal(signal.SIGINT, interrupt)

def run(args, **kw):
    return subprocess.run(list(map(str,args)), check=True, timeout=15, **kw)

def nsargs(ns, *args):
    return ["nsenter", "--net=/run/netns/" + ns, "--", *map(str,args)]

def nip(ns,*args):
    run(nsargs(ns,"ip",*args))

def new_ns(role):
    ns = "dtq-tap-" + role + "-" + uuid.uuid4().hex[:10]
    run(["ip","netns","add",ns])
    namespaces.append(ns)
    nip(ns,"link","set","lo","up")
    return ns

def output(path):
    return path.read_text(errors="replace").replace(auth,"[ephemeral auth redacted]")

def start(ns,root,label,*args):
    out,err=root/(label+".out"),root/(label+".err")
    with out.open("w") as o,err.open("w") as e:
        p=subprocess.Popen(nsargs(ns,*args),stdout=o,stderr=e)
    item=(p,out,err)
    children.append(item)
    return item

def ready(item,marker,seconds=8):
    p,o,e=item
    deadline=time.monotonic()+seconds
    while time.monotonic()<deadline:
        if p.poll() is not None:
            break
        if marker in output(o)+output(e):
            return
        time.sleep(.02)
    raise RuntimeError("not ready: "+o.name+" / "+marker)

def finish(item):
    if item[0].wait(timeout=12)!=0:
        raise RuntimeError("test process failed: "+item[1].name)

def stop(item):
    p=item[0]
    if p.poll() is None:
        p.terminate()
        try:
            p.wait(timeout=4)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()
    else:
        p.wait()

def dump(item):
    p,o,e=item
    print("----",o.name,"exit",p.returncode,flush=True)
    print(output(o),end="",flush=True)
    print(output(e),end="",flush=True)

def query(ns,*args):
    return json.loads(subprocess.check_output(nsargs(ns,"ip","-j",*args),timeout=10))

def show(ns):
    for args in (("link","show"),("addr","show"),("route","show"),("-6","route","show")):
        rows=query(ns,*args)
        print(ns,*args,json.dumps(rows),flush=True)
        if "route" in args and any(r.get("dst")=="default" for r in rows):
            raise RuntimeError("unexpected default route")

def attach(edge,host,mac,addr):
    nip(edge,"link","add","br0","type","bridge","stp_state","0")
    nip(edge,"link","add","brp","type","veth","peer","name","hostp")
    nip(edge,"link","set","hostp","netns",host)
    nip(host,"link","set","hostp","name","eth0")
    nip(host,"link","set","eth0","address",mac)
    nip(host,"link","set","eth0","mtu","1500","up")
    nip(host,"addr","add",addr,"dev","eth0")
    for dev in ("brp","tap0"):
        nip(edge,"link","set",dev,"mtu","1500")
        nip(edge,"link","set",dev,"master","br0")
        nip(edge,"link","set",dev,"up")
    nip(edge,"link","set","br0","up")
    ports=query(edge,"link","show","master","br0")
    if {p["ifname"] for p in ports}!={"brp","tap0"}:
        raise RuntimeError("unexpected bridge ports")

RAW = """
import socket,sys,time
mode,mac,fill=sys.argv[1:]
frame=bytes.fromhex("ffffffffffff"+mac.replace(":","")+"88b5")+bytes([int(fill)])*1500
with socket.socket(socket.AF_PACKET,socket.SOCK_RAW,socket.htons(0x88b5)) as s:
    s.bind(("eth0",0x88b5))
    s.settimeout(5)
    if mode=="send":
        if s.send(frame)!=len(frame): raise RuntimeError("short raw send")
        print("RAW TX 1514",flush=True)
    else:
        print("RAW READY",flush=True)
        deadline=time.monotonic()+5
        while time.monotonic()<deadline:
            s.settimeout(max(.01,deadline-time.monotonic()))
            data=s.recv(65535)
            if data==frame:
                print("RAW RX 1514 exact PASS",flush=True)
                break
            if data[6:14]==frame[6:14]:
                raise RuntimeError("matching raw frame altered")
        else:
            raise RuntimeError("expected raw frame missing")
"""
APP = """
import socket,sys
mode,kind,addr=sys.argv[1:]
payload=bytes(range(256))*4
reply=b"ACK:"+payload
def exact(s,n):
    result=b""
    while len(result)<n:
        data=s.recv(n-len(result))
        if not data: raise RuntimeError("short TCP stream")
        result+=data
    return result
with socket.socket(socket.AF_INET,socket.SOCK_STREAM if kind=="tcp" else socket.SOCK_DGRAM) as s:
    s.settimeout(5)
    if mode=="recv":
        s.bind((addr,19100))
        if kind=="tcp": s.listen(1)
        print("APP READY",flush=True)
        if kind=="tcp":
            c,peer=s.accept()
            with c:
                c.settimeout(5)
                if exact(c,len(payload))!=payload: raise RuntimeError("TCP content")
                c.sendall(reply)
        else:
            data,peer=s.recvfrom(65535)
            if data!=payload: raise RuntimeError("UDP content")
            if s.sendto(reply,peer)!=len(reply): raise RuntimeError("short UDP reply")
    else:
        s.connect((addr,19100))
        if kind=="tcp":
            s.sendall(payload)
            data=exact(s,len(reply))
        else:
            if s.send(payload)!=len(payload): raise RuntimeError("short UDP send")
            data=s.recv(65535)
        if data!=reply: raise RuntimeError("reply content")
    print(kind.upper(),mode,"content PASS",flush=True)
"""

def raw_case(root,src,dst,mac,fill,label):
    r=start(dst,root,label+"-rx",sys.executable,"-c",RAW,"recv",mac,fill)
    ready(r,"RAW READY",2)
    s=start(src,root,label+"-tx",sys.executable,"-c",RAW,"send",mac,fill)
    finish(s)
    finish(r)
    if "RAW RX 1514 exact PASS" not in output(r[1]):
        raise RuntimeError("raw receipt not verified")
    print(label+": PASS",flush=True)

def app_case(root,src,dst,addr,kind):
    r=start(dst,root,kind+"-rx",sys.executable,"-c",APP,"recv",kind,addr)
    ready(r,"APP READY",2)
    s=start(src,root,kind+"-tx",sys.executable,"-c",APP,"send",kind,addr)
    finish(s)
    finish(r)
    print(kind.upper()+" end-to-end: PASS",flush=True)

def summary(item):
    rows=[json.loads(line) for line in output(item[1]).splitlines()]
    s=next(r for r in rows if r["event"]=="SUMMARY")
    if item[0].returncode!=0 or not s["tx_frames"] or not s["rx_frames"]:
        raise RuntimeError("adapter exit or missing frame activity")
    if s["invalid"] or s["unready_drop"] or s["peer_changes"] or not s["hello"] or not s["ack"]:
        raise RuntimeError("unexpected adapter counters")
    return s

rc=0
try:
    # Keep logs until all processes have stopped and been dumped.
    with tempfile.TemporaryDirectory(prefix="dtq-external.",dir="/tmp") as tmp:
        root=pathlib.Path(tmp)
        try:
            cert,key=root/"cert.pem",root/"key.pem"
            run(["openssl","req","-x509","-newkey","rsa:2048","-nodes",
                 "-keyout",key,"-out",cert,"-days","1","-subj","/CN=dtq.invalid",
                 "-addext","subjectAltName=DNS:dtq.invalid",
                 "-addext","basicConstraints=critical,CA:TRUE"],
                stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            key.chmod(0o600)
            left,right,host_a,host_b=(new_ns(x) for x in ("a","b","ha","hb"))
            nip(left,"link","add","veth-a","type","veth","peer","name","veth-b")
            nip(left,"link","set","veth-b","netns",right)
            for ns,dev,addr in ((left,"veth-a","10.200.0.1/24"),
                                (right,"veth-b","10.200.0.2/24")):
                nip(ns,"link","set",dev,"mtu","1500","up")
                nip(ns,"addr","add",addr,"dev",dev)
            for ns,dev in ((left,"veth-a"),(right,"veth-b")):
                link=query(ns,"link","show","dev",dev)[0]
                if "LOWER_UP" not in link["flags"] or link["mtu"]!=1500:
                    raise RuntimeError("underlay link not ready")
            cfg={
              "server":{"listen":"10.200.0.2:19000","tls":{"cert":str(cert),"key":str(key)},
                        "auth":{"type":"password","password":auth},"disableUDP":False,"udpIdleTimeout":"60s"},
              "client":{"server":"10.200.0.2:19000","auth":auth,
                        "tls":{"sni":"dtq.invalid","ca":str(cert),"insecure":False},"lazy":False,
                        "udpForwarding":[{"listen":"127.0.0.1:19002","remote":"127.0.0.1:19003","timeout":"60s"}]}
            }
            for role,c in cfg.items():
                p=root/(role+".yaml")
                p.write_text(json.dumps(c))
                p.chmod(0o600)
            server=start(right,root,"hy-server",hy,"server","-c",root/"server.yaml",
                         "--disable-update-check","--log-format","json","--log-level","debug")
            ready(server,"server up and running")
            client=start(left,root,"hy-client",hy,"client","-c",root/"client.yaml",
                         "--disable-update-check","--log-format","json","--log-level","debug")
            ready(client,"UDP forwarding listening")
            activation = root / "data.enabled"
            b=start(right,root,"adapter-b",sys.executable,adapter,"server",
                    "--activate-file",activation)
            ready(b,'"event": "TAP_CREATED"')
            a=start(left,root,"adapter-a",sys.executable,adapter,"client",
                    "--activate-file",activation)
            ready(a,'"event": "READY"')
            ready(b,'"event": "READY"')
            print("P07-X01 Session HELLO/ACK: PASS",flush=True)
            attach(left,host_a,"02:00:00:00:01:01","10.201.0.1/24")
            attach(right,host_b,"02:00:00:00:01:02","10.201.0.2/24")
            for ns in (left,right,host_a,host_b):
                show(ns)
            # Both adapters must still own their TAP descriptors. Check both
            # local links before allowing either side to read a queued frame.
            for ns,item in ((left,a),(right,b)):
                if item[0].poll() is not None:
                    raise RuntimeError("adapter exited before activation")
                tap=query(ns,"link","show","dev","tap0")[0]
                if tap["mtu"]!=1500 or not {"UP","LOWER_UP"}.issubset(tap["flags"]):
                    raise RuntimeError("TAP link not ready")
            activation.touch(exist_ok=False)
            ready(a,'"event": "DATA_ENABLED"')
            ready(b,'"event": "DATA_ENABLED"')
            print("Both TAP links UP; data plane activation: PASS",flush=True)
            print("P07-X02 TAP/bridge topology: PASS",flush=True)
            raw_case(root,host_b,host_a,"02:00:00:00:01:02",165,"P07-X03 raw B-to-A")
            raw_case(root,host_a,host_b,"02:00:00:00:01:01",90,"P07-X04 raw A-to-B")
            for ns,addr,mac in ((host_a,"10.201.0.2","02:00:00:00:01:02"),
                                (host_b,"10.201.0.1","02:00:00:00:01:01")):
                run(nsargs(ns,"ping","-I","eth0","-c","2","-W","2","-M","do","-s","1472",addr))
                neighbors=query(ns,"neigh","show","dev","eth0")
                print(ns,"neighbors",json.dumps(neighbors),flush=True)
                if not any(n.get("dst")==addr and n.get("lladdr")==mac and
                           not set(n.get("state",[]))&{"FAILED","INCOMPLETE"} for n in neighbors):
                    raise RuntimeError("ARP peer not verified")
            print("P07-X05 ARP + bidirectional IPv4 MTU1500 ping: PASS",flush=True)
            app_case(root,host_a,host_b,"10.201.0.2","tcp")
            print("P07-X06 TCP: PASS",flush=True)
            app_case(root,host_b,host_a,"10.201.0.1","udp")
            print("P07-X07 UDP: PASS",flush=True)
            if any(x[0].poll() is not None for x in (a,b,client,server)):
                raise RuntimeError("service exited during experiment")
            for x in (a,b):
                stop(x)
                summary(x)
            for ns in (left,right):
                if any(x["ifname"]=="tap0" for x in query(ns,"link","show")):
                    raise RuntimeError("TAP remains after adapter exit")
            for x in (client,server):
                stop(x)
                if x[0].returncode!=0:
                    raise RuntimeError("HY2 shutdown failed")
            print("P07-X08 descriptor/process lifecycle: PASS",flush=True)
            print("P07 external TAP prototype: 8/8 functional checks PASS",flush=True)
        finally:
            for item in reversed(children):
                stop(item)
            for item in children:
                dump(item)
except BaseException as exc:
    rc=1
    print("P07 failure:",repr(exc),file=sys.stderr,flush=True)
finally:
    for ns in reversed(namespaces):
        try:
            pids=subprocess.check_output(["ip","netns","pids",ns],timeout=10).decode().strip()
            if pids:
                raise RuntimeError("remaining processes: "+pids)
            run(["ip","netns","del",ns])
            if os.path.lexists("/run/netns/"+ns):
                raise RuntimeError("namespace mount remains")
            print("Namespace cleanup:",ns,"PASS",flush=True)
        except Exception as exc:
            rc=1
            print("Namespace cleanup:",ns,"FAIL",repr(exc),file=sys.stderr,flush=True)
    print("P07 prototype exit:",rc,flush=True)
sys.exit(rc)
