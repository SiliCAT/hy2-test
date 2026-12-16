#!/usr/bin/env python3
"""V04.05–07: actual GSO, link replacement, cumulative AF_PACKET statistics.

Uses the accepted V04 helpers and exact native candidate; no mocked AUXDATA,
no production link, no modifications to candidate implementation.
"""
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
import time

spec = importlib.util.spec_from_file_location("v04", Path(__file__).with_name("p07-v04-dataplane.py"))
v4 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v4)
lab = v4.lab
CASE = BIN = None
SOL_PACKET, PACKET_STATISTICS, PACKET_IGNORE_OUTGOING = 263, 6, 23
SO_RCVBUFFORCE = 33
PARTIAL, GSO = v4.CSUMNOTREADY, v4.GSO_TCP

def event(name, **kw):
    print(json.dumps(dict(event=name, case=CASE, **kw), sort_keys=True), flush=True)

def start(pid, index, st):
    a = v4.Adapter(pid, "server", index, "packet", "--bind", "127.0.0.2:19003",
                   "--allow-source", "127.0.0.1")
    st.callback(a.close)
    return a

def ready(a, peer):
    v4.keep(peer, a)
    a.ready(peer.getsockname())

def mac(dev):
    return lab.link(dev)["address"]

def udp_drain(peer, a, seconds=.25):
    end = time.monotonic()+seconds
    out, acks = [], 0
    while time.monotonic()<end:
        peer.settimeout(max(.001, end-time.monotonic()))
        try:
            b, addr = peer.recvfrom(65535)
        except TimeoutError:
            break
        assert addr==a.bind, (addr,a.bind)
        if b==v4.ACK:
            acks+=1
        else:
            out.append(b)
    return out, acks

def counts(bodies):
    return len(bodies),sum(map(len,bodies))

def digest(bodies):
    return hashlib.sha256(b"".join(sorted(hashlib.sha256(b).digest() for b in bodies))).hexdigest()

def monitor(pid, dev, promisc=False):
    s=v4.raw(pid,dev,promisc)
    try:
        s.setsockopt(SOL_PACKET,PACKET_IGNORE_OUTGOING,1)
        s.setsockopt(socket.SOL_SOCKET,SO_RCVBUFFORCE,32*1024*1024)
        assert s.getsockopt(socket.SOL_SOCKET,socket.SO_RCVBUF)>=32*1024*1024
        return s
    except BaseException:
        s.close()
        raise

def monitor_stats(s, expected):
    packets,drops=struct.unpack("=II",s.getsockopt(SOL_PACKET,PACKET_STATISTICS,8))
    assert packets==expected and drops==0, (packets,drops,expected)
    return packets,drops

def observed(s, seconds=.25):
    return v4.observe(s,seconds=seconds)

def packet_classify(row, header_flag):
    b,_,aux=row
    if len(b)>1515:
        return "l2_truncated_drop"
    if aux[0]&PARTIAL:
        return "l2_checksum_drop"
    if aux[0]&GSO:
        # If the frozen candidate was compiled without this UAPI define,
        # any otherwise-admissible GSO observation is an explicit failure.
        assert header_flag, ("GSO-only path not compiled",v4.info(row))
        return "l2_gso_drop"
    assert not aux[0]&v4.VLAN_VALID and len(b)<=1514, v4.info(row)
    return "accepted"

def gso_phase(mon, peer, a, phase, header_flag):
    rows=observed(mon,.35)
    received,acks=udp_drain(peer,a,.2)
    assert acks==0
    expect, drops = [], collections.Counter()
    gso_count, large, partial = 0,0,0
    for r in rows:
        b,_,aux=r
        assert b[12:14]==b"\x08\x00" and b[23]==6, v4.info(r)
        k=packet_classify(r, header_flag)
        gso_count+=bool(aux[0]&GSO)
        large+=len(b)>1515
        partial+=bool(aux[0]&PARTIAL)
        if k=="accepted":
            assert v4.parse_ip(b)[3], v4.info(r)
            expect.append(b)
        else:
            drops[k]+=1
        event("GSO_CAPTURE",phase=phase,decision=k,gso_flag=bool(aux[0]&GSO),
              checksum_not_ready=bool(aux[0]&PARTIAL),**v4.info(r))
    assert collections.Counter(expect)==collections.Counter(received), (phase,len(expect),len(received))
    monitor_stats(mon,len(rows))
    event("GSO_PHASE",phase=phase,observed=len(rows),accepted=len(expect),bytes=sum(map(len,expect)),
          gso_metadata=gso_count,oversized=large,checksum_pending=partial,drops=dict(drops))
    return rows,expect,drops,gso_count,large

