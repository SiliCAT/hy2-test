#!/usr/bin/env python3
"""V01 isolated Linux AF_PACKET primitive experiment; no Adapter/HY2."""
import contextlib
import ctypes
import errno
import hashlib
import json
import os
import pathlib
import pwd
import socket
import struct
import subprocess
import sys
import time

ETH = 0x88B5
ALL = 0x0003
SOL_PACKET, ADD_MEMBERSHIP, MR_PROMISC = 263, 1, 1
AUXDATA, IGNORE_OUTGOING, STATISTICS = 8, 23, 6
CSUMNOTREADY, VLAN_VALID, GSO_TCP = 8, 16, 256
OUTGOING, OTHERHOST = 4, 3
R1 = bytes.fromhex("020000000101")
R2 = bytes.fromhex("020000000102")
UNKNOWN = bytes.fromhex("020000000199")
BCAST = b"\xff" * 6
MCAST = bytes.fromhex("01005e010203")
USER = "hy2-v01"
PEER_IP, ADAPTER_IP = "192.0.2.1", "192.0.2.2"
GEN_IP, VIRTUAL_IP = "198.51.100.1", "198.51.100.2"
PORT = 19003
CAP_NET_RAW = 13
TIMEOUT = 4


def log(event, **fields):
    print(json.dumps(dict(event=event, **fields), sort_keys=True), flush=True)


def command(*args):
    return subprocess.check_output(args, text=True).strip()


def ip(*args):
    return command("ip", *args)


def link(dev):
    return json.loads(ip("-d", "-j", "link", "show", "dev", dev))[0]


def nsid():
    return os.readlink("/proc/self/ns/net")


@contextlib.contextmanager
def inside(pid):
    with open("/proc/self/ns/net", "rb") as orig, open(f"/proc/{pid}/ns/net", "rb") as dest:
        os.setns(dest.fileno(), 0)
        try:
            yield
        finally:
            os.setns(orig.fileno(), 0)


@contextlib.contextmanager
def keeper():
    p = subprocess.Popen(["unshare", "--net", "--", "sleep", "180"])
    try:
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            assert p.poll() is None, "keeper exited"
            if os.readlink(f"/proc/{p.pid}/ns/net") != nsid():
                break
            time.sleep(.02)
        else:
            raise AssertionError("keeper not isolated")
        yield p.pid
    finally:
        if p.poll() is None:
            p.terminate()
            try:
                p.wait(timeout=3)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
        log("KEEPER_REAPED", pid=p.pid)


def up(dev, mtu):
    ip("link", "set", dev, "mtu", str(mtu), "addrgenmode", "none", "up")


def setup(pid):
    assert [x["ifname"] for x in json.loads(ip("-j", "link", "show"))] == ["lo"], "outer netns not fresh"
    ip("link", "set", "lo", "up")
    ip("link", "add", "br-test", "type", "bridge", "stp_state", "0", "mcast_snooping", "0")
    ip("link", "add", "hostp", "type", "veth", "peer", "name", "l2uplink0")
    ip("link", "add", "genp", "type", "veth", "peer", "name", "gen0")
    ip("link", "add", "spyp", "type", "veth", "peer", "name", "spy0")
    ip("link", "add", "labudp", "type", "veth", "peer", "name", "udp0")
    ip("link", "set", "l2uplink0", "netns", str(pid))
    ip("link", "set", "udp0", "netns", str(pid))
    for dev in ("hostp", "genp", "spyp"):
        ip("link", "set", dev, "master", "br-test")
    for dev in ("br-test", "hostp", "genp", "spyp", "gen0", "spy0"):
        up(dev, 1500)
    up("labudp", 1600)
    ip("addr", "add", PEER_IP + "/29", "dev", "labudp")
    ip("addr", "add", GEN_IP + "/24", "dev", "gen0")
    ip("neigh", "replace", VIRTUAL_IP, "lladdr", R1.hex(":"), "nud", "permanent", "dev", "gen0")
    with inside(pid):
        ip("link", "set", "lo", "up")
        up("l2uplink0", 1500)
        up("udp0", 1600)
        ip("addr", "add", ADAPTER_IP + "/29", "dev", "udp0")
        child = link("l2uplink0")
        assert child["linkinfo"]["info_kind"] == "veth"
        assert child["mtu"] == 1500 and "LOWER_UP" in child["flags"]
        assert "master" not in child
        assert not json.loads(ip("-j", "addr", "show", "dev", "l2uplink0"))[0]["addr_info"]
        assert link("udp0")["mtu"] == 1600
        assert not ip("-4", "route", "show", "default")
        log("CHILD_TOPOLOGY", ns=nsid(), links=json.loads(ip("-d", "-j", "link", "show")),
            addresses=json.loads(ip("-j", "addr", "show")))
    assert not ip("-4", "route", "show", "default")
    assert {x["ifname"] for x in json.loads(ip("-j", "link", "show", "master", "br-test"))} == {"hostp", "genp", "spyp"}
    assert link("hostp")["mtu"] == 1500 and link("labudp")["mtu"] == 1600
    assert "master" not in link("labudp")
    log("OUTER_TOPOLOGY", ns=nsid(), links=json.loads(ip("-d", "-j", "link", "show")))
    log("PASS", case="V01.01")


