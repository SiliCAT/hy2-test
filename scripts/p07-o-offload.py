#!/usr/bin/env python3
"""O01/O02/O03: actual Linux bridge + namespace pair, byte-exact UDP relay evidence."""
import collections
import contextlib
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import select
import signal
import socket
import stat
import struct
import subprocess
import sys
import tempfile
import threading
import time

spec=importlib.util.spec_from_file_location("v04",Path(__file__).with_name("p07-v04-dataplane.py"))
v4=importlib.util.module_from_spec(spec)
spec.loader.exec_module(v4)
lab,v3,USER=v4.lab,v4.v3,v4.USER
BIN,PROFILE,STAGE=None,None,None
L,R="192.0.2.2","198.51.100.2"
LP,RP="192.0.2.1","198.51.100.1"
PORT=19003
CONTROLS=(lab.HELLO,lab.ACK)
V4=("198.18.10.1","198.18.10.2")
V6=("fd42:701::1","fd42:701::2")
FEATURES=("tx-checksumming","tcp-segmentation-offload","generic-segmentation-offload","generic-receive-offload")

def event(event_name,**kw):
    print(json.dumps(dict(event=event_name,profile=PROFILE,**kw),sort_keys=True),flush=True)

def disable_ipv6():
    for name in ("all","default"):
        Path(f"/proc/sys/net/ipv6/conf/{name}/disable_ipv6").write_text("1\n")
    lab.ip("link","set","lo","up")

def feature(dev,where):
    value=subprocess.check_output(["ethtool","-k",dev],text=True)
    event("FEATURES",where=where,dev=dev,features=value)
    return {r.split(": ",1)[0].strip():r.split(": ",1)[1].split()[0]
            for r in value.splitlines() if ": " in r and len(r.split(": ",1)[1].split())}

def configure(dev,mode,where):
    if mode in ("all","tx"):
        args=["tx","off","tso","off","gso","off"]
        if mode=="all":
            args+=["gro","off"]
    elif mode=="gro":
        args=["gro","off"]
    elif mode=="source":
        args=["tx","on","tso","on","gso","on","gro","off"]
    else:
        assert mode=="default", mode
        args=[]
    if args:
        subprocess.run(["ethtool","-K",dev,*args],check=True)
    f=feature(dev,where)
    if mode=="source":
        assert all(f[k]=="on" for k in FEATURES[:3]) and f[FEATURES[3]]=="off",f
    elif mode in ("tx","all"):
        assert all(f[k]=="off" for k in FEATURES[:3]),f
    if mode in ("all","gro"):
        assert f[FEATURES[3]]=="off",f
    return f

def run(*args):
    try:
        return subprocess.check_output(args,text=True,stderr=subprocess.STDOUT)
    except subprocess.CalledProcessError as exc:
        event("COMMAND_FAILURE",command=list(args),code=exc.returncode,output=exc.output)
        raise