def gso_case(sp,cp):
    # A real local TCP sink on the Adapter namespace's lo address ACKs
    # the source kernel's TCP stream. The dedicated AF_PACKET port itself
    # stays unnumbered; no remote TCP packet is fabricated by the fixture.
    index=v4.setup_single(sp,1500)
    with lab.inside(sp):
        lab.ip("link","set","end0","mtu","1500")
        smac=mac("l2uplink0")
        cmac=mac("end0")
        lab.ip("link","set","end0","netns",str(cp))
        lab.ip("addr","add","198.18.2.2/32","dev","lo")
        lab.ip("route","add","198.18.2.1/32","dev","l2uplink0","src","198.18.2.2")
        lab.ip("neigh","replace","198.18.2.1","lladdr",cmac,"nud","permanent","dev","l2uplink0")
        assert not json.loads(lab.ip("-j","addr","show","dev","l2uplink0"))[0]["addr_info"]
    with lab.inside(cp):
        for k in ("all","default"):
            Path(f"/proc/sys/net/ipv6/conf/{k}/disable_ipv6").write_text("1\n")
        lab.ip("link","set","lo","up")
        lab.ip("link","set","end0","addrgenmode","none","up")
        v4.offloads("end0","off")
        lab.ip("addr","add","198.18.2.1/24","dev","end0")
        lab.ip("neigh","replace","198.18.2.2","lladdr",smac,"nud","permanent","dev","end0")
    macros=subprocess.check_output(["gcc","-dM","-E","-include","linux/if_packet.h","-"],
                                   input="",text=True)
    header_flag=any(x.startswith("#define TP_STATUS_GSO_TCP ") for x in macros.splitlines())
    event("GSO_HEADER",defined=header_flag,macro=[x for x in macros.splitlines() if "TP_STATUS_GSO_TCP" in x])
    with contextlib.ExitStack() as st:
        peer=st.enter_context(lab.udp(sp,"127.0.0.1"))
        mon=st.enter_context(monitor(sp,"l2uplink0"))
        peer.setsockopt(socket.SOL_SOCKET,SO_RCVBUFFORCE,8*1024*1024)
        a=start(sp,index,st)
        ready(a,peer)
        # Native local outgoing traffic, separate from adapter output.
        with v4.raw(sp,"l2uplink0") as local, v4.raw(cp,"end0",True) as remote:
            own=v4.frame(64,"local-outgoing")
            local.send(own)
            seen=v4.observe(remote,lambda x:x==own,.25)
            assert len(seen)==1,seen
            assert lab.receive(peer,lambda b,a:True,.1) is None
            assert not observed(mon,.1)
            monitor_stats(mon,0)
            event("OUTGOING_FILTER",mode="kernel",sha256=hashlib.sha256(own).hexdigest(),
                  remote_copies=len(seen),udp_copies=0)
        listener=st.enter_context(v4.native_socket(sp,socket.AF_INET,socket.SOCK_STREAM,"198.18.2.2"))
        listener.listen(1)
        x=st.enter_context(v4.native_socket(cp,socket.AF_INET,socket.SOCK_STREAM,"198.18.2.1"))
        x.connect(listener.getsockname())
        y=st.enter_context(listener.accept()[0])
        y.settimeout(3)
        all_rows,all_accepted,drops=[],[],collections.Counter()
        phases=[]
        def phase(name,payload):
            x.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
            x.setsockopt(socket.IPPROTO_TCP,socket.TCP_CORK,1)
            x.sendall(payload)
            x.setsockopt(socket.IPPROTO_TCP,socket.TCP_CORK,0)
            assert v4.recvn(y,len(payload))==payload
            rows,accepted,d,ng,nl=gso_phase(mon,peer,a,name,header_flag)
            all_rows.extend(rows)
            all_accepted.extend(accepted)
            drops.update(d)
            phases.append((ng,nl,sum(d.values())))
            event("TCP_SINK",phase=name,bytes=len(payload),sha256=hashlib.sha256(payload).hexdigest())
        phase("off-before",hashlib.shake_256(b"before").digest(12000))
        assert phases[-1]==(0,0,0)
        with lab.inside(cp):
            subprocess.run(["ethtool","-K","end0","tx","on","tso","on","gso","on","gro","off"],check=True)
            f=subprocess.check_output(["ethtool","-k","end0"],text=True)
            assert all(k+": on" in f for k in ("tx-checksumming","tcp-segmentation-offload","generic-segmentation-offload")),f
            event("GSO_FEATURES",features=f)
        phase("on",hashlib.shake_256(b"large").digest(32768))
        ng,nl,nd=phases[-1]
        assert nl>0 and nd>0, ("no actual large TCP superframe observed",phases[-1])
        # GSO may be hidden by older compile-time UAPI; still prove the
        # actual oversized TCP skb was rejected and record metadata separately.
        with lab.inside(cp):
            v4.offloads("end0","off")
        phase("off-after",hashlib.shake_256(b"after").digest(12000))
        assert phases[-1]==(0,0,0)
        # Close TCP while capture and adapter still running, count FIN/ACK.
        x.shutdown(socket.SHUT_WR)
        assert y.recv(1)==b""
        y.shutdown(socket.SHUT_WR)
        assert x.recv(1)==b""
        rows,accepted,d,g,l=gso_phase(mon,peer,a,"close",header_flag)
        all_rows.extend(rows); all_accepted.extend(accepted); drops.update(d)
        assert not d and not g and not l
        v4.keep(peer,a)
        summary=a.finish(len(all_accepted),0,sum(map(len,all_accepted)),0,**drops)
        assert summary["l2_kernel_rx_packets"]==len(all_rows),summary
        # Actual outgoing independent local TCP stack demonstrated; the
        # capture and accepted counts are ingress-only.
        assert summary["l2_outgoing_drop"]==0,summary
        event("GSO_VERDICT",header_defined=header_flag,metadata_seen=ng,superframes=nl,
              dedicated_gso_drops=drops["l2_gso_drop"],drops=dict(drops),
              accepted=len(all_accepted),observed=len(all_rows),sha256=digest(all_accepted))
    with lab.inside(sp):
        lab.ip("link","del","l2uplink0")
        assert [x["ifname"] for x in lab.links()]==["lo"]
    with lab.inside(cp):
        assert [x["ifname"] for x in lab.links()]==["lo"]