def cleanup():
    for dev in ("hostp", "genp", "spyp", "labudp", "br-test"):
        if any(x["ifname"] == dev for x in json.loads(ip("-j", "link", "show"))):
            ip("link", "del", dev)
    assert [x["ifname"] for x in json.loads(ip("-j", "link", "show"))] == ["lo"]
    log("OUTER_CLEAN", ns=nsid())


class CapHeader(ctypes.Structure):
    _fields_ = [("version", ctypes.c_uint32), ("pid", ctypes.c_int)]


class CapData(ctypes.Structure):
    _fields_ = [("effective", ctypes.c_uint32), ("permitted", ctypes.c_uint32), ("inheritable", ctypes.c_uint32)]


libc = ctypes.CDLL(None, use_errno=True)
libc.prctl.argtypes = [ctypes.c_int, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong]
libc.prctl.restype = ctypes.c_int
libc.capset.argtypes = [ctypes.POINTER(CapHeader), ctypes.POINTER(CapData)]
libc.capset.restype = ctypes.c_int


def prctl(option, arg=0):
    if libc.prctl(option, arg, 0, 0, 0) != 0:
        raise OSError(ctypes.get_errno(), "prctl")


def caps(mask):
    h = CapHeader(0x20080522, 0)
    data = (CapData * 2)()
    data[0].effective = data[0].permitted = mask
    if libc.capset(ctypes.byref(h), data) != 0:
        raise OSError(ctypes.get_errno(), "capset")


def identity():
    keys = ("Uid", "Gid", "CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb", "NoNewPrivs")
    return {k: v.strip() for line in pathlib.Path("/proc/self/status").read_text().splitlines()
            if ":" in line for k, v in [line.split(":", 1)] if k in keys}


def privilege_init():
    u = pwd.getpwnam(USER)
    prctl(8, 1)  # PR_SET_KEEPCAPS
    os.setgroups([])
    os.setgid(u.pw_gid)
    os.setuid(u.pw_uid)
    caps(1 << CAP_NET_RAW)
    prctl(8, 0)
    prctl(38, 1)  # PR_SET_NO_NEW_PRIVS
    p = identity()
    assert os.geteuid() == u.pw_uid != 0
    assert int(p["CapEff"], 16) == int(p["CapPrm"], 16) == 1 << CAP_NET_RAW
    return p


def privilege_drop():
    prctl(47, 4)  # PR_CAP_AMBIENT_CLEAR_ALL
    caps(0)
    p = identity()
    assert all(int(p[k], 16) == 0 for k in ("CapEff", "CapPrm", "CapInh", "CapAmb"))
    assert p["NoNewPrivs"] == "1"
    try:
        s = socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(ALL))
    except OSError as exc:
        assert exc.errno in (errno.EPERM, errno.EACCES)
        return p, exc.errno
    else:
        s.close()
        raise AssertionError("new raw socket possible after drop")


