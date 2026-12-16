#!/usr/bin/env python3
"""O02 guest-local normalizer: no DUT outer peer feature writes."""
import contextlib
import collections
import struct
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import tempfile
import time

spec=importlib.util.spec_from_file_location("o",Path(__file__).with_name("p07-o-offload.py"))
o=importlib.util.module_from_spec(spec)
spec.loader.exec_module(o)
lab,v4,v3=o.lab,o.v4,o.v3
PROFILE=""
STAGE=""
POSITIVE=("local-tx","local-declarative","local-duplex","networkd")
NEGATIVE=("direct-guest-all","local-default")
FEATURE_KEYS=("tx-checksumming","tx-tcp-segmentation","tx-tcp6-segmentation","generic-segmentation-offload","tx-udp-segmentation")
ROOT_UID=100000

def event(name,**kw):
    o.event(name,**kw)

def guest_cmd(pid,*args, mapped=False):
    prefix=["nsenter","-t",str(pid),"--net"]
    if mapped: prefix+=["--user","--setuid","0","--setgid","0"]
    return o.run(*prefix,"--",*args)

@contextlib.contextmanager
def guest_keeper(mapped):
    if not mapped:
        with lab.keeper() as pid: yield pid
        return
    outer=lab.nsid()
    # Parent fixture root writes the mapping directly; no subordinate-ID
    # policy change to the runner, and no map helper needed.
    p=subprocess.Popen(["unshare","--user","--net","--","sleep","180"])
    try:
        for _ in range(100):
            assert p.poll() is None,"mapped network keeper exited"
            if os.readlink(f"/proc/{p.pid}/ns/net")!=outer: break
            time.sleep(.04)
        else: raise AssertionError("mapped guest did not start")
        Path(f"/proc/{p.pid}/uid_map").write_text("0 100000 65536\n")
        Path(f"/proc/{p.pid}/gid_map").write_text("0 100000 65536\n")
        assert Path(f"/proc/{p.pid}/uid_map").read_text().split()==["0","100000","65536"]
        assert Path(f"/proc/{p.pid}/gid_map").read_text().split()==["0","100000","65536"]
        uid=guest_cmd(p.pid,"id","-u",mapped=True).strip()
        assert uid=="0",uid
        test=guest_cmd(p.pid,"bash","-ceu",
             'id; cat /proc/self/uid_map; readlink /proc/self/ns/user; readlink /proc/self/ns/net; '
             'if nsenter -t "$1" --net true 2>/dev/null; then exit 17; fi; echo PARENT_NETNS_DENIED',
             "guest",str(os.getpid()),mapped=True)
        event("GUEST_USERNS",pid=p.pid,uid_map=Path(f"/proc/{p.pid}/uid_map").read_text(),proof=test)
        yield p.pid
    finally:
        if p.poll() is None:
            p.terminate()
            try: p.wait(timeout=3)
            except subprocess.TimeoutExpired: p.kill(); p.wait()

def make_link_config(cfg,dev,full=False):
    f=cfg/f"01-p07-{dev}.link"
    f.write_text("[Match]\nOriginalName="+dev+"\n[Link]\nTransmitChecksumOffload=no\n"
                 "TCPSegmentationOffload=no\nTCP6SegmentationOffload=no\nGenericSegmentationOffload=no\n"
                 +("ReceiveChecksumOffload=no\nGenericReceiveOffload=no\nLargeReceiveOffload=no\n" if full else ""))
    return f

def apply_link(pid,cfg,dev,mapped=False,full=False):
    # Mount preparation is harness-only. The actual udev execution uses the
    # guest's own user and network namespace, when mapped.
    with lab.inside(pid):
        prefix=["nsenter","--target",str(pid),"--user","--setuid","0","--setgid","0","--"] if mapped else []
        args=["unshare","--mount","--propagation","private","--","bash","-ceu",
              'umount /sys; mount -t sysfs sysfs /sys; mount -t tmpfs tmpfs /run; mkdir -p /run/udev /run/systemd/network; chown 100000:100000 /run/udev; '
              'mount --bind "$1" /run/systemd/network; shift; exec "$@"',
              "decl",str(cfg),*prefix,"env","SYSTEMD_LOG_LEVEL=debug","udevadm","test-builtin","net_setup_link",f"/sys/class/net/{dev}"]
        output=o.run(*args)
        event("GUEST_LINK_APPLY",dev=dev,mapped=mapped,output=output)
        assert f"01-p07-{dev}.link" in output or f"10-netplan-{dev}.link" in output,output
        f=o.feature(dev,"guest-declaration-after")
        assert all(f[k]=="off" for k in FEATURE_KEYS if k in f),f
        if full: assert f["generic-receive-offload"]=="off" and f["rx-checksumming"]=="off",f
        if f["tcp-segmentation-offload"]!="off":
            event("GUEST_FEATURE_RESIDUAL",dev=dev,active={k:v for k,v in f.items() if k.startswith("tx-tcp") and v=="on"})