def declaration(dev,container):
    # Private mount hierarchy, including fresh sysfs in the selected netns.
    # Explicit real builtin application, not proof of automatic Incus/udev timing.
    with tempfile.TemporaryDirectory(prefix="decl-",dir=STAGE) as d:
        cfg=Path(d)/"cfg"
        cfg.mkdir()
        if container:
            root=Path(d)/"root"
            (root/"etc/netplan").mkdir(parents=True)
            y=root/"etc/netplan/10-offload.yaml"
            y.write_text("""network:
  version: 2
  renderer: networkd
  ethernets:
    l2uplink0:
      dhcp4: false
      dhcp6: false
      accept-ra: false
      link-local: []
      mtu: 1500
      optional: true
      transmit-checksum-offload: false
      tcp-segmentation-offload: false
      tcp6-segmentation-offload: false
      generic-segmentation-offload: false
      generic-receive-offload: false
      large-receive-offload: false
""")
            y.chmod(0o600)
            event("NETPLAN_GENERATE",output=run("netplan","generate","--root-dir",str(root)),yaml=y.read_text())
            files=list((root/"run/systemd/network").glob("*.link"))
            assert len(files)==1,files
            linkfile=cfg/files[0].name
            linkfile.write_text(files[0].read_text())
        else:
            linkfile=cfg/"01-p07-offload.link"
            linkfile.write_text("[Match]\nOriginalName="+dev+"\n[Link]\n"
                  "TransmitChecksumOffload=no\nTCPSegmentationOffload=no\nTCP6SegmentationOffload=no\n"
                  "GenericSegmentationOffload=no\nGenericReceiveOffload=no\nLargeReceiveOffload=no\n")
        before=feature(dev,"declaration-before")
        event("LINK_CONFIG",dev=dev,content=linkfile.read_text())
        output=run("unshare","--mount","--propagation","private","--","bash","-ceu",
            'umount /sys; mount -t sysfs sysfs /sys; mount --bind "$1" /run/systemd/network; '
            'mount -t tmpfs tmpfs /run/udev; '
            'SYSTEMD_LOG_LEVEL=debug udevadm test-builtin net_setup_link "/sys/class/net/$2"',
            "p07",str(cfg),dev)
        event("LINK_APPLY",dev=dev,output=output)
        assert linkfile.name in output,output
        after=feature(dev,"declaration-after")
        keys=("tx-checksumming","tx-tcp-segmentation","tx-tcp6-segmentation",
              "generic-segmentation-offload","generic-receive-offload","tx-udp-segmentation")
        assert all(after.get(k,"off")=="off" for k in keys), (dev,before,after)
        if after["tcp-segmentation-offload"]!="off":
            event("DECLARATIVE_FEATURE_GAP",dev=dev,aggregate=after["tcp-segmentation-offload"],
                  active={k:v for k,v in after.items() if k.startswith("tx-tcp") and v=="on"})
        return after

class Relay:
    def __init__(self):
        self.left=lab.udp(os.getpid(),LP,19002)
        self.right=lab.udp(os.getpid(),RP,19002)
        self.records=[]
        self.errors=[]
        self.client=None
        self.stop=False
        self.thread=threading.Thread(target=self.loop,daemon=True)
        self.thread.start()
    def loop(self):
        try:
            while not self.stop:
                ready,_,_=select.select([self.left,self.right],[],[],.1)
                for s in ready:
                    b,addr=s.recvfrom(65535)
                    if s is self.right:
                        assert addr[0]==R,addr
                        if b==lab.HELLO:
                            self.client=addr
                        assert addr==self.client,addr
                        self.records.append(("R-L",b))
                        assert self.left.sendto(b,(L,PORT))==len(b)
                    else:
                        assert addr==(L,PORT) and self.client is not None,(addr,self.client)
                        self.records.append(("L-R",b))
                        assert self.right.sendto(b,self.client)==len(b)
        except BaseException as exc:
            self.errors.append(repr(exc))
    def data(self,offset):
        assert not self.errors,self.errors
        return [(d,b) for d,b in self.records[offset:] if b not in CONTROLS]
    def close(self):
        self.stop=True
        self.thread.join(2)
        self.left.close()
        self.right.close()
        assert not self.thread.is_alive() and not self.errors,self.errors

class MacProbe(lab.Adapter):
    def __init__(self,pid,node):
        self.log=tempfile.TemporaryFile()
        self.pid=pid
        try:
            script=str(Path(STAGE)/"macvtap-probe.py")
            with lab.inside(pid):
                self.proc=subprocess.Popen(["setpriv","--reuid",str(USER.pw_uid),"--regid",str(USER.pw_gid),
                        "--clear-groups","--bounding-set=-all","--inh-caps=-all","--ambient-caps=-all",
                        "--no-new-privs",sys.executable,"-u",script,str(node),"mvt0",L,str(PORT),LP],
                        stdout=self.log,stderr=subprocess.STDOUT)
            a=self.wait("MACVTAP_ATTACHED")
            self.bind=tuple(a["bind"])
            assert a["device"]==node.stat().st_rdev and a["offload_request"]==0
            assert os.readlink(f"/proc/{self.proc.pid}/ns/net")==os.readlink(f"/proc/{pid}/ns/net")
            event("ATTACHED",backend="macvtap-fixture",detail=a)
        except BaseException:
            self.close()
            raise

def veth(a,b,pid=None):
    lab.ip("link","add",a,"type","veth","peer","name",b)
    if pid is not None:
        lab.ip("link","set",b,"netns",str(pid))