def packet_socket(dev, protocol=ALL, ignore=False, promisc=False):
    s = socket.socket(socket.AF_PACKET, socket.SOCK_RAW, 0)
    try:
        s.setsockopt(SOL_PACKET, AUXDATA, 1)
        if ignore:
            s.setsockopt(SOL_PACKET, IGNORE_OUTGOING, 1)
        s.bind((dev, protocol))
        if promisc:
            s.setsockopt(SOL_PACKET, ADD_MEMBERSHIP,
                         struct.pack("=iHH8s", socket.if_nametoindex(dev), MR_PROMISC, 0, b""))
        return s
    except BaseException:
        s.close()
        raise


def recv_one(s, capacity, seconds):
    s.settimeout(seconds)
    buf = bytearray(capacity)
    n, anc, flags, addr = s.recvmsg_into([buf], socket.CMSG_SPACE(20), socket.MSG_TRUNC)
    aux = [struct.unpack("=IIIHHHH", b[:20]) for level, typ, b in anc
           if level == SOL_PACKET and typ == AUXDATA and len(b) >= 20]
    assert len(aux) == 1, "missing PACKET_AUXDATA"
    return dict(data=bytes(buf[:min(n, capacity)]).hex(), length=n, flags=flags,
                ifname=addr[0], pkttype=addr[2], aux=list(aux[0]))


def send_frame(s, dev, data):
    assert s.sendto(data, (dev, ALL, 0, 1, data[:6])) == len(data)


def matches(frame, prefix):
    return bytes.fromhex(frame["data"]).startswith(bytes.fromhex(prefix))


def receive(s, prefix, capacity=1515, seconds=TIMEOUT, filter_out=True):
    deadline = time.monotonic() + seconds
    outgoing = 0
    while time.monotonic() < deadline:
        try:
            r = recv_one(s, capacity, max(.005, deadline - time.monotonic()))
        except TimeoutError:
            break
        if filter_out and r["pkttype"] == OUTGOING:
            if matches(r, prefix):
                outgoing += 1
            continue
        if matches(r, prefix):
            r["outgoing_filtered"] = outgoing
            return r
    return dict(timeout=True, outgoing_filtered=outgoing)


def worker(pid, fd, ignore):
    with open(f"/proc/{pid}/ns/net", "rb") as dest:
        os.setns(dest.fileno(), 0)
    ctl = socket.socket(fileno=fd)
    with ctl, ctl.makefile("rwb", buffering=0) as channel:
        def reply(**kw):
            channel.write(json.dumps(kw).encode() + b"\n")

        before = privilege_init()
        with packet_socket("l2uplink0", ignore=ignore, promisc=True) as raw, socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp:
            udp.bind((ADAPTER_IP, 0))
            udp.settimeout(TIMEOUT)
            after, denied = privilege_drop()
            reply(ready=True, before=before, after=after, denied_errno=denied, ns=nsid(),
                  ignore=ignore, fd=raw.fileno(), ifindex=socket.if_nametoindex("l2uplink0"))
            while line := channel.readline():
                req = json.loads(line)
                if req["op"] == "stop":
                    reply(stopped=True)
                    return
                if req["op"] == "send":
                    send_frame(raw, "l2uplink0", bytes.fromhex(req["data"]))
                    reply(sent=True)
                elif req["op"] == "receive":
                    r = receive(raw, req["prefix"], req.get("capacity", 1515),
                                req.get("seconds", TIMEOUT), req.get("filter", True))
                    if req.get("echo") and not r.get("timeout"):
                        data = bytes.fromhex(r["data"])
                        udp.sendto(data, (PEER_IP, PORT))
                        response, address = udp.recvfrom(4096)
                        assert response == data and address == (PEER_IP, PORT)
                        r["udp_echo"] = True
                    reply(**r)
                elif req["op"] == "stats":
                    reply(stats=list(struct.unpack("=II", raw.getsockopt(SOL_PACKET, STATISTICS, 8))))
                else:
                    raise AssertionError("unknown command")


