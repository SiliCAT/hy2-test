#!/usr/bin/env python3
"""P07-L: isolated lifecycle cases against the frozen external TAP adapter."""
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

if len(sys.argv) != 5 or os.geteuid() != 0 or sys.argv[4] not in ("L01", "L02.01", "L02.02", "L02.03", "L03.01.01", "L03.01.02", "L03.02", "L03.03", "L03.02.01", "L03.02.02", "L03.02.03", "L03.02.04"):
    raise SystemExit("Usage (container root): p07-external-tap-lifecycle.py HYSTERIA ADAPTER ADAPTER_SHA256 CASE")
case_id = sys.argv[4]
FROZEN_ADAPTER = "77f5edea27d39a9bcafc7117e91151ae87d165179600e82e9c4a081bdfcd440b"
if sys.argv[3] != FROZEN_ADAPTER:
    raise SystemExit("Adapter is not the P07-X accepted baseline")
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
    # Only within the newly created network namespace. Suppress IPv6 DAD/MLD
    # so an idle-window test cannot be maintained by background L2 traffic.
    run(nsargs(ns,"sysctl","-w","net.ipv6.conf.all.disable_ipv6=1",
               "net.ipv6.conf.default.disable_ipv6=1"))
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
def raw_case(root,src,dst,mac,fill,label):
    r=start(dst,root,label+"-rx",sys.executable,"-c",RAW,"recv",mac,fill)
    ready(r,"RAW READY",2)
    s=start(src,root,label+"-tx",sys.executable,"-c",RAW,"send",mac,fill)
    finish(s)
    finish(r)
    if "RAW RX 1514 exact PASS" not in output(r[1]):
        raise RuntimeError("raw receipt not verified")
    print(label+": PASS",flush=True)


# Read-only packet observation in Edge A: Linux AF_PACKET SOCK_DGRAM
# supplies the IPv4 header without the link header. Ignore outgoing copies
# of loopback packets and count only the local UDP forwarding socket pair.
MONITOR = """
import json,signal,socket,struct,time
running=True
def stop(*args):
    global running
    running=False
signal.signal(signal.SIGTERM,stop)
signal.signal(signal.SIGINT,stop)
with socket.socket(socket.AF_PACKET,socket.SOCK_DGRAM,socket.htons(0x0800)) as s:
    s.bind(("lo",0x0800))
    s.settimeout(.25)
    print(json.dumps({"event":"MONITOR_READY"}),flush=True)
    while running:
        try:
            data,addr=s.recvfrom(65535)
        except socket.timeout:
            continue
        if addr[2]==4 or len(data)<28 or data[0]>>4!=4 or data[9]!=17:
            continue
        ihl=(data[0]&15)*4
        if ihl<20 or len(data)<ihl+8:
            continue
        if data[12:16]!=socket.inet_aton("127.0.0.1") or data[16:20]!=socket.inet_aton("127.0.0.1"):
            continue
        sp,dp,length,_=struct.unpack_from("!HHHH",data,ihl)
        if (sp,dp) not in ((19001,19002),(19002,19001)):
            continue
        if length<8 or len(data)<ihl+length:
            raise RuntimeError("short observed UDP datagram")
        payload=data[ihl+8:ihl+length]
        event="HELLO" if (sp,dp)==(19001,19002) and payload==b"DTQTAP01" else (
            "ACK" if (sp,dp)==(19002,19001) and payload==b"DTQACK01" else "DATA")
        record={"event":event,"mono":time.monotonic(),"source":sp,
                "destination":dp,"bytes":len(payload)}
        if event=="DATA" and len(payload)>=14:
            etype=struct.unpack_from("!H",payload,12)[0]
            record["ethertype"]=f"0x{etype:04x}"
            if etype==0x0800 and len(payload)>=34 and payload[14]>>4==4:
                record["ipv4_protocol"]=payload[23]
        print(json.dumps(record),flush=True)
"""

def rows(item):
    # HY2 emits JSON logs on stderr; Adapter and monitor use stdout.
    # Preserve per-stream order; the assertions do not compare cross-stream order.
    result=[]
    for path in (item[1],item[2]):
        data=output(path)
        result.extend(json.loads(line) for line in data.splitlines(keepends=True)
                      if line.endswith("\n") and line.lstrip().startswith("{"))
    return result

def events(item,key,value):
    return [x for x in rows(item) if x.get(key)==value]

def observe(monitor,kind):
    return events(monitor,"event",kind)

def wait_for(predicate,seconds,label):
    deadline=time.monotonic()+seconds
    while time.monotonic()<deadline:
        if predicate():
            return
        time.sleep(.05)
    raise RuntimeError("condition not met: "+label)

def require_live(*items):
    if any(x[0].poll() is not None for x in items):
        raise RuntimeError("unexpected process exit")

def tap_ids(left,right):
    ids=[]
    for ns in (left,right):
        link=query(ns,"link","show","dev","tap0")[0]
        if link["mtu"]!=1500 or not {"UP","LOWER_UP"}.issubset(link["flags"]):
            raise RuntimeError("TAP not UP")
        ids.append(link["ifindex"])
    return ids

def no_taps(left,right):
    for ns in (left,right):
        if any(x["ifname"]=="tap0" for x in query(ns,"link","show")):
            raise RuntimeError("nonpersistent TAP remains")