def one_exchange(pid, a, peer, token):
    with v4.raw(pid,"end0",True) as end:
        b=v4.frame(64,token)
        assert end.send(b)==len(b)
        v4.exact_udp(peer,b,a.bind)
        out=v4.frame(64,token+"-reverse")
        assert peer.sendto(out,a.bind)==len(out)
        rows=v4.observe(end,lambda x:x==out,.25)
        assert len(rows)==1,rows
        assert lab.receive(peer,lambda b,a:True,.1) is None
        event("LIFECYCLE_EXACT",token=token,ingress=hashlib.sha256(b).hexdigest(),
              egress=hashlib.sha256(out).hexdigest())

def pause(a):
    a.proc.send_signal(signal.SIGSTOP)
    timeout=time.monotonic()+2
    while time.monotonic()<timeout:
        state=next(s for s in Path(f"/proc/{a.proc.pid}/status").read_text().splitlines() if s.startswith("State:"))
        if state.split()[1]=="T":
            return
        time.sleep(.01)
    raise AssertionError("SIGSTOP not observed")

def exit_failure(a):
    start_time=time.monotonic()
    assert a.proc.wait(timeout=4)==1,a.output()
    elapsed=time.monotonic()-start_time
    out=a.output()
    assert ("packet link recheck:" in out or "poll endpoint:" in out) and "control timeout" not in out,out
    rows=a.events("SUMMARY")
    assert len(rows)==1,out
    s=rows[0]
    assert (s["tx_frames"],s["rx_frames"],s["tx_bytes"],s["rx_bytes"])==(1,1,64,64),s
    assert s["invalid"]==s["unready_drop"]==s["peer_changes"]==0,s
    assert all(s[k]==0 for k in v4.DROPS),s
    assert s["l2_kernel_rx_packets"]==1 and s["l2_kernel_rx_drops"]==0,s
    with lab.udp(a.pid,*a.bind):
        pass
    event("LIFECYCLE_EXIT",old_index=a.index,rc=1,elapsed_seconds=round(elapsed,3),
          error=[s for s in out.splitlines() if "packet link recheck:" in s or "poll endpoint:" in s],
          summary=s)