class Worker:
    def __init__(self, pid, ignore):
        self.pid = pid
        with inside(pid):
            self.baseline = link("l2uplink0")["promiscuity"]
        self.parent, child = socket.socketpair()
        self.parent.settimeout(10)
        try:
            self.p = subprocess.Popen([sys.executable, os.path.abspath(__file__), "--worker", str(pid),
                                       str(child.fileno()), str(int(ignore))], pass_fds=(child.fileno(),))
        finally:
            child.close()
        self.channel = self.parent.makefile("rwb", buffering=0)
        try:
            ready = self.read()
            assert ready["ready"] and ready["ignore"] == ignore and ready["ns"] != nsid()
            log("WORKER_READY", **ready)
            with inside(pid):
                assert link("l2uplink0")["promiscuity"] == self.baseline + 1
        except BaseException:
            self.close(kill=True)
            raise

    def request(self, **req):
        self.channel.write(json.dumps(req).encode() + b"\n")

    def read(self):
        line = self.channel.readline()
        assert line, f"worker exited rc={self.p.poll()}"
        return json.loads(line)

    def call(self, **req):
        self.request(**req)
        return self.read()

    def close(self, kill=False):
        try:
            if self.p.poll() is None:
                if kill:
                    self.p.terminate()
                else:
                    assert self.call(op="stop")["stopped"]
                rc = self.p.wait(timeout=5)
                assert rc == (-15 if kill else 0), f"worker exit {rc}"
        finally:
            if self.p.poll() is None:
                self.p.kill()
                self.p.wait()
            self.channel.close()
            self.parent.close()
        with inside(self.pid):
            assert link("l2uplink0")["promiscuity"] == self.baseline
        log("MEMBERSHIP_RELEASED", killed=kill, baseline=self.baseline)


def frame(src, dst, size, token):
    header = dst + src + struct.pack("!H", ETH)
    return header + hashlib.shake_256(str(token).encode()).digest(size - 14)


def exact(r, data, case, pkttype=None):
    assert not r.get("timeout"), (case, r)
    assert bytes.fromhex(r["data"]) == data and r["length"] == len(data), (case, r)
    assert not r["flags"] & (socket.MSG_TRUNC | socket.MSG_CTRUNC), (case, r)
    assert r["aux"][1:3] == [len(data), len(data)], (case, r)
    if pkttype is not None:
        assert r["pkttype"] == pkttype, (case, r)
    log("EXACT", case=case, bytes=len(data), sha256=hashlib.sha256(data).hexdigest(),
        pkttype=r["pkttype"], ifname=r["ifname"], aux=r["aux"])


def udp_ip_checksum(data, proto):
    assert data[12:14] == b"\x08\x00" and data[23] == proto
    ihl = (data[14] & 15) * 4
    total = int.from_bytes(data[16:18], "big")
    assert len(data) >= 14 + total
    ip_header = data[14:14+ihl]
    payload = data[14+ihl:14+total]
    pseudo = data[26:34] + bytes((0, proto)) + struct.pack("!H", len(payload))

    def valid(buf):
        if len(buf) % 2:
            buf += b"\x00"
        n = sum(struct.unpack(f"!{len(buf)//2}H", buf))
        while n >> 16:
            n = (n & 65535) + (n >> 16)
        return n == 65535

    return valid(ip_header), valid(pseudo + payload)


def offloads(dev, pid=None):
    cm = inside(pid) if pid is not None else contextlib.nullcontext()
    with cm:
        out = command("ethtool", "-k", dev)
    log("OFFLOAD_FEATURES", dev=dev, namespace="child" if pid else "outer", output=out)
    return out


def offload_set(dev, state, pid=None):
    cm = inside(pid) if pid is not None else contextlib.nullcontext()
    with cm:
        # Each feature result is observable. A fixed feature is not silently treated as changed.
        for name in ("tx", "tso", "gso", "gro"):
            p = subprocess.run(["ethtool", "-K", dev, name, state], text=True, capture_output=True)
            log("OFFLOAD_SET", dev=dev, feature=name, state=state, rc=p.returncode,
                output=(p.stdout + p.stderr).strip())
    return offloads(dev, pid)