def same_quic(server,client):
    nserver=len(events(server,"msg","client connected"))
    nclient=len(events(client,"msg","connected to server"))
    if nserver==0 or nclient==0:
        raise RuntimeError(f"QUIC observation incomplete: server connects={nserver}, client connects={nclient}")
    if nserver!=1 or nclient!=1:
        raise RuntimeError(f"QUIC extra connection events: server connects={nserver}, client connects={nclient}")
    if events(server,"msg","client disconnected"):
        raise RuntimeError("QUIC disconnected during case")

def requests(server):
    return events(server,"msg","UDP request")

def closed(server):
    return events(server,"msg","UDP closed")

def single_session(server,client):
    same_quic(server,client)
    if len(requests(server))!=1 or closed(server):
        raise RuntimeError("expected one open UDP session")
    if len(events(client,"msg","UDP forwarding connect"))!=1 or events(client,"msg","UDP forwarding closed"):
        raise RuntimeError("unexpected client session lifecycle")

def ping_both(host_a,host_b):
    for ns,addr in ((host_a,"10.201.0.2"),(host_b,"10.201.0.1")):
        run(nsargs(ns,"ping","-I","eth0","-c","2","-W","2","-M","do","-s","1472",addr))

def raw_pair(root,host_a,host_b,label):
    # B initiates the first post-idle/recovery application frame.
    raw_case(root,host_b,host_a,"02:00:00:00:01:02",165,label+"-B-to-A")
    raw_case(root,host_a,host_b,"02:00:00:00:01:01",90,label+"-A-to-B")

paused=[]
def resume(item):
    p=item[0]
    if p.poll() is None:
        p.send_signal(signal.SIGCONT)
    if item in paused:
        paused.remove(item)

def pause(item):
    p=item[0]
    require_live(item)
    # Register before sending SIGSTOP so failure cleanup can resume it.
    paused.append(item)
    p.send_signal(signal.SIGSTOP)
    def stopped():
        if p.poll() is not None:
            raise RuntimeError("process exited while being paused")
        line=next(x for x in pathlib.Path(f"/proc/{p.pid}/status").read_text().splitlines()
                  if x.startswith("State:"))
        return line.split()[1] in ("T","t")
    wait_for(stopped,2,"SIGSTOP process state")
    print("SIGSTOP confirmed",p.pid,flush=True)

def wait_data_quiet(monitor,seconds=3,limit=15):
    # Observe ordinary data, not HELLO/ACK. Bound the settling phase;
    # never retry or discard traffic within the formal idle window.
    entered=time.monotonic()
    deadline=entered+limit
    while True:
        require_live(monitor)
        now=time.monotonic()
        last=max([entered]+[x["mono"] for x in observe(monitor,"DATA")])
        if now>=deadline:
            raise RuntimeError("ordinary data did not settle before idle window")
        if now-last>=seconds:
            print("Data quiet confirmed",json.dumps({"elapsed":now-entered,
                  "quiet_seconds":now-last,"last_data_or_entry":last,
                  "mono":now}),flush=True)
            return
        time.sleep(.05)

def idle_window(monitor,seconds):
    start_at=time.monotonic()
    print("Idle observation begin",start_at,"seconds",seconds,flush=True)
    time.sleep(seconds)
    end_at=time.monotonic()
    require_live(monitor)
    selected=[x for x in rows(monitor) if start_at<=x.get("mono",-1)<=end_at]
    c={k:sum(x.get("event")==k for x in selected) for k in ("HELLO","ACK","DATA")}
    print("Idle observation",json.dumps({"elapsed":end_at-start_at,**c}),flush=True)
    if c["DATA"]:
        raise RuntimeError("idle window contains ordinary data; cannot isolate heartbeat")
    return c

def adapter_summary(item,expected_exit,require_timeout=False):
    p,o,e=item
    matches=events(item,"event","SUMMARY")
    if len(matches)!=1 or p.returncode!=expected_exit:
        raise RuntimeError("unexpected adapter exit/summary")
    s=matches[0]
    if s["invalid"] or s["unready_drop"] or not s["hello"] or not s["ack"]:
        raise RuntimeError("invalid or unready traffic")
    if require_timeout and "RuntimeError: control timeout" not in output(e):
        raise RuntimeError("missing expected control-timeout reason")
    print("Adapter assertion",json.dumps(s),flush=True)
    return s

def persistent_snapshot(left,right,label,expected=None,attached=False):
    # Netlink data describes the correct network namespace; do not use sysfs.
    result=[]
    for ns in (left,right):
        links=query(ns,"-details","link","show","dev","tap0")
        if len(links)!=1 or links[0].get("ifname")!="tap0":
            raise RuntimeError("Persistent TAP observation unavailable: "+repr(links))
        tap=links[0]
        br=query(ns,"link","show","dev","br0")[0]
        # ip tuntap show reads sysfs, which can describe a different netns
        # when nsenter switches only the network namespace.
        info=tap.get("linkinfo",{})
        tun=info.get("info_data",{})
        if "info_kind" not in info or "type" not in tun or type(tun.get("persist")) is not bool:
            raise RuntimeError("Persistent TAP observation unavailable: "+repr(info))
        if info["info_kind"]!="tun" or tun["type"]!="tap":
            raise RuntimeError("Unexpected TAP device type: "+repr(info))
        if tun["persist"] is not True:
            raise RuntimeError("TAP is not persistent: "+repr(info))
        if tap["mtu"]!=1500 or tap.get("master")!="br0" or "UP" not in tap["flags"]:
            raise RuntimeError("persistent TAP topology changed")
        if attached and "LOWER_UP" not in tap["flags"]:
            raise RuntimeError("attached persistent TAP has no carrier")
        ports=query(ns,"link","show","master","br0")
        if {port["ifname"] for port in ports}!={"tap0","brp"}:
            raise RuntimeError("persistent bridge membership changed")
        stable={k:tap[k] for k in ("ifindex","ifname","mtu","address","master")}
        stable["bridge_ifindex"]=br["ifindex"]
        stable["bridge_address"]=br["address"]
        stable["ports"]={port["ifname"]:port["ifindex"] for port in ports}
        result.append(stable)
        print("Persistent TAP observation",json.dumps({"stage":label,"ns":ns,
              **stable,"flags":tap["flags"],"operstate":tap["operstate"],
              "linkinfo":info}),flush=True)
    if expected is not None and result!=expected:
        raise RuntimeError("persistent TAP identity or topology changed: "+label)
    return result