def setup_transport(pid,dev,addr,peer):
    veth(dev,"udp0",pid)
    lab.ip("link","set",dev,"mtu","1600","addrgenmode","none","up")
    lab.ip("addr","add",peer+"/30","dev",dev)
    with lab.inside(pid):
        lab.ip("link","set","udp0","mtu","1600","addrgenmode","none","up")
        lab.ip("addr","add",addr+"/30","dev","udp0")

def setup_bridge(side,ep,ap,macvtap=False):
    br=side+"br"
    host=side+"host"
    eport=side+"ep"
    lab.ip("link","add",br,"type","bridge","stp_state","0","mcast_snooping","0")
    lab.ip("link","set",br,"mtu","1500","addrgenmode","none","up")
    veth(eport,"end0",ep)
    dev="lower0" if macvtap else "l2uplink0"
    veth(host,dev,None if macvtap else ap)
    for p in (host,eport):
        lab.ip("link","set",p,"master",br,"mtu","1500","addrgenmode","none","up")
    with lab.inside(ep):
        lab.ip("link","set","end0","mtu","1500","addrgenmode","none","multicast","off","up")
        configure("end0","source" if side=="l" else "all",side+"-endpoint")
        # Leave addresses absent until both adapters are ready, so setup
        # control traffic is not mistaken for a data-plane startup race.
        emac=lab.link("end0")["address"]
    node=None
    if macvtap:
        configure(host,"default","left-host")
        lab.ip("link","set",dev,"mtu","1500","addrgenmode","none","up")
        configure(dev,"default","left-lower")
        lab.ip("link","add","link",dev,"name","mvt0","type","macvtap","mode","passthru")
        # Passthru sets lower promiscuity, but macvlan multicast filtering also
        # requires explicit promiscuity on the MACVTAP interface itself.
        lab.ip("link","set","mvt0","mtu","1500","addrgenmode","none","promisc","on","up")
        event("MACVTAP_PROMISC",link=lab.link("mvt0"))
        idx=lab.link("mvt0")["ifindex"]
        candidates=list(Path("/sys/class/net/mvt0").glob("tap*/dev"))
        if not candidates:
            candidates=[Path(f"/sys/class/macvtap/tap{idx}/dev")]
        assert len(candidates)==1 and candidates[0].is_file(),candidates
        assert candidates[0].parent.name==f"tap{idx}",candidates
        major,minor=map(int,candidates[0].read_text().strip().split(":"))
        node=Path(STAGE)/f"macvtap-{idx}"
        os.mknod(node,stat.S_IFCHR|0o600,os.makedev(major,minor))
        os.chown(node,USER.pw_uid,USER.pw_gid)
        event("MACVTAP_NODE",major=major,minor=minor,ifindex=idx,source=str(candidates[0]))
        configure("mvt0","default","macvtap-before-open")
    else:
        modes={"default":("default","default"),"host-tx":("tx","default"),
               "container-gro":("default","gro"),"host-tx-container-gro":("tx","gro"),
               "both-all":("all","all")}
        if side=="l" and PROFILE=="declarative":
            declaration(host,False)
        else:
            configure(host,"all" if side=="r" else modes[PROFILE][0],side+"-host")
        with lab.inside(ap):
            # Apply profiles while link is down, before candidate start.
            if side=="l" and PROFILE=="declarative":
                declaration(dev,True)
            else:
                configure(dev,"all" if side=="r" else modes[PROFILE][1],side+"-container")
            lab.ip("link","set",dev,"mtu","1500","addrgenmode","none","up")
            idx=lab.link(dev)["ifindex"]
    event("BRIDGE",side=side,host=host,host_ifindex=lab.link(host)["ifindex"],bridge=br,endpoint_mac=emac,
          ports=json.loads(lab.ip("-j","link","show","master",br)))
    return idx,emac,node

def collect(s):
    return v4.observe(s,seconds=.18)

def digest(b):
    return hashlib.sha256(b).hexdigest()

def raw_frame(n,token,src,dst,eth=b"\x88\xb5"):
    return dst+src+eth+hashlib.shake_256(str(token).encode()).digest(n-14)

