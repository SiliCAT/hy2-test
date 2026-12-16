#!/usr/bin/env python3
"""V02 candidate admission, in new netns only. No HY2 or two-adapter matrix."""
import hashlib
import json
import os
import pwd
import select
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

BIN = str(Path(sys.argv[1]).resolve(strict=True))
USER = pwd.getpwnam("hy2-v02") if len(sys.argv) > 2 and sys.argv[2] == "lab" else None
ETH = 0x88B5
HELLO, ACK = b"DTQTAP01", b"DTQACK01"
ATTACH = "PACKET_ATTACHED"
PORT = 19003
HOST, DEV = "v02peer", "l2uplink0"

def event(name, **kw):
    print(json.dumps(dict(event=name, **kw), sort_keys=True), flush=True)

def cmd(*args):
    return subprocess.check_output(args, text=True).strip()

def ip(*args):
    return cmd("ip", *args)

def link(dev=DEV):
    return json.loads(ip("-j", "-d", "link", "show", "dev", dev))[0]

def flags():
    return link()["promiscuity"]

def check_cli():
    cases = [
        (0, ["--help"]),
        (2, []), (2, ["client"]),
        (2, ["client","--interface","", "--port","19002"]),
        (2, ["client","--interface","abcdefghijklmnop","--port","19002"]),
        (2, ["server","--interface","../x","--port","19003"]),
        (2, ["server","--interface","a","--interface","b"]),
        (2, ["server","--tap","a","--interface","b"]),
        (2, ["client","--interface","a","--tap","b"]),
        (2, ["client","--interface","a","--port","0"]),
        (2, ["server","--interface","a","--port","65536"]),
        (2, ["server","--interface","a","--port","19003","--port","19003"]),
        (2, ["client","--interface","a","--bind","127.0.0.1:0","--allow-source","127.0.0.1"]),
        (2, ["server","--interface","a","--bind","127.0.0.1:0","--allow-source","127.0.0.1"]),
        (2, ["server","--interface","a","--bind","127.0.0.1:19003","--peer","127.0.0.1:19002"]),
        (2, ["client","--interface","a","--bind","127.0.0.1:10","--peer","127.0.0.1:10"]),
        (2, ["client","--interface","a","--bind","0.0.0.0:0","--peer","127.0.0.1:10"]),
        (2, ["client","--interface","a","--bind","127.0.0.1:0","--peer","example.invalid:10"]),
        (2, ["client","--interface","a","--bind","127.0.0.1:0","--peer","224.0.0.1:10"]),
        (2, ["client","--interface","a","--bind","127.0.0.1:0","--peer","127.0.0.1:0"]),
        (2, ["client","--interface","a","--port","19002","--peer","127.0.0.1:19002"]),
        (2, ["server","--interface","a","--bind","127.0.0.1:19003","--allow-source","127.0.0.0/24"]),
        (2, ["server","--interface","a","--bind","127.0.0.1:19003","--bind","127.0.0.2:19003"]),
        (2, ["server","--tap","a","--port","-1"]),
    ]
    for backend in ("--tap","--interface"):
        for role, params in (
            ("client", ["--port","19002"]), ("server", ["--port","19003"]),
            ("client", ["--bind","192.0.2.12:0","--peer","192.0.2.10:19002"]),
            ("server", ["--bind","198.51.100.12:19003","--allow-source","198.51.100.10"]),
        ):
            cases.append((1, [role,backend,"dtq-no-such-if",*params]))
            cases.append((1, [role,*params,backend,"dtq-no-such-if"]))
    assert not Path("/sys/class/net/dtq-no-such-if").exists()
    for want, args in cases:
        r = subprocess.run([BIN,*args], capture_output=True, text=True, timeout=5)
        assert r.returncode == want, (args, want, r.returncode, r.stdout, r.stderr)
        if args == ["--help"]:
            assert "--tap NAME" in r.stdout and "--interface NAME" in r.stdout
        event("CLI", args=args, rc=r.returncode)
    event("PASS", case="V02.01", cli_cases=len(cases))

def launch(args, cap="net_raw"):
    if cap == "root":
        argv = [BIN,*args]
    else:
        caps = "-all" + ("," + "+net_raw" if cap else "")
        argv = ["setpriv", "--reuid", str(USER.pw_uid), "--regid", str(USER.pw_gid),
                "--clear-groups", "--bounding-set="+caps, "--inh-caps="+caps,
                "--ambient-caps="+caps, "--no-new-privs", BIN,*args]
    return subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=False, bufsize=0)

def server_args(dev=DEV):
    return ["server","--interface",dev,"--bind",f"127.0.0.2:{PORT}",
            "--allow-source","127.0.0.1"]

def reject(name, args, cap="net_raw", expected="attach packet"):
    baseline = flags()
    p = launch(args,cap)
    try:
        out, err = p.communicate(timeout=5)
    except subprocess.TimeoutExpired:
        p.kill()
        out, err = p.communicate()
        raise AssertionError((name,"unexpectedly stayed alive",out,err))
    assert p.returncode == 1 and expected.encode() in err and ATTACH.encode() not in out, (name,p.returncode,out,err)
    assert baseline == flags(), (name,baseline,flags())
    event("REJECT", case=name, rc=p.returncode, stderr=err.decode().strip(),
          promisc=flags())