def restart_persistent_pair(root,left,right,generation,expected,server,client,monitor,peer):
    # Each pair needs a new absent activation file. Never reuse the old barrier
    # or open a second TAP queue while the prior pair is still alive.
    activation=root/("data.g"+str(generation)+".enabled")
    single_session(server,client)
    require_live(server,client,monitor)
    ack_before=len(observe(monitor,"ACK"))
    b=start(right,root,"adapter-b-g"+str(generation),sys.executable,adapter,"server",
            "--activate-file",activation)
    ready(b,'"event": "TAP_CREATED"')
    a=start(left,root,"adapter-a-g"+str(generation),sys.executable,adapter,"client",
            "--activate-file",activation)
    ready(a,'"event": "READY"')
    ready(b,'"event": "READY"')
    wait_for(lambda: len(observe(monitor,"ACK"))>ack_before,3,"fresh HELLO/ACK")
    require_live(a,b,server,client,monitor)
    persistent_snapshot(left,right,"g"+str(generation)+"-attached",expected,attached=True)
    if events(b,"event","READY")[0]["peer"]!=peer:
        raise RuntimeError("HY2 outbound peer changed despite retained session")
    single_session(server,client)
    activation.touch(exist_ok=False)
    ready(a,'"event": "DATA_ENABLED"')
    ready(b,'"event": "DATA_ENABLED"')
    require_live(a,b,server,client,monitor)
    print("Persistent Adapter pair activated",generation,
          "PIDs",a[0].pid,b[0].pid,flush=True)
    return a,b

def persistent_raw(root,host_a,host_b,label,fill_b,fill_a):
    # Distinct payloads for each generation prevent old queued RAW frames
    # from satisfying the fresh receive assertion.
    raw_case(root,host_b,host_a,"02:00:00:00:01:02",fill_b,label+"-B-to-A")
    raw_case(root,host_a,host_b,"02:00:00:00:01:01",fill_a,label+"-A-to-B")

def fresh_control(monitor,*items):
    # Align injection just after a freshly observed periodic ACK, rather than
    # consuming an unknown part of the 30s control timeout budget.
    ack_before=len(observe(monitor,"ACK"))
    wait_for(lambda: len(observe(monitor,"ACK"))>ack_before,12,"fresh periodic ACK")
    require_live(monitor,*items)
    print("Fault baseline ACK",json.dumps(observe(monitor,"ACK")[-1]),flush=True)
    return len(observe(monitor,"ACK"))

def underlay_loss(left,right,enable):
    # Only the two private underlay veths; overlay and loopback stay unchanged.
    for ns,dev in ((left,"veth-a"),(right,"veth-b")):
        if enable:
            run(nsargs(ns,"tc","qdisc","add","dev",dev,"root","netem","loss","100%"))
        else:
            run(nsargs(ns,"tc","qdisc","del","dev",dev,"root"))
        report=json.loads(subprocess.check_output(
            nsargs(ns,"tc","-j","-s","qdisc","show","dev",dev),timeout=10))
        print("Underlay qdisc",ns,dev,json.dumps(report),flush=True)
        if any(x.get("kind")=="netem" for x in report)!=enable:
            raise RuntimeError("underlay qdisc state not verified")

def quic_generation(server,client,server_count,client_count):
    s=events(server,"msg","client connected")
    c=events(client,"msg","connected to server")
    if len(s)!=server_count or len(c)!=client_count:
        raise RuntimeError(f"QUIC generation mismatch: server={len(s)} client={len(c)}")
    req=requests(server)
    if not req or req[-1].get("time",0)<s[-1].get("time",0):
        raise RuntimeError("missing UDP request in new QUIC generation")
    if req[-1].get("addr")!=s[-1].get("addr"):
        raise RuntimeError("UDP request belongs to another connection")
    # SessionID can legitimately be reused on a different QUIC connection.
    print("QUIC generation",json.dumps({"server_connects":len(s),
          "client_connects":len(c),"server_peer":s[-1].get("addr"),
          "client_count":c[-1].get("count"),"sessionID":req[-1].get("sessionID")}),flush=True)

def l03_start_pair(root,left,right,expected,monitor):
    activation=root/"data.l03-restart.enabled"
    before=len(observe(monitor,"ACK"))
    b=start(right,root,"adapter-b-l03-restart",sys.executable,adapter,"server",
            "--activate-file",activation)
    ready(b,'"event": "TAP_CREATED"')
    a=start(left,root,"adapter-a-l03-restart",sys.executable,adapter,"client",
            "--activate-file",activation)
    # First HELLO can encounter a closed reconnectable client; the next
    # request may trigger a new connection. Allow the frozen heartbeat budget.
    ready(a,'"event": "READY"',seconds=25)
    ready(b,'"event": "READY"')
    wait_for(lambda: len(observe(monitor,"ACK"))>before,3,"restart ACK")
    persistent_snapshot(left,right,"l03-new-adapters",expected,attached=True)
    activation.touch(exist_ok=False)
    ready(a,'"event": "DATA_ENABLED"')
    ready(b,'"event": "DATA_ENABLED"')
    require_live(a,b,monitor)
    print("L03 restarted Adapter PIDs",a[0].pid,b[0].pid,flush=True)
    return a,b