def raw_matrix(eps,macs,relay):
    offset=len(relay.records)
    expected=[]
    with contextlib.ExitStack() as st:
        raw=[st.enter_context(v4.raw(p,"end0",True)) for p in eps]
        for i in (0,1):
            src=bytes.fromhex(macs[i].replace(":",""))
            dst=bytes.fromhex(macs[1-i].replace(":",""))
            # MAC learned, unknown unicast, multicast, broadcast, real ARP packet.
            cases=[raw_frame(n,(i,n),src,dst) for n in (14,42,60,64,1364,1514)]
            cases+=[raw_frame(64,(i,"multi"),src,bytes.fromhex("01005e010203")),
                    raw_frame(64,(i,"unknown"),bytes.fromhex("0244545100"+str(i+1).zfill(2)),bytes.fromhex("02445451ff99")),
                    raw_frame(64,(i,"bcast"),src,b"\xff"*6)]
            cases+=[b"\xff"*6+src+b"\x08\x06"+struct.pack("!HHBBH",1,0x800,6,4,1)+src+
                    socket.inet_aton(V4[i])+bytes(6)+socket.inet_aton("198.18.10.99")]
            for b in cases:
                assert raw[i].send(b)==len(b)
                row=lab.receive(raw[1-i],lambda x,a:a[2]!=socket.PACKET_OUTGOING and x==b,2)
                assert row is not None,("raw frame absent",i,len(b),digest(b))
                # Count the same frame at relay and destination, with no echo.
                assert lab.receive(raw[1-i],lambda x,a:a[2]!=socket.PACKET_OUTGOING and x==b,.06) is None
                assert lab.receive(raw[i],lambda x,a:a[2]!=socket.PACKET_OUTGOING and x==b,.06) is None
                direction="L-R" if i==0 else "R-L"
                expected.append((direction,b))
                event("RAW_EXACT",direction=direction,bytes=len(b),sha256=digest(b))
    time.sleep(.1)
    # Ignore independently generated neighbour traffic, never ignore a duplicate of a test frame.
    corpus={b for _,b in expected}
    got=[(d,b) for d,b in relay.data(offset) if b in corpus]
    assert collections.Counter(got)==collections.Counter(expected),(len(got),len(expected))
    for i,side in enumerate(("l","r")):
        fdb=json.loads(run("bridge","-j","fdb","show","br",side+"br"))
        assert any(x.get("mac")==macs[1-i] and x.get("ifname")==side+"host" for x in fdb),fdb
        event("FDB",side=side,entries=fdb)
    event("RAW_VERDICT",count=len(expected),no_echo=True)