def generate_ip(w, proto, token, strict):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM if proto == 17 else socket.SOCK_STREAM) as s:
        s.bind((GEN_IP, 0))
        local_port = s.getsockname()[1]
        dst_port = 20000 + token
        if proto == 17:
            payload = hashlib.shake_256(str(token).encode()).digest(1472)
            s.sendto(payload, (VIRTUAL_IP, dst_port))
        else:
            s.setblocking(False)
            assert s.connect_ex((VIRTUAL_IP, dst_port)) in (errno.EINPROGRESS, errno.EWOULDBLOCK)
        # Match the MAC and EtherType, then validate exact flow and protocol; only one
        # outstanding flow is created at a time. Drain any previous TCP retransmit.
        deadline = time.monotonic() + TIMEOUT
        while time.monotonic() < deadline:
            r = w.call(op="receive", prefix=(R1 + GEN_MAC + b"\x08\x00").hex(),
                       seconds=max(.01, deadline - time.monotonic()))
            assert not r.get("timeout"), (proto, token, r)
            data = bytes.fromhex(r["data"])
            ihl = (data[14] & 15) * 4
            if data[23] != proto or struct.unpack_from("!HH", data, 14+ihl) != (local_port, dst_port):
                continue
            ip_ok, transport_ok = udp_ip_checksum(data, proto)
            assert ip_ok
            status = r["aux"][0]
            if proto == 17:
                assert data[14+ihl+8:14+ihl+8+1472] == payload and len(data) == 1514
            if strict:
                assert transport_ok and not status & (CSUMNOTREADY | GSO_TCP | VLAN_VALID), (proto, status, transport_ok)
                assert not r["flags"] & (socket.MSG_TRUNC | socket.MSG_CTRUNC)
            # An invalid transport checksum is acceptable only if metadata identifies pending checksum work.
            elif not transport_ok:
                assert status & CSUMNOTREADY, (proto, status, transport_ok)
            log("CHECKSUM", phase="off" if strict else "default", proto=proto, bytes=len(data),
                status=status, checksum_not_ready=bool(status & CSUMNOTREADY),
                ip_valid=ip_ok, transport_valid=transport_ok, sha256=hashlib.sha256(data).hexdigest())
            return
        raise AssertionError("IP flow not received")


def fdb_has(mac):
    deadline = time.monotonic() + 1
    while True:
        rows = json.loads(command("bridge", "-j", "fdb", "show", "br", "br-test"))
        entries = [x for x in rows if x.get("mac") == mac.hex(":")]
        if any(x.get("ifname", x.get("dev")) == "hostp" and "self" not in x.get("flags", []) for x in entries):
            log("FDB_LEARNED", mac=mac.hex(":"), entries=entries)
            return True
        if time.monotonic() >= deadline:
            log("FDB_NOT_LEARNED", mac=mac.hex(":"), rows=rows,
                text=command("bridge", "fdb", "show", "br", "br-test"))
            return False
        time.sleep(.02)