def outer_side(side,ep,ap,local):
    # Simulate already provisioned Incus NIC. Test only reads outer features.
    old=o.PROFILE
    o.PROFILE="default"
    try:
        idx,mac,_=o.setup_bridge(side,ep,ap)
    finally: o.PROFILE=old
    if local:
        with lab.inside(ap):
            lab.ip("link","set","l2uplink0","down")
            lab.ip("link","set","l2uplink0","name","homenet0")
            lab.ip("link","set","homenet0","up")
    return idx,mac

def make_topology(pid,mapped):
    def ip(*args):
        guest_cmd(pid,"ip",*args,mapped=mapped)
    ip("link","add","brnorm","type","bridge","stp_state","0","mcast_snooping","0")
    ip("link","add","normtx0","type","veth","peer","name","l2uplink0")
    for d in ("brnorm","normtx0","l2uplink0"):
        ip("link","set",d,"mtu","1500","addrgenmode","none")
    for d in ("homenet0","normtx0"):
        ip("link","set",d,"master","brnorm")
    for d in ("homenet0","normtx0","l2uplink0","brnorm"):
        ip("link","set",d,"up")

def make_netplan(root):
    cfg=root/"etc/netplan"
    cfg.mkdir(parents=True)
    common="      dhcp4: false\n      dhcp6: false\n      accept-ra: false\n      link-local: []\n      mtu: 1500\n      optional: true\n"
    y=cfg/"10-guest-normalizer.yaml"
    y.write_text("network:\n  version: 2\n  renderer: networkd\n  ethernets:\n    homenet0:\n"+common+
        "  virtual-ethernets:\n    normtx0:\n      peer: l2uplink0\n"+common+
        "    l2uplink0:\n      peer: normtx0\n"+common+
        "  bridges:\n    brnorm:\n      interfaces: [homenet0, normtx0]\n"+common+"      parameters:\n        stp: false\n")
    y.chmod(0o600)
    event("NETPLAN_CONFIG",yaml=y.read_text(),output=o.run("netplan","generate","--root-dir",str(root)))
    generated=root/"run/systemd/network"
    files={p.name:p.read_text() for p in generated.iterdir() if p.is_file()}
    event("NETPLAN_GENERATED",files=files)
    assert any("Kind=veth" in v for k,v in files.items() if k.endswith(".netdev")),files
    assert any("Kind=bridge" in v for k,v in files.items() if k.endswith(".netdev")),files
    # Ubuntu 24.04 netplan rejects offload keys on a virtual-ethernet;
    # native systemd .link independently declares the local boundary.
    make_link_config(generated,"normtx0")
    (generated/"01-p07-l2uplink0.link").write_text("[Match]\nOriginalName=l2uplink0\n[Link]\nGenericReceiveOffload=no\n")
    event("NATIVE_LINK_FILES",files={p.name:p.read_text() for p in generated.glob("01-p07-*.link")})
    # netplan has no portable multicast snooping setting in older versions;
    # use native networkd drop-in, retaining transparent multicast flooding.
    for f in generated.glob("*brnorm.netdev"):
        d=generated/(f.name+".d")
        d.mkdir()
        (d/"10-snooping.conf").write_text("[Bridge]\nMulticastSnooping=no\n")
    return generated