def lifecycle_case(pid):
    index=v4.setup_single(pid,1500)
    with lab.udp(pid,"127.0.0.1") as peer:
        with contextlib.ExitStack() as st:
            a=start(pid,index,st)
            ready(a,peer)
            one_exchange(pid,a,peer,"before-deletion")
            with lab.inside(pid):
                lab.ip("link","del","l2uplink0")
                assert [x["ifname"] for x in lab.links()]==["lo"]
            exit_failure(a)
            with lab.inside(pid):
                assert [x["ifname"] for x in lab.links()]==["lo"],"candidate recreated deleted link"
            event("DELETION_VERDICT",old_index=index)
        index=v4.setup_single(pid,1500)
        with contextlib.ExitStack() as st:
            a=start(pid,index,st)
            ready(a,peer)
            one_exchange(pid,a,peer,"before-replacement")
            pause(a)
            try:
                with lab.inside(pid):
                    lab.ip("link","del","l2uplink0")
                new=v4.setup_single(pid,1500)
                assert new!=index,(new,index)
                with lab.inside(pid):
                    assert lab.link("l2uplink0")["promiscuity"]==0
                # Replacement is already present before the old candidate
                # can run its periodic check. Old socket must not retarget.
                event("REPLACEMENT",old_index=index,new_index=new)
            finally:
                a.proc.send_signal(signal.SIGCONT)
            exit_failure(a)
            with lab.inside(pid):
                assert lab.link("l2uplink0")["ifindex"]==new and lab.link("l2uplink0")["promiscuity"]==0
            with v4.raw(pid,"end0",True) as end:
                b=v4.frame(64,"replacement-no-old-forward")
                assert end.send(b)==len(b)
                assert lab.receive(peer,lambda b,a:True,.25) is None
        with contextlib.ExitStack() as st:
            a=start(pid,new,st)
            ready(a,peer)
            one_exchange(pid,a,peer,"explicit-restart")
            s=a.finish(1,1,64,64)
            assert s["l2_kernel_rx_packets"]==1,s
        event("LIFECYCLE_VERDICT",old_index=index,new_index=new,restart=True)

