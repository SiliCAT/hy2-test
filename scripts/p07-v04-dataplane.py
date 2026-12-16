#!/usr/bin/env python3
"""V04: real AF_PACKET candidate; separate raw/wire and kernel-flow evidence."""
import collections
import contextlib
import errno
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import time

spec = importlib.util.spec_from_file_location("v03", Path(__file__).with_name("p07-v03-interop.py"))
v3 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v3)
lab, USER = v3.lab, v3.USER
DROPS = v3.DROPS
BIN = CASE = None
SOL_PACKET, AUXDATA = 263, 8
CSUMNOTREADY, VLAN_VALID, GSO_TCP = 8, 16, 256
ETH_ALL = 3
HELLO, ACK = lab.HELLO, lab.ACK
SRC = bytes.fromhex("024454510001")
DST = bytes.fromhex("024454510002")

def event(name, **kw):
    print(json.dumps(dict(event=name, case=CASE, **kw), sort_keys=True), flush=True)

class Adapter(lab.Adapter):
    def __init__(self, pid, role, index, backend, *args, mtu=1500):
        self.role, self.pid, self.index, self.backend = role, pid, index, backend
        self.log = tempfile.TemporaryFile()
        self.bind = None
        cap = "-all,+net_raw" if backend == "packet" else "-all"
        dev, opt = ("l2uplink0", "--interface") if backend == "packet" else ("tap0", "--tap")
        try:
            with lab.inside(pid):
                self.proc = subprocess.Popen(
                    ["setpriv", "--reuid", str(USER.pw_uid), "--regid", str(USER.pw_gid),
                     "--clear-groups", "--bounding-set="+cap, "--inh-caps="+cap,
                     "--ambient-caps="+cap, "--no-new-privs", BIN, role, opt, dev, *args],
                    stdout=self.log, stderr=subprocess.STDOUT)
            a = self.wait("PACKET_ATTACHED" if backend == "packet" else "TAP_ATTACHED")
            assert a["ifindex"] == index
            if backend == "tap":
                assert set(a) == {"event", "role", "tap", "ifindex", "bind"} and a["tap"] == dev
            else:
                assert a["interface"] == dev and a["mtu"] == mtu
                assert a["promiscuous"] and a["capabilities_dropped"] and a["no_new_privs"]
                with lab.inside(pid):
                    assert lab.link(dev)["promiscuity"] == 1
            self.bind = tuple(a["bind"])
            assert os.path.samefile(f"/proc/{self.proc.pid}/exe", BIN)
            assert os.readlink(f"/proc/{self.proc.pid}/ns/net") == os.readlink(f"/proc/{pid}/ns/net")
            status = dict(r.split(":", 1) for r in Path(f"/proc/{self.proc.pid}/status").read_text().splitlines() if ":" in r)
            assert all(int(x) == USER.pw_uid for x in status["Uid"].split())
            assert all(int(x) == USER.pw_gid for x in status["Gid"].split())
            assert all(int(status[k], 16) == 0 for k in ("CapInh", "CapPrm", "CapEff", "CapAmb"))
            assert int(status["CapBnd"], 16) == (1 << 13 if backend == "packet" else 0)
            assert status["NoNewPrivs"].strip() == "1"
            event("ATTACHED", role=role, backend=backend, detail=a,
                  caps={k: status[k].strip() for k in ("CapInh","CapPrm","CapEff","CapAmb","CapBnd","NoNewPrivs")})
        except BaseException:
            self.close()
            raise

    def finish(self, tx, rx, tb, rb, invalid=0, **drops):
        s = self.stop()
        assert (s["tx_frames"], s["rx_frames"], s["tx_bytes"], s["rx_bytes"]) == (tx, rx, tb, rb), s
        assert s["invalid"] == invalid and s["unready_drop"] == s["peer_changes"] == 0, s
        assert s["hello"] >= 1 and s["ack"] >= 1, s
        assert all(s[k] == drops.get(k, 0) for k in DROPS), (s, drops)
        assert s["l2_kernel_rx_packets"] is not None and s["l2_kernel_rx_drops"] == 0, s
        v3.idle(self.pid, self.index, self.backend)
        with lab.udp(self.pid, *self.bind):
            pass
        event("SUMMARY_VERIFIED", role=self.role, summary=s)
        return s