def setup():
    assert os.geteuid() == 0 and [x["ifname"] for x in json.loads(ip("-j","link","show"))] == ["lo"]
    # All sysctl writes are in the fresh network namespace.
    for n in ("all","default"):
        Path(f"/proc/sys/net/ipv6/conf/{n}/disable_ipv6").write_text("1\n")
    ip("link","set","lo","up")
    ip("link","add",DEV,"type","veth","peer","name",HOST)
    for dev in (DEV,HOST):
        ip("link","set",dev,"mtu","1500","up")
        print(cmd("ethtool","-K",dev,"tx","off","tso","off","gso","off","gro","off"))
    assert not [a for a in json.loads(ip("-j","addr","show","dev",DEV))[0]["addr_info"]]
    assert flags() == 0
    event("TOPOLOGY", dev=link(), peer=link(HOST))

def admission():
    reject("no_capability", server_args(), cap="")
    reject("root",server_args(),cap="root")
    reject("missing_veth",server_args("no-such-veth"))
    reject("loopback",server_args("lo"))
    ip("link","add","badbridge","type","bridge")
    ip("link","set","badbridge","up")
    try:
        reject("not_veth_bridge",server_args("badbridge"))
        ip("link","set",DEV,"master","badbridge")
        reject("enslaved_veth",server_args())
        ip("link","set",DEV,"nomaster")
    finally:
        ip("link","del","badbridge")
    ip("link","set",DEV,"down")
    reject("down",server_args())
    ip("link","set",DEV,"up")
    ip("link","set",HOST,"down")
    reject("no_carrier",server_args())
    ip("link","set",HOST,"up")
    ip("link","set",DEV,"mtu","1600")
    reject("mtu_1600",server_args())
    ip("link","set",DEV,"mtu","1500")
    ip("addr","add","192.0.2.11/24","dev",DEV)
    try:
        reject("numbered",server_args())
    finally:
        ip("addr","del","192.0.2.11/24","dev",DEV)
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as occupied:
        occupied.bind(("127.0.0.2",PORT))
        reject("udp_bind_conflict",server_args(),expected="bind UDP")
    # Failure released both the packet membership and UDP resources.
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as probe:
        probe.bind(("127.0.0.2",PORT))
    event("PASS", case="V02.02")

class Adapter:
    def __init__(self,args):
        self.args=args
        self.p=None
        self.events=[]
        self.buf=b""
    def __enter__(self):
        self.baseline=flags()
        self.p=launch(self.args)
        try:
            a=self.wait(ATTACH)
            assert a["interface"]==DEV and a["ifindex"]==link()["ifindex"] and a["mtu"]==1500
            assert a["promiscuous"] and a["capabilities_dropped"] and a["no_new_privs"]
            assert flags()==self.baseline+1
            status=dict(row.split(":",1) for row in Path(f"/proc/{self.p.pid}/status").read_text().splitlines() if ":" in row)
            for k in ("CapInh","CapPrm","CapEff","CapAmb"):
                assert int(status[k],16)==0, status
            assert int(status["CapBnd"],16)==1<<13
            assert status["NoNewPrivs"].strip()=="1" and int(status["Uid"].split()[1])==USER.pw_uid
            assert Path(f"/proc/{self.p.pid}/exe").resolve()==Path(BIN)
            self.local=tuple(a["bind"])
            event("PRIVILEGES", pid=self.p.pid, **{k:status[k].strip() for k in ("Uid","Gid","CapInh","CapPrm","CapEff","CapAmb","CapBnd","NoNewPrivs")})
            return self
        except BaseException:
            self.__exit__(None,None,None)
            raise
    def line(self, line):
        x=json.loads(line)
        self.events.append(x)
        event("ADAPTER", detail=x)
        return x
    def wait(self,name):
        end=time.monotonic()+6
        while time.monotonic()<end:
            if b"\n" in self.buf:
                line,self.buf=self.buf.split(b"\n",1)
                x=self.line(line)
                if x["event"]==name: return x
                continue
            r,_,_=select.select([self.p.stdout],[],[],max(0,end-time.monotonic()))
            if not r: break
            b=os.read(self.p.stdout.fileno(),65536)
            if not b: break
            self.buf+=b
        raise AssertionError(("event missing",name,self.events,self.p.poll()))
    def finish(self, want, sig=None, error=None):
        if sig is not None:
            self.p.send_signal(sig)
        out,err=self.p.communicate(timeout=6)
        for line in (self.buf+out).splitlines():
            self.line(line)
        self.buf=b""
        assert self.p.returncode==want, (self.p.returncode,want,err)
        if error: assert error.encode() in err, err
        assert flags()==self.baseline, flags()
        sums=[x for x in self.events if x["event"]=="SUMMARY"]
        assert len(sums)==1, self.events
        s=sums[0]
        assert s["l2_kernel_rx_packets"] is not None and s["l2_kernel_rx_drops"]==0
        # UDP port released on every exit path.
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as probe: probe.bind(self.local)
        event("EXIT", rc=want, stderr=err.decode().strip(), promisc=flags())
        return s
    def __exit__(self,*exc):
        if self.p and self.p.poll() is None:
            self.p.terminate()
            try: self.p.communicate(timeout=3)
            except subprocess.TimeoutExpired:
                self.p.kill()
                self.p.communicate()