def pressure_case(pid):
    index=v4.setup_single(pid,1500)
    with contextlib.ExitStack() as st:
        peer=st.enter_context(lab.udp(pid,"127.0.0.1"))
        peer.setsockopt(socket.SOL_SOCKET,SO_RCVBUFFORCE,16*1024*1024)
        end=st.enter_context(monitor(pid,"end0",True))
        mon=st.enter_context(monitor(pid,"l2uplink0"))
        a=start(pid,index,st)
        begin=time.monotonic()
        ready(a,peer)
        total_in,total_out,total_accepted=[],[],[]
        incoming_count=kernel_loss=udp_sent=0
        ack_delays=[]

        def record(name, injected, received, egress, udp_in, *, forced=False):
            nonlocal incoming_count,kernel_loss,udp_sent
            rows=observed(mon)
            actual=[r[0] for r in rows]
            assert all(not r[2][0]&(PARTIAL|GSO|v4.VLAN_VALID) for r in rows)
            assert collections.Counter(injected)==collections.Counter(actual),(name,len(injected),len(actual))
            assert len(received)==len(set(received)) and set(received)<=set(actual),name
            assert len(egress)==len(set(egress)) and set(egress)<=set(udp_in),name
            monitor_stats(mon,len(actual))
            monitor_stats(end,len(egress))
            lost=len(actual)-len(received)
            if forced:
                assert lost>0,("did not cause kernel receive pressure",name,len(actual),len(received))
                assert not egress
            else:
                assert received and (egress or not udp_in),name
            incoming_count+=len(actual)
            kernel_loss+=lost
            udp_sent+=len(udp_in)
            total_in.extend(actual); total_accepted.extend(received); total_out.extend(egress)
            event("PRESSURE_PHASE",phase=name,elapsed_seconds=round(time.monotonic()-begin,3),
                  injected=len(actual),accepted=len(received),kernel_loss=lost,
                  udp_in=len(udp_in),egress=len(egress),forced_pause=forced,
                  accepted_sha256=digest(received),egress_sha256=digest(egress))
            return lost

        def forced_burst(name):
            # Stopping the candidate is controlled fault injection, not a
            # throughput measurement. Its socket stays open and bound.
            # Independent raw capture is actively buffered; send success and
            # PACKET_STATISTICS are checked separately.
            injected=[]
            pause(a)
            started=time.monotonic()
            try:
                for i in range(2048):
                    b=v4.frame(1514,f"{name}-{i}")
                    assert end.send(b)==len(b)
                    injected.append(b)
            finally:
                a.proc.send_signal(signal.SIGCONT)
            assert time.monotonic()-started<10
            time.sleep(.5)
            received,acks=udp_drain(peer,a,.35)
            assert not acks
            assert not observed(end)
            loss=record(name,injected,received,[],[],forced=True)
            assert time.monotonic()-started<15
            v4.keep(peer,a)
            return loss

        def sentinel(name):
            b=v4.frame(64,name)
            assert end.send(b)==len(b)
            peer.settimeout(2)
            got,addr=peer.recvfrom(65535)
            assert (got,addr)==(b,a.bind),(got,addr)
            rx,acks=udp_drain(peer,a,.1)
            assert not rx and not acks
            assert not observed(end,.1)
            assert record(name,[b],[b],[],[])==0
            v4.keep(peer,a)

        pre=forced_burst("pre-60s")
        assert time.monotonic()-begin<30
        # Stay live across the actual 60s PACKET_STATISTICS read/reset.
        # Maintain control and sparse exact probes, not a 60s fake timer.
        i=0
        while time.monotonic()-begin<64:
            sentinel(f"interval-{i}")
            i+=1
            time.sleep(min(5,max(0,64-(time.monotonic()-begin))))
        post=forced_burst("post-60s")
        assert i>=8
        event("STAT_WINDOWS",pre_drops=pre,post_drops=post,sentinels=i,
              elapsed_seconds=round(time.monotonic()-begin,3))
        # Active bidirectional burst, no SIGSTOP. Independent ingress and
        # egress monitors, real UDP peer, HELLO interleaved with traffic.
        injected,udp_in,received=[],[],[]
        pending=None
        sends,acks=0,0
        def pump():
            nonlocal pending,acks
            while True:
                try:
                    b,addr=peer.recvfrom(65535,socket.MSG_DONTWAIT)
                except BlockingIOError:
                    return
                assert addr==a.bind
                if b==v4.ACK:
                    assert pending is not None,"unsolicited ACK"
                    ack_delays.append(time.monotonic()-pending)
                    pending=None
                    acks+=1
                else:
                    received.append(b)
        peer.setblocking(False)
        live_start=time.monotonic()
        for i in range(1200):
            # Mixed broadcast short/full-size traffic; bounded test load.
            n=1514 if i%2 else 64
            b=v4.frame(n,f"live-l2-{i}")
            d=v4.frame(n,f"live-udp-{i}")
            assert end.send(b)==len(b)
            injected.append(b)
            assert peer.sendto(d,a.bind)==len(d)
            udp_in.append(d)
            if i%100==0 and pending is None:
                pending=time.monotonic()
                assert peer.sendto(v4.HELLO,a.bind)==len(v4.HELLO)
                sends+=1
            pump()
            if pending is not None:
                assert time.monotonic()-pending<2,"control starved during live burst"
            time.sleep(.002)
        wait=time.monotonic()+1
        while time.monotonic()<wait:
            pump()
            time.sleep(.005)
        assert sends==acks>=8 and pending is None and max(ack_delays)<2,(sends,acks,ack_delays)
        peer.settimeout(2)
        late,extra=udp_drain(peer,a,.1)
        assert not extra
        received.extend(late)
        egress=[r[0] for r in observed(end,.4)]
        record("live-bidirectional",injected,received,egress,udp_in)
        event("LIVE_CONTROL",hello=sends,ack=acks,max_ack_seconds=round(max(ack_delays),5),
              elapsed_seconds=round(time.monotonic()-live_start,3),
              l2_to_udp=len(received),udp_to_l2=len(egress))
        sentinel("after-pressure")
        # Textual native SUMMARY (the single exit-time record) validates
        # pre/post-window accumulation, including drops while paused.
        s=a.stop()
        tx,tb=counts(total_accepted)
        rx,rb=counts(total_out)
        assert (s["tx_frames"],s["rx_frames"],s["tx_bytes"],s["rx_bytes"])==(tx,rx,tb,rb),s
        assert s["invalid"]==s["unready_drop"]==s["peer_changes"]==0,s
        assert all(s[k]==0 for k in v4.DROPS if k!="l2_tx_congestion_drop"),s
        assert s["l2_outgoing_drop"]==0
        assert s["l2_kernel_rx_packets"]==incoming_count==len(total_in),s
        assert s["l2_kernel_rx_drops"]==kernel_loss==len(total_in)-tx,s
        assert kernel_loss>=pre+post and pre>0 and post>0,s
        assert rx+s["l2_tx_congestion_drop"]<=udp_sent,s
        assert s["hello"]==s["ack"] and s["hello"]>=sends+2,s
        v4.v3.idle(pid,index,"packet")
        with lab.udp(pid,*a.bind):
            pass
        elapsed=time.monotonic()-begin
        assert elapsed>64
        event("PRESSURE_VERDICT",elapsed_seconds=round(elapsed,3),pre_drops=pre,post_drops=post,
              udp_sent=udp_sent,udp_unaccounted=udp_sent-rx-s["l2_tx_congestion_drop"],
              summary=s,accepted_sha256=digest(total_accepted),egress_sha256=digest(total_out))