def primitive(pid):
    global GEN_MAC
    GEN_MAC = bytes.fromhex(link("gen0")["address"].replace(":", ""))
    with packet_socket("gen0", ETH, ignore=True, promisc=True) as gen, \
         packet_socket("spy0", ETH, ignore=True, promisc=True) as spy, \
         socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as echo:
        echo.bind((PEER_IP, PORT))
        echo.settimeout(TIMEOUT)
        w = Worker(pid, True)
        try:
            for token, mac in enumerate((R1, R2), 1):
                data = frame(mac, GEN_MAC, 1514 if token == 2 else 64, token)
                assert w.call(op="send", data=data.hex())["sent"]
                exact(receive(gen, data[:14].hex()), data, f"remote_tx_{token}")
                assert fdb_has(mac), mac.hex(":")
            for token, dst, pkttype in ((3, R1, OTHERHOST), (4, R2, OTHERHOST),
                                         (5, UNKNOWN, OTHERHOST), (6, BCAST, 1), (7, MCAST, 2)):
                data = frame(GEN_MAC, dst, 1514 if token == 4 else 64, token)
                send_frame(gen, "gen0", data)
                if token == 4:
                    w.request(op="receive", prefix=data[:14].hex(), echo=True)
                    received, address = echo.recvfrom(4096)
                    assert received == data and address[0] == ADAPTER_IP
                    echo.sendto(received, address)
                    r = w.read()
                    assert r["udp_echo"]
                    log("UDP_ECHO", bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
                else:
                    r = w.call(op="receive", prefix=data[:14].hex())
                exact(r, data, f"local_rx_{token}", pkttype)
                # With learned destination, other port must not see the test frame.
                if token in (3, 4):
                    assert receive(spy, data[:14].hex(), seconds=.25).get("timeout")
                elif token == 5:
                    exact(receive(spy, data[:14].hex()), data, "unknown_flood")
            log("PASS", case="V01.02", fdb=[R1.hex(":"), R2.hex(":")])
            # A different socket in the adapter namespace generates a local outgoing frame.
            with inside(pid):
                injector = packet_socket("l2uplink0", ETH)
            with injector:
                data = frame(R1, GEN_MAC, 64, 8)
                send_frame(injector, "l2uplink0", data)
                r = w.call(op="receive", prefix=data[:14].hex(), seconds=.35, filter=False)
                assert r.get("timeout"), r
                exact(receive(gen, data[:14].hex()), data, "ignore_outgoing_peer_delivery")
            log("IGNORE_OUTGOING_PASS")
            # Exact truncation: real len despite deliberately short recv buffer.
            data = frame(GEN_MAC, R1, 1514, 9)
            send_frame(gen, "gen0", data)
            r = w.call(op="receive", prefix=data[:14].hex(), capacity=64)
            assert r["length"] == len(data) and r["flags"] & socket.MSG_TRUNC
            assert bytes.fromhex(r["data"]) == data[:64]
            log("TRUNCATION_PASS", true_length=r["length"], copied=64, flags=r["flags"], aux=r["aux"])
            for dev, ns in (("gen0", None), ("hostp", None), ("l2uplink0", pid)):
                offloads(dev, ns)
            for proto, token in ((17, 11), (6, 12)):
                generate_ip(w, proto, token, False)
            # Keep source-side default offloads; qualify the dedicated veth boundary.
            offload_set("hostp", "off")
            offload_set("l2uplink0", "off", pid)
            for proto, token in ((17, 13), (6, 14)):
                generate_ip(w, proto, token, True)
            stats = w.call(op="stats")["stats"]
            assert stats[0] >= 1 and stats[1] == 0
            log("PACKET_STATS", packets=stats[0], drops=stats[1], second_read=w.call(op="stats")["stats"])
        finally:
            w.close()
        # Force fallback path with native outgoing capture enabled, then user's filter.
        w = Worker(pid, False)
        try:
            with inside(pid):
                injector = packet_socket("l2uplink0", ETH)
            with injector:
                data = frame(R2, GEN_MAC, 64, 15)
                send_frame(injector, "l2uplink0", data)
                exact(w.call(op="receive", prefix=data[:14].hex(), filter=False), data, "fallback_observed", OUTGOING)
                data = frame(R2, GEN_MAC, 64, 16)
                send_frame(injector, "l2uplink0", data)
                r = w.call(op="receive", prefix=data[:14].hex(), seconds=.35)
                assert r.get("timeout") and r["outgoing_filtered"] == 1, r
            log("PASS", case="V01.03", fallback_filtered=r["outgoing_filtered"])
            # Privilege drop verified at Worker startup. Exercise that worker's raw receive + send again.
            data = frame(GEN_MAC, R2, 64, 17)
            send_frame(gen, "gen0", data)
            exact(w.call(op="receive", prefix=data[:14].hex()), data, "post_drop_rx", OTHERHOST)
            data = frame(R2, GEN_MAC, 64, 18)
            assert w.call(op="send", data=data.hex())["sent"]
            # drain any older token with same Ethernet header: require exact token in matching prefix
            exact(receive(gen, data.hex()), data, "post_drop_tx")
        finally:
            w.close(kill=True)
        log("PASS", case="V01.04")


def main():
    assert os.geteuid() == 0
    assert [x["ifname"] for x in json.loads(ip("-j", "link", "show"))] == ["lo"], "must use fresh outer netns"
    log("ENV", uname=command("uname", "-a"), iproute=command("ip", "-V"),
        ethtool=command("ethtool", "--version"), python=sys.version, ns=nsid())
    with keeper() as pid:
        try:
            setup(pid)
            primitive(pid)
        finally:
            cleanup()
    log("V01_VERDICT", verdict="PASS")


if __name__ == "__main__":
    if len(sys.argv) == 5 and sys.argv[1] == "--worker":
        worker(int(sys.argv[2]), int(sys.argv[3]), bool(int(sys.argv[4])))
    elif len(sys.argv) == 1:
        main()
    else:
        raise SystemExit(2)