def native_matrix(eps,relay,mon):
    offset=len(relay.records)
    outcomes=[]
    with contextlib.ExitStack() as st:
        captures=[st.enter_context(v4.raw(p,"end0",True)) for p in eps]
        def record(name,i,success,**kw):
            outcomes.append(success)
            event("APPLICATION",name=name,direction=("L-R","R-L")[i],success=success,**kw)
        for family,addrs,n in ((socket.AF_INET,V4,1472),(socket.AF_INET6,V6,1452)):
            for i in (0,1):
                with v4.native_socket(eps[i],family,socket.SOCK_DGRAM,addrs[i]) as s, v4.native_socket(eps[1-i],family,socket.SOCK_DGRAM,addrs[1-i]) as t:
                    t.settimeout(.8)
                    data=hashlib.shake_256(repr((family,i,"udp")).encode()).digest(n)
                    assert s.sendto(data,t.getsockname())==n
                    try:
                        got,addr=t.recvfrom(n+1)
                        assert got==data and addr==s.getsockname()
                        ok=True
                    except TimeoutError:
                        ok=False
                    record("UDP-MTU",i,ok,family=family,bytes=n,sha256=digest(data))
                    # Real kernel UDP GSO: 4 distinct datagrams in one sendmsg().
                    pieces=[hashlib.shake_256(repr((family,i,j)).encode()).digest(n) for j in range(4)]
                    buf=b"".join(pieces)
                    assert s.sendmsg([buf],[(socket.IPPROTO_UDP,103,struct.pack("=H",n))],0,t.getsockname())==len(buf)
                    delivered=[]
                    for _ in pieces:
                        try:
                            b,addr=t.recvfrom(n+1)
                        except TimeoutError:
                            break
                        assert addr==s.getsockname() and b in pieces
                        delivered.append(b)
                    assert len(set(delivered))==len(delivered)
                    record("UDP-GSO",i,delivered==pieces,family=family,expected=4,received=len(delivered),
                           payload_sha256=[digest(b) for b in delivered])
                with lab.inside(eps[i]):
                    p=subprocess.run(["ping","-4" if family==socket.AF_INET else "-6","-n","-M","do","-c","1","-W","1","-s",str(n),addrs[1-i]],
                                     text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
                    record("ICMP-MTU",i,p.returncode==0,family=family,output=p.stdout)
            # One connected real TCP stream, both directions. No fabricated SYN or GSO metadata.
            with v4.native_socket(eps[0],family,socket.SOCK_STREAM,addrs[0]) as s, v4.native_socket(eps[1],family,socket.SOCK_STREAM,addrs[1]) as listener:
                s.settimeout(2)
                listener.settimeout(2)
                listener.listen(1)
                try:
                    s.connect(listener.getsockname())
                    t=listener.accept()[0]
                except TimeoutError:
                    for i in (0,1):
                        record("TCP-32KiB",i,False,family=family,reason="handshake timeout")
                else:
                    with t:
                        t.settimeout(2)
                        for i,(sender,receiver) in enumerate(((s,t),(t,s))):
                            payload=hashlib.shake_256(repr((family,i,"tcp")).encode()).digest(32768)
                            try:
                                sender.setsockopt(socket.IPPROTO_TCP,socket.TCP_CORK,1)
                                sender.sendall(payload)
                                sender.setsockopt(socket.IPPROTO_TCP,socket.TCP_CORK,0)
                                got=v4.recvn(receiver,len(payload))
                                assert got==payload
                                ok=True
                            except (TimeoutError,ConnectionError):
                                ok=False
                            record("TCP-32KiB",i,ok,family=family,bytes=len(payload),sha256=digest(payload))
        time.sleep(.3)
        rows=[collect(s) for s in captures]
        received=relay.data(offset)
        # Compare actual decoded Ethernet bytes at relay to independent destination captures.
        # Frame sources may expose GSO at PACKET_OUTGOING, so do not equate source superframes with wire frames.
        for i,direction in enumerate(("L-R","R-L")):
            tx=[b for d,b in received if d==direction]
            rx=[b for b,kind,aux in rows[1-i]]
            if all(outcomes):
                assert tx,("no native relay output",direction)
            assert collections.Counter(tx)==collections.Counter(rx),("relay versus destination",direction,len(tx),len(rx))
            for b in tx:
                assert 14<=len(b)<=1514,(direction,len(b))
                if b[12:14] in (b"\x08\x00",b"\x86\xdd"):
                    version,proto,payload,valid=v4.parse_ip(b)
                    assert valid,(direction,version,proto,len(b),digest(b))
                    event("WIRE_EXACT",direction=direction,version=version,proto=proto,bytes=len(b),sha256=digest(b),checksum_valid=valid)
                else:
                    event("WIRE_EXACT",direction=direction,ethertype=b[12:14].hex(),bytes=len(b),sha256=digest(b))
            event("WIRE_VERDICT",direction=direction,frames=len(tx),bytes=sum(map(len,tx)))
        observed=collect(mon)
        oversized=sum(len(b)>1514 for b,_,_ in observed)
        partial=sum(bool(aux[0]&v4.CSUMNOTREADY) for _,_,aux in observed)
        for b,kind,aux in observed:
            if len(b)>1514 or aux[0]&v4.CSUMNOTREADY:
                event("INGRESS_OFFLOAD",bytes=len(b),sha256=digest(b),aux=list(aux),pkttype=kind)
        packets,drops=struct.unpack("=II",mon.getsockopt(v4.SOL_PACKET,6,8))
        assert drops==0 and packets>=len(observed),(packets,drops,len(observed))
        event("INGRESS_OBSERVATION",oversized=oversized,checksum_partial=partial,frames=len(observed),socket_packets=packets,socket_drops=drops)
    return all(outcomes),oversized,partial

def checksum(data):
    if len(data)%2: data+=b"\0"
    total=sum(struct.unpack("!%dH"%(len(data)//2),data))
    while total>>16: total=(total&65535)+(total>>16)
    return (~total)&65535

def fragment_matrix(eps,macs,relay):
    # MACVLAN multicast receive processing may defragment IPv4. Test this
    # explicitly: successful UDP application delivery is not L2 transparency.
    with contextlib.ExitStack() as st:
        raw=[st.enter_context(v4.raw(p,"end0",True)) for p in eps]
        for i in (0,1):
            st.enter_context(v4.native_socket(eps[i],socket.AF_INET,socket.SOCK_DGRAM,V4[i],40002))
        for i in (0,1):
            for multicast in (False,True):
                src=socket.inet_aton(V4[i])
                dst=socket.inet_aton("239.1.2.3" if multicast else V4[1-i])
                smac=bytes.fromhex(macs[i].replace(":",""))
                dmac=bytes.fromhex("01005e010203" if multicast else macs[1-i].replace(":",""))
                ident=0x7010+2*i+int(multicast)
                payload=hashlib.shake_256(repr((i,multicast,"fragment")).encode()).digest(136)
                udp=struct.pack("!HHHH",40001,40002,144,0)+payload
                ucs=checksum(src+dst+b"\0\x11"+struct.pack("!H",len(udp))+udp) or 65535
                udp=udp[:6]+struct.pack("!H",ucs)+payload
                def packet(part,flags):
                    h=struct.pack("!BBHHHBBH4s4s",0x45,0,20+len(part),ident,flags,64,17,0,src,dst)
                    h=h[:10]+struct.pack("!H",checksum(h))+h[12:]
                    return dmac+smac+b"\x08\x00"+h+part
                expected=[packet(udp[:80],0x2000),packet(udp[80:],10)]
                offset=len(relay.records)
                for b in expected: assert raw[i].send(b)==len(b)
                time.sleep(.1)
                def match(b):
                    return len(b)>=34 and b[12:14]==b"\x08\x00" and b[18:20]==struct.pack("!H",ident) and b[26:34]==src+dst
                rx=[b for b,_,_ in v4.observe(raw[1-i],match,.35)]
                direction=("L-R","R-L")[i]
                tx=[b for d,b in relay.data(offset) if d==direction and match(b)]
                assert collections.Counter(tx)==collections.Counter(rx),(direction,multicast,tx,rx)
                exact=collections.Counter(tx)==collections.Counter(expected)
                changed="NONE"
                if not exact:
                    assert PROFILE=="macvtap" and i==0 and multicast,(PROFILE,direction,multicast,len(tx))
                    assert len(tx)==1,("unexpected fragment loss/duplication",len(tx))
                    version,proto,assembled,valid=v4.parse_ip(tx[0])
                    assert version==4 and proto==17 and valid and assembled==udp
                    assert tx[0][:14]==expected[0][:14] and not (int.from_bytes(tx[0][20:22],"big")&0x3fff)
                    changed="IPV4_REASSEMBLY"
                event("FRAGMENT_VERDICT",direction=direction,multicast=multicast,exact=exact,
                      transformation=changed,expected=[{"bytes":len(b),"sha256":digest(b)} for b in expected],
                      observed=[{"bytes":len(b),"sha256":digest(b)} for b in tx])

def trial(cycle):
    with contextlib.ExitStack() as st:
        ep=[st.enter_context(lab.keeper()) for _ in range(2)]
        ap=[st.enter_context(lab.keeper()) for _ in range(2)]
        for pid in ep+ap:
            with lab.inside(pid):
                disable_ipv6()
        setup_transport(ap[0],"lut",L,LP)
        setup_transport(ap[1],"rut",R,RP)
        mac=PROFILE=="macvtap"
        left,ml,node=setup_bridge("l",ep[0],ap[0],mac)
        right,mr,_=setup_bridge("r",ep[1],ap[1])
        host_index=lab.link("lhost")["ifindex"]
        try:
            # Receive monitor before the adapter (MACVTAP lower, not its post-normalization char FD).
            monitor_pid,monitor_dev=(os.getpid(),"lower0") if mac else (ap[0],"l2uplink0")
            mon=st.enter_context(v4.raw(monitor_pid,monitor_dev))
            mon.setsockopt(v4.SOL_PACKET,23,1) # PACKET_IGNORE_OUTGOING
            mon.setsockopt(socket.SOL_SOCKET,33,8*1024*1024) # SO_RCVBUFFORCE
            relay=Relay()
            st.callback(relay.close)
            a=MacProbe(ap[0],node) if mac else v4.Adapter(ap[0],"server",left,"packet","--bind",L+":"+str(PORT),"--allow-source",LP)
            st.callback(a.close)
            if mac:
                feature("mvt0","macvtap-after-open")
                feature("lhost","left-host-after-open")
                feature("lower0","left-lower-after-open")
            b=v4.Adapter(ap[1],"client",right,"packet","--bind",R+":0","--peer",RP+":19002")
            st.callback(b.close)
            b.ready((RP,19002)); a.ready((LP,19002))
            for i in (0,1):
                with lab.inside(ep[i]):
                    Path("/proc/sys/net/ipv6/conf/end0/accept_ra").write_text("0\n")
                    Path("/proc/sys/net/ipv6/conf/end0/disable_ipv6").write_text("0\n")
                    lab.ip("addr","add",V4[i]+"/24","dev","end0")
                    lab.ip("-6","addr","add",V6[i]+"/64","dev","end0","nodad")
                    for remote in (V4[1-i],V6[1-i]):
                        lab.ip("neigh","replace",remote,"lladdr",(mr,ml)[i],"nud","permanent","dev","end0")
            time.sleep(.2)
            raw_matrix(ep,(ml,mr),relay)
            collect(mon) # native phase uses distinct observation
            mon.getsockopt(v4.SOL_PACKET,6,8)
            ok,large,partial=native_matrix(ep,relay,mon)
            fragment_matrix(ep,(ml,mr),relay)
            sa=a.stop(); sb=b.stop()
            event("SUMMARIES",left=sa,right=sb)
            for s in (sa,sb):
                assert s["invalid"]==0 and s["unready_drop"]==0,s
            for s in (sb,) if mac else (sa,sb):
                assert s["l2_kernel_rx_drops"]==0,s
            assert all(sb[k]==0 for k in v3.DROPS),sb
            if not mac and ok:
                assert all(sa[k]==0 for k in v3.DROPS),sa
            if mac:
                # Actual superframe or incomplete checksum must reach the lower veth;
                # proving normalization, not merely a lucky all-complete input corpus.
                assert ok and large>0 and partial>0,(ok,large,partial)
            if PROFILE in ("both-all","declarative"):
                assert ok and large==partial==0,(ok,large,partial)
            if not ok and not mac:
                # Not an infrastructure SKIP: at least one real candidate rejection and observed offload.
                assert large+partial>0 and sum(sa[k] for k in v3.DROPS)>0,(sa,large,partial)
            event("PROFILE_VERDICT",cycle=cycle,host_ifindex=host_index,
                  admitted=ok,oversized_ingress=large,partial_ingress=partial,
                  disposition="QUALIFIED" if ok else "OBSERVED_NOT_QUALIFIED")
        finally:
            # st first closes users / sockets / keepers; outer main deletes all lab links below.
            if node is not None:
                node.unlink()
    return host_index

def cleanup():
    for d in ("mvt0","lhost","rhost","lep","rep","lbr","rbr","lut","rut"):
        names={x["ifname"] for x in lab.links()}
        if d in names:
            lab.ip("link","del",d)
    assert [x["ifname"] for x in lab.links()]==["lo"],lab.links()

def main():
    global BIN,PROFILE,STAGE
    BIN,parent,want,PROFILE,STAGE=sys.argv[1:]
    v4.BIN=v3.BIN=BIN
    v4.CASE=v3.CASE=PROFILE
    assert os.geteuid()==0 and lab.nsid()!=parent and [x["ifname"] for x in lab.links()]==["lo"]
    assert hashlib.sha256(Path(BIN).read_bytes()).hexdigest()==want
    disable_ipv6()
    signal.signal(signal.SIGTERM,lab.interrupted)
    signal.signal(signal.SIGINT,lab.interrupted)
    event("START",sha256=want,ns=lab.nsid(),kernel=os.uname().release)
    indexes=[]
    for cycle in range(1,3 if PROFILE=="declarative" else 2):
        try:
            indexes.append(trial(cycle))
        finally:
            cleanup()
    if PROFILE=="declarative":
        assert len(set(indexes))==2,indexes
        event("DECLARATION_RECREATION",ifindexes=indexes)
    event("PASS",cleanup=True,cycles=len(indexes))

if __name__=="__main__":
    main()