def make_frame(tag, src, dst):
    return bytes.fromhex(dst+src+"88b5") + tag.ljust(50,b"!")

def exact(raw, expected):
    deadline=time.monotonic()+5
    while time.monotonic()<deadline:
        raw.settimeout(max(.01,deadline-time.monotonic()))
        data,addr=raw.recvfrom(65536)
        if addr[2]==socket.PACKET_OUTGOING: continue
        if data[12:14] != b"\x88\xb5": continue
        assert data==expected,(data.hex(),expected.hex())
        return
    raise AssertionError("missing raw frame")

def quiet_udp(s):
    s.settimeout(.35)
    try:
        data,addr=s.recvfrom(4096)
        raise AssertionError(("unexpected UDP reflection",data,addr))
    except TimeoutError:
        pass
    finally:
        s.settimeout(5)

def smoke(role):
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as udp, socket.socket(socket.AF_PACKET,socket.SOCK_RAW,socket.htons(ETH)) as raw:
        udp.bind(("127.0.0.1",0))
        udp.settimeout(5)
        raw.bind((HOST,ETH))
        # Raw RX must include remote-destination frames, without changing flags
        # of the adapter endpoint. Bind to actual peer MAC for reverse smoke.
        pmac=link(HOST)["address"].replace(":","")
        f1=make_frame(b"v02-"+role.encode()+b"-l2-to-udp","020000020001","ffffffffffff")
        f2=make_frame(b"v02-"+role.encode()+b"-udp-to-l2","020000020002",pmac)
        args=server_args() if role=="server" else ["client","--interface",DEV,"--bind","127.0.0.2:0",
                                                    "--peer",f"127.0.0.1:{udp.getsockname()[1]}"]
        with Adapter(args) as a:
            if role=="server":
                udp.sendto(HELLO,a.local)
                assert udp.recvfrom(4096)==(ACK,a.local)
            else:
                assert udp.recvfrom(4096)==(HELLO,a.local)
                udp.sendto(ACK,a.local)
            a.wait("READY")
            a.wait("DATA_ENABLED")
            assert raw.send(f1)==len(f1)
            got,src=udp.recvfrom(4096)
            assert got==f1 and src==a.local,(got,src)
            udp.sendto(f2,a.local)
            exact(raw,f2)
            quiet_udp(udp)
            summary=a.finish(0,signal.SIGTERM if role=="server" else signal.SIGINT)
            assert summary["tx_frames"]==summary["rx_frames"]==1 and summary["tx_bytes"]==summary["rx_bytes"]==64,summary
            assert summary["hello"]==summary["ack"]==1 and summary["invalid"]==summary["unready_drop"]==0
            assert all(summary[k]==0 for k in ("l2_metadata_drop","l2_truncated_drop","l2_oversize_drop","l2_checksum_drop","l2_gso_drop","l2_vlan_drop","l2_tx_congestion_drop")),summary
            event("EXACT", role=role, direction="l2-to-udp", bytes=len(f1),sha256=hashlib.sha256(f1).hexdigest())
            event("EXACT", role=role, direction="udp-to-l2", bytes=len(f2),sha256=hashlib.sha256(f2).hexdigest())

def runtime_failures():
    for name, change, restore in (
        ("mtu_changed", ("link","set",DEV,"mtu","1350"), ("link","set",DEV,"mtu","1500")),
        ("carrier_lost", ("link","set",HOST,"down"), ("link","set",HOST,"up")),
        ("ipv4_added", ("addr","add","192.0.2.11/24","dev",DEV), ("addr","del","192.0.2.11/24","dev",DEV)),
    ):
        with Adapter(server_args()) as a:
            ip(*change)
            try:
                s=a.finish(1,error="packet link recheck")
                assert s["tx_frames"]==s["rx_frames"]==0
                event("RUNTIME_REJECT", case=name)
            finally:
                ip(*restore)
    # Restore original namespace state by deleting the pair in finally.

def lab():
    setup()
    try:
        admission()
        smoke("server")
        smoke("client")
        event("PASS", case="V02.03")
        runtime_failures()
        event("PASS", case="V02.04")
    finally:
        ip("link","del",DEV)
        assert [x["ifname"] for x in json.loads(ip("-j","link","show"))] == ["lo"]
        event("CLEANUP", remaining=["lo"])
    event("V02_VERDICT", verdict="PASS")

if __name__ == "__main__":
    if len(sys.argv)!=3 or sys.argv[2] not in ("cli","lab"):
        raise SystemExit("usage: test BINARY cli|lab")
    (check_cli if sys.argv[2]=="cli" else lab)()