def server_restart_probe(root,left,right,host_a,host_b,expected,a,b,server,client,monitor):
    # Separate the default Adapter timeout from HY2's detection of the
    # stale QUIC connection. Never stop the old Client to manufacture EOF.
    print("L03.02 probe baseline PIDs",a[0].pid,b[0].pid,server[0].pid,client[0].pid,
          "peer",events(b,"event","READY")[0]["peer"],flush=True)
    wait_data_quiet(monitor)
    ack0=fresh_control(monitor,a,b,server,client)
    single_session(server,client)
    h0=len(observe(monitor,"HELLO"))
    fault=time.monotonic()
    wall_ms=time.time_ns()/1e6
    print("Server restart fault anchor",json.dumps({"mono":fault,"wall_ms":wall_ms}),flush=True)
    old=server
    stop(old)
    if old[0].returncode!=0 or len(events(old,"msg","client disconnected"))!=1 or len(closed(old))!=1:
        raise RuntimeError("old server shutdown not verified")
    require_live(a,b,client,monitor)
    server=start(right,root,"hy-server-restart",hy,"server","-c",root/"server.yaml",
                 "--disable-update-check","--log-format","json","--log-level","debug")
    ready(server,"server up and running")
    print("L03 HY2 server restarted",old[0].pid,"->",server[0].pid,
          "client unchanged",client[0].pid,"elapsed",time.monotonic()-fault,flush=True)

    def forward_errors():
        return [x for x in events(client,"msg","UDP forwarding error")
                if x.get("addr")=="127.0.0.1:19001"]

    # Observe a finite window while keeping the same Client and Server.
    # A faster native recovery is a valid alternate outcome, not a reason
    # to force an Adapter restart. The timeout branch must be natural.
    deadline=fault+65
    exits=set()
    eof_seen=False
    recovered=False
    while time.monotonic()<deadline:
        require_live(server,client,monitor)
        for role,item in (("A",a),("B",b)):
            if item[0].poll() is not None and role not in exits:
                adapter_summary(item,1,True)
                exits.add(role)
                print("Observed Adapter timeout",json.dumps({"role":role,
                      "pid":item[0].pid,"elapsed":time.monotonic()-fault}),flush=True)
        eofs=[x for x in forward_errors() if x.get("error")=="EOF"]
        if eofs and not eof_seen:
            eof_seen=True
            print("Observed live Client UDP EOF",json.dumps({"event":eofs[0],
                  "elapsed":time.monotonic()-fault,"client_pid":client[0].pid}),flush=True)
        if len(observe(monitor,"ACK"))>ack0 and not exits:
            require_live(a,b)
            quic_generation(server,client,1,2)
            if not eof_seen:
                raise RuntimeError("new QUIC without observed old UDP EOF")
            recovered=True
            print("Original Adapter pair recovered before timeout",flush=True)
            break
        if exits=={"A","B"} and eof_seen:
            break
        time.sleep(.05)
    else:
        print("Server restart observation deadline",json.dumps({
              "elapsed":time.monotonic()-fault,"eof_seen":eof_seen,
              "exits":sorted(exits),"hello_delta":len(observe(monitor,"HELLO"))-h0,
              "ack_delta":len(observe(monitor,"ACK"))-ack0,
              "client_connects":len(events(client,"msg","connected to server")),
              "server_connects":len(events(server,"msg","client connected"))}),flush=True)
        raise RuntimeError("server restart observation incomplete within 65s")
    require_live(server,client,monitor)
    if case_id=="L03.02.03":
        # A timing observation, not a performance threshold or proof of
        # the actual QUIC timer reset event. The prior 30s runs are the
        # fixed baseline; do not retry until a desired number appears.
        eof_wall_elapsed=(eofs[0]["time"]-wall_ms)/1000
        baseline=[39.9865200,39.9841169]
        print("QUIC idle contrast result",json.dumps({
              "client_max_idle_seconds":20,
              "baseline_client_max_idle_seconds":30,
              "baseline_eof_wall_elapsed_seconds":baseline,
              "eof_wall_elapsed_seconds":eof_wall_elapsed,
              "eof_advance_vs_baseline_seconds":[x-eof_wall_elapsed for x in baseline],
              "post_fault_hello_relative_seconds":[x["mono"]-fault for x in observe(monitor,"HELLO")[h0:]],
              "post_fault_ack_relative_seconds":[x["mono"]-fault for x in observe(monitor,"ACK")[ack0:]],
              "adapter_timeout_roles":sorted(exits),
              "native_recovery":recovered}),flush=True)
    if case_id=="L03.02.04":
        # Compare with all three prior observations, not a target SLA.
        # Negotiated idle is a source-derived expectation, not a qlog result.
        eof_wall_elapsed=(eofs[0]["time"]-wall_ms)/1000
        baseline=[39.9865200,39.9841169,39.97406884765625]
        print("QUIC idle contrast result",json.dumps({
              "server_max_idle_seconds":20,
              "client_max_idle_default_seconds":30,
              "expected_negotiated_idle_seconds":20,
              "baseline_cases":["L03.02.01","L03.02.02","L03.02.03"],
              "baseline_eof_wall_elapsed_seconds":baseline,
              "eof_wall_elapsed_seconds":eof_wall_elapsed,
              "eof_advance_vs_baseline_seconds":[x-eof_wall_elapsed for x in baseline],
              "post_fault_hello_relative_seconds":[x["mono"]-fault for x in observe(monitor,"HELLO")[h0:]],
              "post_fault_ack_relative_seconds":[x["mono"]-fault for x in observe(monitor,"ACK")[ack0:]],
              "adapter_timeout_roles":sorted(exits),
              "native_recovery":recovered}),flush=True)
    if recovered:
        persistent_snapshot(left,right,"server-restart-native-recovery",expected,attached=True)
        persistent_raw(root,host_a,host_b,"post-native-recovery",169,94)
        ping_both(host_a,host_b)
        require_live(a,b,server,client,monitor)
        quic_generation(server,client,1,2)
        wait_data_quiet(monitor)
        for item in (a,b):
            stop(item)
            adapter_summary(item,0)
        print(case_id,"OUTCOME: native recovery; timeout/restart branch not exercised",flush=True)
    else:
        persistent_snapshot(left,right,"server-restart-adapters-exited",expected)
        # With no senders, verify no new UDP traffic or connection in a
        # fixed passive interval. This is a bounded observation, not proof
        # of infinite quiescence.
        passive_start=time.monotonic()
        before=rows(monitor)
        if len(events(client,"msg","connected to server"))!=1 or events(server,"msg","client connected"):
            raise RuntimeError("unexpected QUIC recovery before explicit trigger")
        time.sleep(3)
        require_live(server,client,monitor)
        if rows(monitor)!=before:
            raise RuntimeError("local UDP traffic in passive interval")
        if len(events(client,"msg","connected to server"))!=1 or events(server,"msg","client connected"):
            raise RuntimeError("unexpected QUIC recovery without local request")
        print("Passive no-request observation PASS",json.dumps({
              "seconds":time.monotonic()-passive_start,"hello_delta":0,"ack_delta":0,
              "client_connects":1,"new_server_connects":0}),flush=True)
        print("L03.02 detection evidence",json.dumps({
              "client_errors":forward_errors(),"client_udp_requests":events(client,"msg","UDP forwarding connect"),
              "hello_delta":len(observe(monitor,"HELLO"))-h0,
              "ack_delta":len(observe(monitor,"ACK"))-ack0}),flush=True)
        if case_id=="L03.02.02":
            trigger=time.monotonic()
            before_hello=len(observe(monitor,"HELLO"))
            before_ack=len(observe(monitor,"ACK"))
            before_req=len(events(client,"msg","UDP forwarding connect"))
            a,b=l03_start_pair(root,left,right,expected,monitor)
            require_live(a,b,server,client,monitor)
            quic_generation(server,client,1,2)
            print("Server restart trigger evidence",json.dumps({
                  "elapsed":time.monotonic()-trigger,
                  "hello":observe(monitor,"HELLO")[before_hello:],
                  "ack":observe(monitor,"ACK")[before_ack:],
                  "udp_requests":events(client,"msg","UDP forwarding connect")[before_req:],
                  "errors":forward_errors(),
                  "new_peer":events(b,"event","READY")[0]["peer"],
                  "client_pid":client[0].pid}),flush=True)
            persistent_raw(root,host_a,host_b,"post-server-restart",170,95)
            ping_both(host_a,host_b)
            require_live(a,b,server,client,monitor)
            quic_generation(server,client,1,2)
            wait_data_quiet(monitor)
            for item in (a,b):
                stop(item)
                adapter_summary(item,0)
            print("L03.02.02 explicit Adapter restart and demand reconnect: PASS",flush=True)
        else:
            print(case_id,"live Client detected old session loss; no new request: PASS",flush=True)
    require_live(server,client,monitor)
    persistent_snapshot(left,right,"server-restart-before-delete",expected)
    for ns in (left,right):
        nip(ns,"tuntap","del","dev","tap0","mode","tap")
    no_taps(left,right)
    print(case_id,"PASS: server restart observation complete",flush=True)
    return server,client