@contextlib.contextmanager
def networkd_topology(pid):
    # Actual networkd service process and private D-Bus/sysfs/runtime; no host
    # service, no host event or host link rule. .link applied by explicit builtin.
    with tempfile.TemporaryDirectory(prefix="networkd-",dir=STAGE) as d:
        root=Path(d)
        cfg=make_netplan(root)
        log=tempfile.TemporaryFile()
        shell='''set -x
umount /sys; mount -t sysfs sysfs /sys
mount -t tmpfs tmpfs /run
mkdir -p /run/systemd/network /run/systemd/netif /run/udev /run/dbus
printf "lxc\\n" > /run/systemd/container
systemd-detect-virt --container | grep -x lxc
mount --bind "$1" /run/systemd/network
mkdir -p /run/systemd/netif/links /run/systemd/netif/leases
chown -R systemd-network:systemd-network /run/systemd/netif
ls -l /run/systemd/network
dbus-daemon --system --nofork --nopidfile --print-address=2 &
bus=$!
trap 'kill "$bus" 2>/dev/null || true' EXIT
for i in {1..50}; do
    test -S /run/dbus/system_bus_socket && break
    sleep .1
done
test -S /run/dbus/system_bus_socket
export SYSTEMD_LOG_TARGET=console SYSTEMD_LOG_LEVEL=debug SYSTEMD_LOG_COLOR=0 container=lxc
echo NETWORKD_START
/usr/lib/systemd/systemd-networkd & 
nd=$!
trap 'kill "$nd" "$bus" 2>/dev/null || true; wait "$nd" "$bus" 2>/dev/null || true' EXIT
trap 'exit 0' TERM INT
wait "$nd"'''
        with lab.inside(pid):
            p=subprocess.Popen(["unshare","--mount","--propagation","private","--pid","--fork","--kill-child","--mount-proc","--","bash","-ceu",shell,"p07",str(cfg)],
                               stdout=log,stderr=subprocess.STDOUT)
        try:
            for n in range(120):
                if p.poll() is not None: raise AssertionError("networkd exited")
                with lab.inside(pid):
                    ports={x["ifname"]:x for x in lab.links()}
                    if all(x in ports and "UP" in ports[x]["flags"] for x in ("homenet0","normtx0","l2uplink0","brnorm")):
                        if all(ports[x].get("master")=="brnorm" for x in ("homenet0","normtx0")): break
                time.sleep(.1)
            else:
                with lab.inside(pid): event("NETWORKD_TIMEOUT_LINKS",links=lab.links())
                raise AssertionError("networkd did not configure topology")
            # Apply generated .link with the real builtin after device creation;
            # this explicitly models a guest oneshot, not automatic udev timing.
            apply_link(pid,cfg,"normtx0")
            with lab.inside(pid):
                # GRO is requested off on receiver; verify actual generated rule.
                output=o.run("unshare","--mount","--propagation","private","--","bash","-ceu",
                    'umount /sys; mount -t sysfs sysfs /sys; mount -t tmpfs tmpfs /run; mkdir -p /run/udev /run/systemd/network; chown 100000:100000 /run/udev; mount --bind "$1" /run/systemd/network; '
                    'udevadm test-builtin net_setup_link /sys/class/net/l2uplink0',"p07",str(cfg))
                event("GUEST_LINK_APPLY",dev="l2uplink0",mapped=False,output=output)
                assert "01-p07-l2uplink0.link" in output
                assert o.feature("l2uplink0","guest-receiver")["generic-receive-offload"]=="off"
                assert lab.link("brnorm")["linkinfo"]["info_data"]["mcast_snooping"]==0
            event("NETWORKD_CREATED",netdevs=["brnorm","normtx0","l2uplink0"])
            yield
        finally:
            if p.poll() is None:
                p.terminate()
                try: p.wait(timeout=5)
                except subprocess.TimeoutExpired: p.kill(); p.wait()
            log.seek(0)
            event("NETWORKD_LOG",returncode=p.returncode,log=log.read().decode(errors="replace"))
            log.close()

def monitor(pid,dev,st):
    # promisc needed on homenet0 for other-destination traffic; bridge
    # promiscuity is already set by enslaving, no feature toggles.
    s=st.enter_context(v4.raw(pid,dev,dev=="homenet0"))
    s.setsockopt(v4.SOL_PACKET,23,1)
    s.setsockopt(socket.SOL_SOCKET,33,8*1024*1024)
    return s

def observation(s,where):
    rows=o.collect(s)
    import struct
    n,d=struct.unpack("=II",s.getsockopt(v4.SOL_PACKET,6,8))
    assert d==0 and n>=len(rows),(n,d,len(rows))
    large=sum(len(b)>1514 for b,_,_ in rows)
    partial=sum(bool(aux[0]&v4.CSUMNOTREADY) for _,_,aux in rows)
    event("BOUNDARY_OBSERVATION",where=where,frames=len(rows),oversized=large,partial=partial,packet_drops=d)
    return large,partial

def acc_options(tcp):
    offset=(tcp[12]>>4)*4
    opts=tcp[20:offset]
    result=[]
    i=0
    while i<len(opts):
        k=opts[i]
        if k==0: break
        if k==1: i+=1; continue
        assert i+1<len(opts) and 2<=opts[i+1]<=len(opts)-i,opts.hex()
        result.append(k); i+=opts[i+1]
    return result