def offloads(dev, state):
    subprocess.run(["ethtool", "-K", dev, "tx", state, "tso", "off", "gso", "off", "gro", "off"], check=True)
    features = subprocess.check_output(["ethtool", "-k", dev], text=True)
    event("FEATURES", dev=dev, state=state, features=features)
    assert "tx-checksumming: "+state in features, features
    for f in ("tcp-segmentation-offload", "generic-segmentation-offload", "generic-receive-offload"):
        assert f+": off" in features, features

def setup_single(pid, mtu):
    with lab.inside(pid):
        for k in ("all", "default"):
            Path(f"/proc/sys/net/ipv6/conf/{k}/disable_ipv6").write_text("1\n")
        lab.ip("link", "set", "lo", "up")
        lab.ip("link", "add", "l2uplink0", "type", "veth", "peer", "name", "end0")
        # Peer deliberately remains 2000 to distinguish kernel ingress from candidate rejection.
        for d, m in (("l2uplink0", mtu), ("end0", 2000)):
            lab.ip("link", "set", d, "mtu", str(m), "addrgenmode", "none", "up")
            offloads(d, "off")
        assert not lab.ip("-4", "route", "show", "default")
        link = lab.link("l2uplink0")
        assert link["promiscuity"] == 0 and link["mtu"] == mtu
        event("TOPOLOGY", links=lab.links(), ns=lab.nsid())
        return link["ifindex"]

def raw(pid, dev, promisc=False):
    with lab.inside(pid):
        s = socket.socket(socket.AF_PACKET, socket.SOCK_RAW, 0)
        try:
            s.setsockopt(SOL_PACKET, AUXDATA, 1)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 2**20)
            s.bind((dev, ETH_ALL))
            if promisc:
                s.setsockopt(SOL_PACKET, 1, struct.pack("=iHH8s", socket.if_nametoindex(dev), 1, 0, b""))
            return s
        except BaseException:
            s.close()
            raise

def observe(s, pred=lambda b: True, seconds=.25, outgoing=False):
    deadline = time.monotonic()+seconds
    rows = []
    while time.monotonic() < deadline:
        s.settimeout(max(.001, deadline-time.monotonic()))
        try:
            data, anc, flags, addr = s.recvmsg(65535, socket.CMSG_SPACE(20))
        except TimeoutError:
            break
        if (addr[2] == socket.PACKET_OUTGOING) != outgoing or not pred(data):
            continue
        aux = [struct.unpack("=IIIHHHH", b[:20]) for l,t,b in anc if l==SOL_PACKET and t==AUXDATA and len(b)==20]
        assert len(aux)==1 and not flags & (socket.MSG_TRUNC|socket.MSG_CTRUNC), (aux, flags)
        assert aux[0][1:3] == (len(data), len(data)), (aux, len(data))
        rows.append((data, addr[2], aux[0]))
    return rows

def info(r):
    b, kind, aux = r
    return dict(bytes=len(b), sha256=hashlib.sha256(b).hexdigest(), pkttype=kind, aux=list(aux))

def frame(n, token, dst=b"\xff"*6, eth=b"\x88\xb5"):
    return dst+SRC+eth+hashlib.shake_256(str(token).encode()).digest(n-14)

def exact_udp(s, data, target):
    got = lab.receive(s, lambda b,a: True, 2)
    assert got == (data,target), (len(data), got)
    assert lab.receive(s, lambda b,a: True, .10) is None

def keep(peer, server):
    lab.control(peer, HELLO, server.bind, ACK)