def l03_case(root,left,right,host_a,host_b,expected,a,b,server,client,monitor):
    original_peer=events(b,"event","READY")[0]["peer"]
    print("L03 baseline PIDs",a[0].pid,b[0].pid,server[0].pid,client[0].pid,
          "peer",original_peer,flush=True)
    wait_data_quiet(monitor)
    ack0=fresh_control(monitor,a,b,server,client)
    single_session(server,client)
    h0=len(observe(monitor,"HELLO"))
    t0=time.monotonic()
    if case_id in ("L03.01.01","L03.01.02"):
        underlay_loss(left,right,True)
        duration=12 if case_id=="L03.01.01" else 40
        print("Underlay loss begin",time.monotonic(),"seconds",duration,flush=True)
        time.sleep(duration)
        require_live(server,client,monitor)
        if len(observe(monitor,"ACK"))!=ack0 or len(observe(monitor,"HELLO"))<=h0:
            raise RuntimeError("fault window did not demonstrate missing ACK")
        if case_id=="L03.01.01":
            require_live(a,b)
            single_session(server,client)
            persistent_snapshot(left,right,"short-loss",expected,attached=True)
        else:
            for item in (a,b):
                item[0].wait(timeout=5)
                adapter_summary(item,1,True)
            persistent_snapshot(left,right,"long-loss-adapters-exited",expected)
            wait_for(lambda: bool(events(server,"msg","client disconnected")),5,"old QUIC disconnected")
            if len(events(server,"msg","client connected"))!=1:
                raise RuntimeError("unexpected extra QUIC connection during loss")
            print("L03 old QUIC disconnected and both Adapter control timeouts confirmed",flush=True)
        # Capture qdisc drops before deletion (no performance criterion).
        for ns,dev in ((left,"veth-a"),(right,"veth-b")):
            run(nsargs(ns,"tc","-s","qdisc","show","dev",dev))
        underlay_loss(left,right,False)
        print("Underlay restored",time.monotonic(),"elapsed",time.monotonic()-t0,flush=True)
        if case_id=="L03.01.02":
            a,b=l03_start_pair(root,left,right,expected,monitor)
            server_count,client_count=2,2
        else:
            server_count,client_count=1,1
    elif case_id=="L03.02":
        old=server
        stop(old)
        if old[0].returncode!=0:
            raise RuntimeError("HY2 server graceful stop failed")
        require_live(a,b,client,monitor)
        server=start(right,root,"hy-server-restart",hy,"server","-c",root/"server.yaml",
                     "--disable-update-check","--log-format","json","--log-level","debug")
        ready(server,"server up and running")
        print("L03 HY2 server restarted",old[0].pid,"->",server[0].pid,flush=True)
        server_count,client_count=1,2
    else:
        old=client
        stop(old)
        if old[0].returncode!=0:
            raise RuntimeError("HY2 client graceful stop failed")
        require_live(a,b,server,monitor)
        wait_for(lambda: bool(events(server,"msg","client disconnected")),5,"old client disconnected")
        client=start(left,root,"hy-client-restart",hy,"client","-c",root/"client.yaml",
                     "--disable-update-check","--log-format","json","--log-level","debug")
        ready(client,"UDP forwarding listening")
        print("L03 HY2 client restarted",old[0].pid,"->",client[0].pid,flush=True)
        server_count,client_count=2,1
    # No rescue restart in the short loss or HY2 process restart cases.
    # Failure is evidence of a gap, not permission to silently change the test.
    wait_for(lambda: len(observe(monitor,"ACK"))>ack0,25,"post-fault ACK")
    require_live(a,b,server,client,monitor)
    quic_generation(server,client,server_count,client_count)
    if case_id=="L03.01.01":
        single_session(server,client)
        if events(b,"event","PEER_CHANGED"):
            raise RuntimeError("short outage unexpectedly changed peer")
    persistent_snapshot(left,right,"l03-recovered",expected,attached=True)
    print("L03 recovered Adapter PIDs",a[0].pid,b[0].pid,
          "peer events",json.dumps(events(b,"event","READY")+events(b,"event","PEER_CHANGED")),flush=True)
    persistent_raw(root,host_a,host_b,"post-l03-recovery",168,93)
    ping_both(host_a,host_b)
    require_live(a,b,server,client,monitor)
    quic_generation(server,client,server_count,client_count)
    wait_data_quiet(monitor)
    for item in (a,b):
        stop(item)
        adapter_summary(item,0)
    persistent_snapshot(left,right,"l03-before-delete",expected)
    for ns in (left,right):
        nip(ns,"tuntap","del","dev","tap0","mode","tap")
    no_taps(left,right)
    print(case_id,"PASS: recovered L2, persistent TAP retained until explicit deletion",flush=True)
    return server,client