def acc_ecn_matrix(eps,relay,monitors):
    # Force actual AccECN negotiation on both isolated endpoint stacks.
    # Do not toggle the DUT host/guest feature bits beyond .link.
    for pid in eps:
        with lab.inside(pid):
            for name,value in (("tcp_ecn","3"),("tcp_ecn_option","3")):
                p=Path("/proc/sys/net/ipv4")/name
                p.write_text(value+"\n"); assert p.read_text().strip()==value
    for s in monitors:
        o.collect(s); s.getsockopt(v4.SOL_PACKET,6,8)
    for family,addrs in ((socket.AF_INET,o.V4),(socket.AF_INET6,o.V6)):
        with contextlib.ExitStack() as st:
            caps=[st.enter_context(v4.raw(p,"end0",True)) for p in eps]
            offset=len(relay.records)
            cli=st.enter_context(v4.native_socket(eps[0],family,socket.SOCK_STREAM,addrs[0]))
            lis=st.enter_context(v4.native_socket(eps[1],family,socket.SOCK_STREAM,addrs[1]))
            lis.listen(1); cli.connect(lis.getsockname())
            server=st.enter_context(lis.accept()[0]); server.settimeout(3)
            ports={cli.getsockname()[1],lis.getsockname()[1]}
            for i,(src,dst) in enumerate(((cli,server),(server,cli))):
                payload=hashlib.shake_256(repr((family,i,"AccECN")).encode()).digest(32768)
                src.setsockopt(socket.IPPROTO_TCP,socket.TCP_CORK,1)
                src.sendall(payload); src.setsockopt(socket.IPPROTO_TCP,socket.TCP_CORK,0)
                assert v4.recvn(dst,len(payload))==payload
                event("ACCECN_PAYLOAD",family=family,direction=("L-R","R-L")[i],bytes=len(payload),sha256=o.digest(payload))
            cli.shutdown(socket.SHUT_WR); assert server.recv(1)==b""
            server.shutdown(socket.SHUT_WR); assert cli.recv(1)==b""
            time.sleep(.2)
            def matching(b):
                if b[12:14] not in (b"\x08\x00",b"\x86\xdd"): return False
                if b[12:14]==b"\x08\x00":
                    if family!=socket.AF_INET or b[23]!=6: return False
                    p=14+(b[14]&15)*4
                else:
                    if family!=socket.AF_INET6 or b[20]!=6: return False
                    p=54
                return len(b)>=p+20 and set(struct.unpack_from("!HH",b,p))==ports
            syn=False; verified=[]
            for i,direction in enumerate(("L-R","R-L")):
                tx=[b for d,b in relay.data(offset) if d==direction and matching(b)]
                rx=[b for b,_,_ in v4.observe(caps[1-i],matching,.3)]
                assert tx and collections.Counter(tx)==collections.Counter(rx),(direction,len(tx),len(rx))
                options=0; data_frames=0
                for b in tx:
                    version,proto,tcp,valid=v4.parse_ip(b)
                    assert proto==6 and valid and len(b)<=1514
                    if i==0 and tcp[13]&0x12==0x02:
                        syn=syn or bool(tcp[12]&1 and tcp[13]&0xc0==0xc0)
                    if not tcp[13]&2 and set(acc_options(tcp))&{172,174}: options+=1
                    if len(tcp)>(tcp[12]>>4)*4: data_frames+=1
                assert options>0 and data_frames>0,(direction,options,data_frames)
                verified.append({"direction":direction,"frames":len(tx),"accecn_options":options,"data_frames":data_frames})
            assert syn,"No actual SYN AccECN request (AE/CWR/ECE)"
            event("ACCECN_VERDICT",family=family,syn_ace_111=syn,wire=verified,exact=True)
    for s,where in zip(monitors,("left-pre","left-post","right-pre","right-post")):
        l,p=observation(s,"accecn-"+where)
        if where.endswith("pre"): assert l>0 and p>0,(where,l,p)
        else: assert l==0 and p==0,(where,l,p)

def snapshot(dev):
    # Full feature dictionary; no host peer rule, no host name dependency.
    return o.feature(dev,"outer-host-read-only")