def boundary(pid, mtu):
    index = setup_single(pid, mtu)
    with contextlib.ExitStack() as st:
        peer = st.enter_context(lab.udp(pid, "127.0.0.1"))
        end = st.enter_context(raw(pid, "end0", True))
        mon = st.enter_context(raw(pid, "l2uplink0"))
        a = Adapter(pid,"server",index,"packet","--bind","127.0.0.2:19003","--allow-source","127.0.0.1",mtu=mtu)
        st.callback(a.close)
        keep(peer,a)
        a.ready(peer.getsockname())
        valid = [frame(n,i) for i,n in enumerate(dict.fromkeys((14,42,60,64,1364,mtu+14)))]
        # Distinct boundary lengths; 1364 is also the maximum at MTU1350.
        with lab.inside(pid):
            mac = bytes.fromhex(lab.link("l2uplink0")["address"].replace(":",""))
        valid += [frame(64,20,mac),frame(64,21,DST),frame(64,22,bytes.fromhex("01005e010203")),
                  frame(64,23,bytes.fromhex("0180c2000000"),b"\x00\x32"),
                  frame(64,24,bytes.fromhex("0180c200000e"),b"\x88\xcc")]
        for i,b in enumerate(valid):
            assert end.send(b)==len(b)
            exact_udp(peer,b,a.bind)
            r=observe(mon,lambda x:x==b,.12)
            assert len(r)==1, (i,r)
            assert not r[0][2][0] & (CSUMNOTREADY|VLAN_VALID|GSO_TCP), r
            kind = 1 if b[:6]==b"\xff"*6 else (0 if b[:6]==mac else (2 if b[0]&1 else 3))
            assert r[0][1]==kind, (i,r)
            event("EXACT", direction="L2_TO_UDP", **info(r[0]))
            assert peer.sendto(b,a.bind)==len(b)
            r=observe(end,lambda x:x==b,.25)
            assert len(r)==1, (i,r)
            assert lab.receive(peer,lambda b,a:True,.10) is None, "self echo"
            event("EXACT",direction="UDP_TO_L2",**info(r[0]))
        keep(peer,a)
        invalid = [b"",HELLO[:-1],ACK,HELLO+b"x",b"x"*13,b"x"*1515,b"x"*65507]
        for b in invalid:
            assert peer.sendto(b,a.bind)==len(b)
            assert not observe(end,seconds=.15), ("invalid UDP reached L2",len(b))
            assert lab.receive(peer,lambda b,a:True,.10) is None
            event("REJECT",origin="UDP",kind="invalid",bytes=len(b))
        drops=collections.Counter()
        for tag in (b"\x81\x00",b"\x88\xa8"):
            b=frame(64,29,eth=tag)[:14]+b"\x00\x07\x88\xb5"+frame(64,29)[14:]
            assert peer.sendto(b,a.bind)==len(b)
            assert not observe(end,seconds=.15)
            drops["l2_vlan_drop"]+=1
            assert end.send(b)==len(b)
            r=observe(mon,seconds=.25)
            assert len(r)==1, ("tagged ingress not observed",r)
            assert r[0][2][0]&VLAN_VALID or r[0][0][12:14] in (b"\x81\x00",b"\x88\xa8"), r
            assert lab.receive(peer,lambda b,a:True,.15) is None
            drops["l2_vlan_drop"]+=1
            event("REJECT",origin="BOTH",kind="VLAN",tag=tag.hex(),observed=info(r[0]))
        if mtu<1500:
            b=frame(mtu+15,33)
            peer.sendto(b,a.bind)
            assert not observe(end,seconds=.15)
            drops["l2_oversize_drop"]+=1
            event("REJECT",origin="UDP",kind="mtu",bytes=len(b))
        for n in dict.fromkeys((mtu+15,mtu+18,1515,1516,1518,1600)):
            b=frame(n,34+n)
            try:
                assert end.send(b)==len(b)
            except OSError as exc:
                assert exc.errno in (errno.EMSGSIZE,errno.EINVAL,errno.ENOBUFS), exc
                assert not observe(mon,lambda x:x==b,.25), ("send failed but reached L2",n)
                assert lab.receive(peer,lambda b,a:True,.15) is None
                event("KERNEL_REJECT",origin="L2",bytes=n,errno=exc.errno)
                continue
            r=observe(mon,lambda x:x==b,.25)
            assert len(r)<=1
            assert lab.receive(peer,lambda b,a:True,.15) is None
            if r:
                k="l2_truncated_drop" if n>1515 else "l2_oversize_drop"
                drops[k]+=1
                event("REJECT",origin="L2",kind=k,observed=info(r[0]))
            else:
                event("KERNEL_NOT_DELIVERED",origin="L2",bytes=n)
        # Short Ethernet submission is separately attempted, not counted as Adapter invalid
        # unless it actually reaches the independent L2 monitor.
        b=frame(14,40)[:13]
        try:
            end.send(b)
        except OSError as exc:
            assert exc.errno in (errno.EINVAL,errno.EMSGSIZE,errno.ENOBUFS), exc
            assert not observe(mon,seconds=.25)
            assert lab.receive(peer,lambda b,a:True,.15) is None
            event("KERNEL_REJECT",origin="L2",bytes=13,errno=exc.errno)
        else:
            r=observe(mon,seconds=.25)
            assert lab.receive(peer,lambda b,a:True,.15) is None
            # AF_PACKET may not call packet_recv at all for a short header.
            assert not r, ("unexpected kernel delivery of short frame",r)
            event("KERNEL_NOT_DELIVERED",origin="L2",bytes=13)
        # Positive sentinel after all negatives, proving live data path.
        b=frame(64,41)
        end.send(b)
        exact_udp(peer,b,a.bind)
        assert len(observe(mon,lambda x:x==b,.12))==1
        event("EXACT",direction="L2_TO_UDP",bytes=len(b),sha256=hashlib.sha256(b).hexdigest(),sentinel=True)
        keep(peer,a)
        a.finish(len(valid)+1,len(valid),sum(map(len,valid))+64,sum(map(len,valid)),len(invalid),**drops)
        event("BOUNDARY_VERDICT",mtu=mtu,valid_per_direction=len(valid),expected_drops=dict(drops))