rc=0
try:
    with tempfile.TemporaryDirectory(prefix="dtq-lifecycle.",dir="/tmp") as tmp:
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
            idle = "12s" if case_id == "L02.02" else "60s"
            print("CASE",case_id,"HY2 idle timeout",idle,"adapter heartbeat 10s / timeout 30s",flush=True)
            cfg={
              "server":{"listen":"10.200.0.2:19000","tls":{"cert":str(cert),"key":str(key)},
                        "auth":{"type":"password","password":auth},"disableUDP":False,"udpIdleTimeout":idle},
              "client":{"server":"10.200.0.2:19000","auth":auth,
                        "tls":{"sni":"dtq.invalid","ca":str(cert),"insecure":False},"lazy":False,
                        "udpForwarding":[{"listen":"127.0.0.1:19002","remote":"127.0.0.1:19003","timeout":idle}]}
            }
            if case_id=="L03.02.03":
                # Change only the Client's advertised QUIC idle timeout.
                # The Server remains at 30s; the negotiated idle timeout
                # is expected to be the smaller nonzero value, 20s.
                cfg["client"]["quic"]={"maxIdleTimeout":"20s"}
                print("QUIC idle contrast configuration",json.dumps({
                    "client_max_idle":"20s","server_max_idle_default":"30s",
                    "expected_negotiated_idle":"20s","client_keepalive_default":"10s",
                    "adapter_heartbeat":"10s","adapter_timeout":"30s",
                    "udp_idle":idle}),flush=True)
            elif case_id=="L03.02.04":
                # ChromeParrot pins Client idle to 30s. Change only the
                # Server configuration relative to the original baseline.
                # Both the original and restarted Server use this config.
                cfg["server"]["quic"]={"maxIdleTimeout":"20s"}
                print("QUIC idle contrast configuration",json.dumps({
                    "client_max_idle_default":"30s","client_chrome_parrot_default":True,
                    "server_max_idle":"20s","expected_negotiated_idle":"20s",
                    "client_keepalive_default":"10s","adapter_heartbeat":"10s",
                    "adapter_timeout":"30s","udp_idle":idle}),flush=True)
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
            monitor=start(left,root,"control-monitor",sys.executable,"-c",MONITOR)
            ready(monitor,'"event": "MONITOR_READY"')
            if case_id=="L02.03" or case_id.startswith("L03."):
                for ns in (left,right):
                    nip(ns,"tuntap","add","dev","tap0","mode","tap")
                attach(left,host_a,"02:00:00:00:01:01","10.201.0.1/24")
                attach(right,host_b,"02:00:00:00:01:02","10.201.0.2/24")
                persistent_initial=persistent_snapshot(left,right,"before-first-attach")
                print(case_id,"T01 external persistent TAP creation: PASS",flush=True)
            activation = root / "data.enabled"
            b=start(right,root,"adapter-b",sys.executable,adapter,"server",
                    "--activate-file",activation)
            ready(b,'"event": "TAP_CREATED"')
            a=start(left,root,"adapter-a",sys.executable,adapter,"client",
                    "--activate-file",activation)
            ready(a,'"event": "READY"')
            ready(b,'"event": "READY"')
            print("P07-X01 Session HELLO/ACK: PASS",flush=True)
            if case_id=="L02.03" or case_id.startswith("L03."):
                persistent_snapshot(left,right,"first-attach",persistent_initial,attached=True)
                print(case_id,"T02 attach existing TAP: PASS",flush=True)
            else:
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

            initial_ids=tap_ids(left,right)
            print("Initial TAP ifindex",initial_ids,flush=True)
            require_live(a,b,client,server,monitor)
            wait_for(lambda: bool(observe(monitor,"HELLO") and observe(monitor,"ACK")),3,"initial observed HELLO/ACK")
            single_session(server,client)
            raw_pair(root,host_a,host_b,"baseline")
            require_live(a,b,client,server,monitor)
            single_session(server,client)
            if case_id in ("L03.02.01","L03.02.02","L03.02.03","L03.02.04"):
                server,client=server_restart_probe(root,left,right,host_a,host_b,persistent_initial,
                                                   a,b,server,client,monitor)
            elif case_id.startswith("L03."):
                server,client=l03_case(root,left,right,host_a,host_b,persistent_initial,
                                       a,b,server,client,monitor)
            elif case_id=="L01":
                wait_data_quiet(monitor)
                require_live(a,b,client,server,monitor)
                single_session(server,client)
                c=idle_window(monitor,75)
                if c["HELLO"]<7 or c["ACK"]<7:
                    raise RuntimeError("insufficient periodic control exchanges")
                require_live(a,b,client,server,monitor)
                single_session(server,client)
                if tap_ids(left,right)!=initial_ids:
                    raise RuntimeError("TAP changed during idle")
                raw_pair(root,host_a,host_b,"post-idle")
                ping_both(host_a,host_b)
                single_session(server,client)
                for item in (a,b):
                    stop(item)
                    s=adapter_summary(item,0)
                    if min(s["hello"],s["ack"])<8 or s["peer_changes"]!=0:
                        raise RuntimeError("heartbeat/peer assertion")
                no_taps(left,right)
                print("L01 PASS: 75s no data, periodic control, same session, bidirectional L2 restored",flush=True)
            elif case_id=="L02.01":
                # Pause only A. B must reach its own control timeout naturally.
                pause(a)
                before=len(observe(monitor,"HELLO"))
                before_ack=len(observe(monitor,"ACK"))
                start_at=time.monotonic()
                wait_for(lambda: b[0].poll() is not None,36,"B control timeout")
                print("B exit after pause",time.monotonic()-start_at,flush=True)
                adapter_summary(b,1,True)
                require_live(a,client,server,monitor)
                if len(observe(monitor,"HELLO"))!=before or len(observe(monitor,"ACK"))!=before_ack:
                    raise RuntimeError("unexpected control during pause")
                # Last control on A and B differed slightly; hold until at least
                # 31s after confirmed pause before resuming A.
                time.sleep(max(0,31-(time.monotonic()-start_at)))
                resume(a)
                a[0].wait(timeout=5)
                adapter_summary(a,1,True)
                no_taps(left,right)
                single_session(server,client)
                print("L02.01 PASS: both control timeouts, exit 1, TAP removed; HY2 session still open",flush=True)
            elif case_id=="L02.03":
                print("L02.03 T03 baseline exact RAW: PASS",flush=True)
                original_peer=events(b,"event","READY")[0]["peer"]
                print("Initial persistent Adapter PIDs",a[0].pid,b[0].pid,
                      "HY2 peer",original_peer,flush=True)
                wait_data_quiet(monitor)
                require_live(a,b,server,client,monitor)
                single_session(server,client)
                for item in (a,b):
                    stop(item)
                    adapter_summary(item,0)
                print("L02.03 T04 normal Adapter exits: PASS",flush=True)
                persistent_snapshot(left,right,"after-normal-exit",persistent_initial)
                print("L02.03 T05 TAP identity retained: PASS",flush=True)
                print("L02.03 T06 detached carrier observed: PASS",flush=True)
                a,b=restart_persistent_pair(root,left,right,2,persistent_initial,
                                            server,client,monitor,original_peer)
                print("L02.03 T07 reattach existing TAP: PASS",flush=True)
                persistent_raw(root,host_a,host_b,"post-normal-exit",166,91)
                ping_both(host_a,host_b)
                require_live(a,b,server,client,monitor)
                single_session(server,client)
                print("L02.03 T08 L2 after normal restart: PASS",flush=True)
                wait_data_quiet(monitor)
                require_live(a,b,server,client,monitor)
                # Same fault injection as L02.01; retain the system-owned TAP.
                pause(a)
                before=len(observe(monitor,"HELLO"))
                before_ack=len(observe(monitor,"ACK"))
                start_at=time.monotonic()
                wait_for(lambda: b[0].poll() is not None,36,"B control timeout")
                print("B exit after pause",time.monotonic()-start_at,flush=True)
                adapter_summary(b,1,True)
                require_live(a,server,client,monitor)
                persistent_snapshot(left,right,"B-timeout-A-paused",persistent_initial)
                if len(observe(monitor,"HELLO"))!=before or len(observe(monitor,"ACK"))!=before_ack:
                    raise RuntimeError("unexpected control during pause")
                time.sleep(max(0,31-(time.monotonic()-start_at)))
                resume(a)
                a[0].wait(timeout=5)
                adapter_summary(a,1,True)
                persistent_snapshot(left,right,"after-both-timeout",persistent_initial)
                single_session(server,client)
                print("L02.03 T09 control timeout retains TAP: PASS",flush=True)
                a,b=restart_persistent_pair(root,left,right,3,persistent_initial,
                                            server,client,monitor,original_peer)
                persistent_raw(root,host_a,host_b,"post-control-timeout",167,92)
                ping_both(host_a,host_b)
                require_live(a,b,server,client,monitor)
                single_session(server,client)
                persistent_snapshot(left,right,"after-timeout-recovery",persistent_initial,attached=True)
                print("L02.03 T10 L2 after timeout restart: PASS",flush=True)
                wait_data_quiet(monitor)
                for item in (a,b):
                    stop(item)
                    adapter_summary(item,0)
                persistent_snapshot(left,right,"before-explicit-delete",persistent_initial)
                single_session(server,client)
                for ns in (left,right):
                    nip(ns,"tuntap","del","dev","tap0","mode","tap")
                no_taps(left,right)
                print("L02.03 explicit system-owned TAP deletion: PASS",flush=True)
                print("L02.03 PASS: persistent TAP identity retained across normal/timeout exits and reattach; L2 restored",flush=True)
            else:
                # 12s > 10s heartbeat; 15s pause > 12s idle timeout but
                # < 30s adapter timeout. Preserve TAP descriptors.
                pause(a)
                pause(b)
                t0=time.monotonic()
                h0=len(observe(monitor,"HELLO"))
                ack0=len(observe(monitor,"ACK"))
                data0=len(observe(monitor,"DATA"))
                time.sleep(15)
                require_live(a,b,server,client,monitor)
                same_quic(server,client)
                old=requests(server)
                ended=closed(server)
                if len(old)!=1 or len(ended)!=1 or ended[0]["sessionID"]!=old[0]["sessionID"]:
                    raise RuntimeError("old server session did not close exactly once")
                if len(events(client,"msg","UDP forwarding closed"))!=1:
                    raise RuntimeError("old client session did not close")
                if (len(observe(monitor,"HELLO")),len(observe(monitor,"ACK")),len(observe(monitor,"DATA")))!=(h0,ack0,data0):
                    raise RuntimeError("traffic observed while both adapters stopped")
                if tap_ids(left,right)!=initial_ids:
                    raise RuntimeError("TAP changed during pause")
                print("Old HY2 session closed; pause seconds",time.monotonic()-t0,
                      "session",old[0]["sessionID"],flush=True)
                resume(b)
                resume(a)
                wait_for(lambda: len(observe(monitor,"ACK"))>ack0,8,"new HELLO/ACK")
                wait_for(lambda: len(requests(server))>=2,2,"new server session")
                require_live(a,b,client,server,monitor)
                same_quic(server,client)
                new=requests(server)
                if len(new)!=2 or new[1]["sessionID"]==old[0]["sessionID"]:
                    raise RuntimeError("new distinct UDP session not observed")
                if len(events(client,"msg","UDP forwarding connect"))!=2 or len(closed(server))!=1:
                    raise RuntimeError("unexpected session sequence")
                if tap_ids(left,right)!=initial_ids:
                    raise RuntimeError("TAP changed after resume")
                print("Recreated session",old[0]["sessionID"],"->",new[1]["sessionID"],flush=True)
                raw_pair(root,host_a,host_b,"post-recreate")
                ping_both(host_a,host_b)
                require_live(a,b,client,server,monitor)
                same_quic(server,client)
                if len(requests(server))!=2 or len(closed(server))!=1:
                    raise RuntimeError("recreated session not stable during test")
                for item in (a,b):
                    stop(item)
                    s=adapter_summary(item,0)
                    if min(s["hello"],s["ack"])<2:
                        raise RuntimeError("fresh control not processed")
                    if item==a and s["peer_changes"]!=0:
                        raise RuntimeError("unexpected A peer change")
                    if item==b and s["peer_changes"]>1:
                        raise RuntimeError("multiple B peer changes")
                no_taps(left,right)
                print("L02.02 PASS: UDP session expired/recreated, same TAP descriptors/processes, L2 recovered",flush=True)
            require_live(client,server,monitor)
            for item in (monitor,client,server):
                stop(item)
                if item[0].returncode!=0:
                    raise RuntimeError("service/monitor shutdown failed")
            print(case_id,"functional assertions complete",flush=True)
        finally:
            for item in list(paused):
                resume(item)
            for item in reversed(children):
                stop(item)
            for item in children:
                dump(item)
except BaseException as exc:
    rc=1
    print(case_id,"failure:",repr(exc),file=sys.stderr,flush=True)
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
    print(case_id,"exit:",rc,flush=True)
sys.exit(rc)