def local_setup(pid,mapped,profile,st):
    if profile=="networkd":
        st.enter_context(networkd_topology(pid))
    elif profile=="direct-guest-all":
        with tempfile.TemporaryDirectory(prefix="direct-",dir=STAGE) as d:
            cfg=Path(d); cfg.chmod(0o755); make_link_config(cfg,"l2uplink0",True)
            apply_link(pid,cfg,"l2uplink0",mapped,True)
        return
    else:
        make_topology(pid,mapped)
        if profile=="local-tx":
            guest_cmd(pid,"ethtool","-K","normtx0","tx","off","tso","off","gso","off",mapped=mapped)
            with lab.inside(pid):
                f=o.feature("normtx0","guest-local-tx")
                assert all(f[k]=="off" for k in o.FEATURES[:3]),f
        if profile in ("local-declarative","local-duplex"):
            with tempfile.TemporaryDirectory(prefix="local-",dir=STAGE) as d:
                cfg=Path(d); cfg.chmod(0o755); make_link_config(cfg,"normtx0")
                apply_link(pid,cfg,"normtx0",mapped)
    with lab.inside(pid):
        ports=json.loads(lab.ip("-j","link","show","master","brnorm"))
        assert {r["ifname"] for r in ports}=={"homenet0","normtx0"},ports
        a,b=lab.link("l2uplink0"),lab.link("normtx0")
        assert a.get("link")=="normtx0" or a.get("link_index")==b["ifindex"],(a,b)
        event("GUEST_TOPOLOGY",mapped=mapped,ports=ports,links=lab.links())
        o.feature("homenet0","guest-external")
        o.feature("l2uplink0","guest-adapter")