def main():
    global BIN, CASE
    BIN,parent,expected,CASE=sys.argv[1:]
    v4.BIN,v4.CASE=BIN,CASE
    v4.v3.BIN,v4.v3.CASE=BIN,CASE
    assert os.geteuid()==0 and lab.nsid()!=parent and [x["ifname"] for x in lab.links()]==["lo"]
    assert hashlib.sha256(Path(BIN).read_bytes()).hexdigest()==expected
    outer=lab.nsid()
    signal.signal(signal.SIGTERM,lab.interrupted)
    signal.signal(signal.SIGINT,lab.interrupted)
    event("START",sha256=expected)
    if CASE=="V04.05":
        with lab.keeper() as sp,lab.keeper() as cp:
            gso_case(sp,cp)
    else:
        with lab.keeper() as pid:
            if CASE=="V04.06":
                lifecycle_case(pid)
            elif CASE=="V04.07":
                pressure_case(pid)
            else:
                raise ValueError(CASE)
            with lab.inside(pid):
                lab.ip("link","del","l2uplink0")
                assert [x["ifname"] for x in lab.links()]==["lo"]
    assert lab.nsid()==outer and [x["ifname"] for x in lab.links()]==["lo"]
    event("PASS",cleanup=True)

if __name__=="__main__":
    main()