def csum(data):
    data += b"\0" if len(data)%2 else b""
    v=sum(struct.unpack("!%dH"%(len(data)//2),data))
    while v>>16:
        v=(v&65535)+(v>>16)
    return v==65535

def parse_ip(b):
    et=b[12:14]
    if et==b"\x08\x00":
        h=(b[14]&15)*4
        total=int.from_bytes(b[16:18],"big")
        assert len(b)==14+total and csum(b[14:14+h]), ("IPv4",len(b),total)
        proto=b[23]
        payload=b[14+h:]
        pseudo=b[26:34]+bytes((0,proto))+struct.pack("!H",len(payload))
        return 4,proto,payload,csum(pseudo+payload) if proto in (6,17) else csum(payload)
    assert et==b"\x86\xdd" and len(b)==54+int.from_bytes(b[18:20],"big"), ("IPv6",len(b))
    proto=b[20]
    payload=b[54:]
    pseudo=b[22:54]+struct.pack("!I",len(payload))+b"\0\0\0"+bytes([proto])
    return 6,proto,payload,csum(pseudo+payload)

def native_socket(pid, family, kind, host, port=0):
    with lab.inside(pid):
        s=socket.socket(family,kind)
        try:
            s.settimeout(3)
            s.bind((host,port))
            return s
        except BaseException:
            s.close()
            raise

def offload_case(pid):
    index=setup_single(pid,1500)
    with lab.inside(pid):
        lab.ip("link","set","end0","mtu","1500")
        lab.ip("addr","add","198.18.0.1/24","dev","end0")
        lab.ip("neigh","replace","198.18.0.2","lladdr",":".join(f"{x:02x}" for x in DST),"nud","permanent","dev","end0")
    with contextlib.ExitStack() as st:
        peer=st.enter_context(lab.udp(pid,"127.0.0.1"))
        mon=st.enter_context(raw(pid,"l2uplink0"))
        a=Adapter(pid,"server",index,"packet","--bind","127.0.0.2:19003","--allow-source","127.0.0.1")
        st.callback(a.close)
        keep(peer,a)
        a.ready(peer.getsockname())
        accepted=[]
        rejected=0
        for state in ("on","off"):
            with lab.inside(pid):
                offloads("end0",state)
            for proto in (17,6):
                with native_socket(pid,socket.AF_INET,socket.SOCK_DGRAM if proto==17 else socket.SOCK_STREAM,"198.18.0.1") as s:
                    port=23000+proto
                    payload=hashlib.shake_256(bytes([proto])).digest(1472)
                    if proto==17:
                        assert s.sendto(payload,("198.18.0.2",port))==1472
                    else:
                        s.setblocking(False)
                        assert s.connect_ex(("198.18.0.2",port)) in (errno.EINPROGRESS,errno.EWOULDBLOCK)
                    rows=observe(mon,lambda b:b[:6]==DST and b[12:14]==b"\x08\x00",.20)
                    assert len(rows)==1, (state,proto,rows)
                    r=rows[0]
                    b=r[0]
                    version,p,pay,valid=parse_ip(b)
                    assert version==4 and p==proto and struct.unpack_from("!HH",pay)==(s.getsockname()[1],port)
                    if proto==17:
                        assert len(b)==1514 and pay[8:]==payload
                    else:
                        assert pay[13]&2
                    pending=bool(r[2][0]&CSUMNOTREADY)
                    event("CHECKSUM",phase=state,proto=proto,pending=pending,valid=valid,**info(r))
                    if state=="on":
                        # Confirm actual metadata; no fabricated CSUMNOTREADY bit.
                        assert pending, ("kernel did not present offload metadata",r)
                        assert lab.receive(peer,lambda b,a:True,.15) is None
                        rejected+=1
                    else:
                        assert not r[2][0]&(CSUMNOTREADY|GSO_TCP|VLAN_VALID) and valid
                        exact_udp(peer,b,a.bind)
                        accepted.append(b)
                keep(peer,a)
        a.finish(len(accepted),0,sum(map(len,accepted)),0,l2_checksum_drop=rejected)
        event("OFFLOAD_VERDICT",accepted=len(accepted),checksum_drops=rejected)

def address_pair(cp,sp):
    conf=[]
    for p,v4,v6 in ((cp,"198.18.1.1","fd42:7::1"),(sp,"198.18.1.2","fd42:7::2")):
        with lab.inside(p):
            lab.ip("link","set","end0","multicast","off")
            Path("/proc/sys/net/ipv6/conf/end0/accept_ra").write_text("0\n")
            Path("/proc/sys/net/ipv6/conf/end0/disable_ipv6").write_text("0\n")
            lab.ip("addr","add",v4+"/24","dev","end0")
            lab.ip("-6","addr","add",v6+"/64","dev","end0","nodad")
            conf.append((p,v4,v6,lab.link("end0")["address"]))
    for here,remote in (conf,conf[::-1]):
        with lab.inside(here[0]):
            for addr in remote[1:3]:
                lab.ip("neigh","replace",addr,"lladdr",remote[3],"nud","permanent","dev","end0")
    return conf

def recvn(s,n):
    out=b""
    while len(out)<n:
        b=s.recv(n-len(out))
        assert b,"premature EOF"
        out+=b
    return out

def pair_case():
    with lab.keeper() as cp, lab.keeper() as sp:
        lab.ip("link","add","dtq-c","type","veth","peer","name","dtq-s")
        lab.ip("link","set","dtq-c","netns",str(cp))
        lab.ip("link","set","dtq-s","netns",str(sp))
        ci=v3.setup(cp,"dtq-c",lab.C,lab.BAD_C,"packet")
        si=v3.setup(sp,"dtq-s",lab.S,lab.BAD_S,"packet")
        conf=address_pair(cp,sp)
        # No kernel neighbour discovery traffic from the test endpoints after static setup.
        time.sleep(1.5)
        with contextlib.ExitStack() as st:
            cr=st.enter_context(raw(cp,"end0"))
            sr=st.enter_context(raw(sp,"end0"))
            a=Adapter(sp,"server",si,"packet","--bind",f"{lab.S}:{lab.PORT}","--allow-source",lab.C)
            st.callback(a.close)
            c=Adapter(cp,"client",ci,"packet","--bind",f"{lab.C}:{lab.PORT}","--peer",f"{lab.S}:{lab.PORT}")
            st.callback(c.close)
            c.ready(a.bind)
            a.ready(c.bind)
            for family,idx,n in ((socket.AF_INET,1,1472),(socket.AF_INET6,2,1452)):
                ch,sh=conf[0][idx],conf[1][idx]
                with native_socket(cp,family,socket.SOCK_DGRAM,ch) as u, native_socket(sp,family,socket.SOCK_DGRAM,sh) as v:
                    for x,y in ((u,v),(v,u)):
                        payload=hashlib.shake_256(repr(x.getsockname()).encode()).digest(n)
                        assert x.sendto(payload,y.getsockname())==n
                        got,src=y.recvfrom(n+1)
                        assert got==payload and src==x.getsockname()
                        event("UDP_APPLICATION",family=family,bytes=n,sha256=hashlib.sha256(got).hexdigest())
                with native_socket(cp,family,socket.SOCK_STREAM,ch) as x, native_socket(sp,family,socket.SOCK_STREAM,sh) as listen:
                    listen.listen(1)
                    x.connect(listen.getsockname())
                    with listen.accept()[0] as y:
                        y.settimeout(3)
                        for t,r in ((x,y),(y,x)):
                            data=hashlib.shake_256(repr(t.getsockname()).encode()).digest(2200)
                            t.sendall(data)
                            assert recvn(r,len(data))==data
                            event("TCP_APPLICATION",family=family,bytes=len(data),sha256=hashlib.sha256(data).hexdigest())
                # Full-width ICMP probe, IPv4 DF and IPv6 no fragmentation.
                with lab.inside(cp):
                    cmd=["ping","-4" if idx==1 else "-6","-M","do","-c","1","-W","2","-s",str(n),sh]
                    event("PING",family=family,output=subprocess.check_output(cmd,text=True))
            time.sleep(.3)
            # Drain captures once, retaining both directions. observe() filters one direction
            # so use the combined reader here.
            captures=[]
            for sock in (cr,sr):
                rows=[]
                sock.settimeout(.25)
                while True:
                    try:
                        b,anc,flags,addr=sock.recvmsg(65535,socket.CMSG_SPACE(20))
                    except TimeoutError:
                        break
                    aux=[struct.unpack("=IIIHHHH",r[:20]) for l,t,r in anc if l==SOL_PACKET and t==AUXDATA and len(r)==20]
                    assert len(aux)==1 and not flags&(socket.MSG_TRUNC|socket.MSG_CTRUNC), (aux,flags)
                    assert aux[0][1:3]==(len(b),len(b)), (aux,len(b))
                    assert not aux[0][0]&(CSUMNOTREADY|GSO_TCP|VLAN_VALID), aux
                    rows.append((b,addr[2],aux[0]))
                captures.append(rows)
            counts=[]
            for i,(src,dst) in enumerate(((captures[0],captures[1]),(captures[1],captures[0]))):
                tx=[b for b,k,aux in src if k==socket.PACKET_OUTGOING]
                rx=[b for b,k,aux in dst if k!=socket.PACKET_OUTGOING]
                assert tx and collections.Counter(tx)==collections.Counter(rx), (i,len(tx),len(rx))
                full=set()
                protos=set()
                for b in tx:
                    version,proto,payload,valid=parse_ip(b)
                    assert valid, (version,proto,b.hex())
                    protos.add((version,proto))
                    if len(b)==1514:
                        full.add((version,proto))
                    event("WIRE_EXACT",direction=i,version=version,proto=proto,bytes=len(b),sha256=hashlib.sha256(b).hexdigest(),checksum_valid=valid)
                assert {(4,6),(4,17),(4,1),(6,6),(6,17),(6,58)}<=protos,protos
                assert {(4,17),(4,1),(6,17),(6,58)}<=full,full
                counts.append((len(tx),sum(map(len,tx))))
            ct,stx=counts
            c.finish(ct[0],stx[0],ct[1],stx[1])
            a.finish(stx[0],ct[0],stx[1],ct[1])
            event("PAIR_VERDICT",client=ct,server=stx)
        for pid in (cp,sp):
            with lab.inside(pid):
                lab.ip("link","del","l2uplink0")
                assert {x["ifname"] for x in lab.links()}=={"lo","udp0"}

def main():
    global BIN,CASE
    BIN,parent,expected,CASE=sys.argv[1:]
    v3.BIN,v3.CASE=BIN,CASE
    assert os.geteuid()==0 and lab.nsid()!=parent and [x["ifname"] for x in lab.links()]==["lo"]
    assert hashlib.sha256(Path(BIN).read_bytes()).hexdigest()==expected
    outer=lab.nsid()
    signal.signal(signal.SIGTERM,lab.interrupted)
    signal.signal(signal.SIGINT,lab.interrupted)
    event("START",sha256=expected)
    if CASE=="V04.04":
        pair_case()
    else:
        with lab.keeper() as pid:
            if CASE=="V04.01":
                boundary(pid,1500)
            elif CASE=="V04.02":
                boundary(pid,1350)
            elif CASE=="V04.03":
                offload_case(pid)
            else:
                raise ValueError(CASE)
            with lab.inside(pid):
                lab.ip("link","del","l2uplink0")
                assert [x["ifname"] for x in lab.links()]==["lo"]
    assert lab.nsid()==outer and [x["ifname"] for x in lab.links()]==["lo"]
    event("PASS",cleanup=True)

if __name__=="__main__":
    main()