def trial(cycle):
    # Mapped guests for declaration variants. External setup only moves the
    # initially supplied NIC and configures the independent lab UDP transport.
    mapped=PROFILE in ("local-declarative","local-duplex")
    duplex=PROFILE=="local-duplex"
    with contextlib.ExitStack() as st:
        ep=[st.enter_context(lab.keeper()) for _ in range(2)]
        ap=[st.enter_context(guest_keeper(mapped)),st.enter_context(guest_keeper(duplex and mapped))]
        for pid in ep+ap:
            with lab.inside(pid): o.disable_ipv6()
        o.setup_transport(ap[0],"lut",o.L,o.LP)
        o.setup_transport(ap[1],"rut",o.R,o.RP)
        # o.setup_bridge normalizes right side unconditionally; for duplex use
        # left branch of the fixture with side names swapped by a custom setup.
        _,ml=outer_side("l",ep[0],ap[0],PROFILE!="direct-guest-all")
        if duplex:
            # Build second outer bridge as a default peer, independent of test
            # source/reference endpoint offload; no DUT host writes.
            br="rbr"
            lab.ip("link","add",br,"type","bridge","stp_state","0","mcast_snooping","0")
            lab.ip("link","set",br,"mtu","1500","addrgenmode","none","up")
            o.veth("rep","end0",ep[1]); o.veth("rhost","homenet0",ap[1])
            for p in ("rhost","rep"):
                lab.ip("link","set",p,"master",br,"mtu","1500","addrgenmode","none","up")
            with lab.inside(ep[1]):
                lab.ip("link","set","end0","mtu","1500","addrgenmode","none","multicast","off","up")
                o.configure("end0","source","right-endpoint-stimulus")
                mr=lab.link("end0")["address"]
            with lab.inside(ap[1]):
                lab.ip("link","set","homenet0","mtu","1500","addrgenmode","none","up")
        else:
            _,mr=outer_side("r",ep[1],ap[1],False)
        host_before=[snapshot("lhost")]
        if duplex: host_before.append(snapshot("rhost"))
        assert all(all(f[k]=="on" for k in o.FEATURES[:3]) for f in host_before),host_before
        local_setup(ap[0],mapped,PROFILE,st)
        if duplex: local_setup(ap[1],mapped,PROFILE,st)
        indexes=[]
        for pid in ap:
            with lab.inside(pid): indexes.append(lab.link("l2uplink0")["ifindex"])
        m=monitor(ap[0],"l2uplink0",st)
        pre=monitor(ap[0],"homenet0",st) if PROFILE!="direct-guest-all" else None
        right_pre=monitor(ap[1],"homenet0",st) if duplex else None
        right_post=monitor(ap[1],"l2uplink0",st) if duplex else None
        relay=o.Relay(); st.callback(relay.close)
        a=v4.Adapter(ap[0],"server",indexes[0],"packet","--bind",o.L+":"+str(o.PORT),"--allow-source",o.LP)
        b=v4.Adapter(ap[1],"client",indexes[1],"packet","--bind",o.R+":0","--peer",o.RP+":19002")
        st.callback(a.close); st.callback(b.close)
        b.ready((o.RP,19002)); a.ready((o.LP,19002))
        for i in (0,1):
            with lab.inside(ep[i]):
                Path("/proc/sys/net/ipv6/conf/end0/accept_ra").write_text("0\n")
                Path("/proc/sys/net/ipv6/conf/end0/disable_ipv6").write_text("0\n")
                lab.ip("addr","add",o.V4[i]+"/24","dev","end0")
                lab.ip("-6","addr","add",o.V6[i]+"/64","dev","end0","nodad")
                for remote in (o.V4[1-i],o.V6[1-i]):
                    lab.ip("neigh","replace",remote,"lladdr",(mr,ml)[i],"nud","permanent","dev","end0")
        time.sleep(.2)
        o.raw_matrix(ep,(ml,mr),relay)
        for i in (range(2) if duplex else range(1)):
            if PROFILE=="direct-guest-all": continue
            with lab.inside(ap[i]):
                fdb=json.loads(o.run("bridge","-j","fdb","show","br","brnorm"))
                assert any(x.get("mac")== (ml,mr)[i] and x.get("ifname")=="homenet0" for x in fdb),fdb
                assert any(x.get("mac")== (mr,ml)[i] and x.get("ifname")=="normtx0" for x in fdb),fdb
                event("GUEST_FDB",side=i,entries=fdb)
        for s in (m,pre,right_pre,right_post):
            if s is not None: o.collect(s); s.getsockopt(v4.SOL_PACKET,6,8)
        ok,large,partial=o.native_matrix(ep,relay,m)
        before=observation(pre,"left-homenet0-before") if pre else (large,partial)
        if PROFILE in POSITIVE:
            assert ok and large==partial==0 and min(before)>0,(ok,large,partial,before)
        else:
            assert not ok and large+partial>0,(ok,large,partial)
        if duplex:
            rp=observation(right_pre,"right-homenet0-before")
            ra=observation(right_post,"right-l2uplink0-after")
            assert min(rp)>0 and ra==(0,0),(rp,ra)
            acc_ecn_matrix(ep,relay,[pre,m,right_pre,right_post])
        o.fragment_matrix(ep,(ml,mr),relay)
        sa=a.stop(); sb=b.stop()
        event("SUMMARIES",left=sa,right=sb)
        for s in (sa,sb):
            assert all(s[k]==0 for k in ("invalid","unready_drop","l2_kernel_rx_drops")),s
        assert all(sb[k]==0 for k in v3.DROPS),sb
        if ok: assert all(sa[k]==0 for k in v3.DROPS),sa
        else: assert sum(sa[k] for k in v3.DROPS)>0,sa
        after=[snapshot("lhost")]
        if duplex: after.append(snapshot("rhost"))
        assert host_before==after,(host_before,after)
        event("O02_GUEST_VERDICT",cycle=cycle,profile_name=PROFILE,admitted=ok,
              outer_features_unchanged=True,before=before,after=[large,partial],indexes=indexes,mapped=mapped,duplex=duplex)
        return lab.link("lhost")["ifindex"]

def main():
    global PROFILE,STAGE
    bin,parent,want,PROFILE,STAGE=sys.argv[1:]
    assert PROFILE in POSITIVE+NEGATIVE
    o.BIN=v4.BIN=v3.BIN=bin; o.PROFILE=v4.CASE=v3.CASE=PROFILE; o.STAGE=STAGE
    assert os.geteuid()==0 and lab.nsid()!=parent and [x["ifname"] for x in lab.links()]==["lo"]
    assert hashlib.sha256(Path(bin).read_bytes()).hexdigest()==want
    o.disable_ipv6()
    signal.signal(signal.SIGTERM,lab.interrupted); signal.signal(signal.SIGINT,lab.interrupted)
    event("START",sha256=want,ns=lab.nsid(),kernel=os.uname().release)
    ids=[]
    for cycle in range(1,3 if PROFILE in ("local-declarative","local-duplex","networkd") else 2):
        try: ids.append(trial(cycle))
        finally:
            # veth peer deletion is asynchronous when a keeper exits.
            for _ in range(10):
                try: o.cleanup(); break
                except (subprocess.CalledProcessError,AssertionError):
                    time.sleep(.1)
            else: o.cleanup()
    assert len(set(ids))==len(ids),ids
    event("PASS",cleanup=True,cycles=len(ids),host_ifindexes=ids)

if __name__=="__main__": main()
