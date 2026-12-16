#!/usr/bin/env python3
"""V03: actual native Adapter pair, separate network namespaces, direct UDP."""
import contextlib
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import pwd
import signal
import socket
import subprocess
import sys
import tempfile
import time

# Reuse the proven E07.D06 namespace primitives, not its TAP-only Adapter.
spec = importlib.util.spec_from_file_location("e07_address", Path(__file__).with_name("p07-e07-address.py"))
lab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lab)
C, S, BAD_C, BAD_S, PORT = lab.C, lab.S, lab.BAD_C, lab.BAD_S, lab.PORT
HELLO, ACK = lab.HELLO, lab.ACK
USER = pwd.getpwnam("hy2-tap")
COMBOS = {"V03.01": ("tap", "tap"), "V03.02": ("packet", "tap"),
          "V03.03": ("tap", "packet"), "V03.04": ("packet", "packet")}
COMMON = {"event", "role", "tx_frames", "rx_frames", "tx_bytes", "rx_bytes",
          "hello", "ack", "peer_changes", "invalid", "unready_drop"}
DROPS = ("l2_metadata_drop", "l2_truncated_drop", "l2_oversize_drop",
         "l2_checksum_drop", "l2_gso_drop", "l2_vlan_drop", "l2_tx_congestion_drop")
BIN = CASE = None

def event(name, **kw):
    print(json.dumps(dict(event=name, case=CASE, **kw), sort_keys=True), flush=True)

def setup(pid, dev, addr, alt, backend):
    # Avoid unrelated discovery frames on the dedicated, unnumbered L2 links.
    with lab.inside(pid):
        for n in ("all", "default"):
            Path(f"/proc/sys/net/ipv6/conf/{n}/disable_ipv6").write_text("1\n")
    if backend == "tap":
        return lab.setup(pid, dev, addr, alt)
    with lab.inside(pid):
        lab.ip("link", "set", "lo", "up")
        lab.ip("link", "set", dev, "name", "udp0")
        lab.ip("link", "set", "udp0", "mtu", "1600", "addrgenmode", "none", "up")
        for a in (addr, alt):
            lab.ip("addr", "add", a+"/29", "dev", "udp0")
        lab.ip("link", "add", "l2uplink0", "type", "veth", "peer", "name", "end0")
        for d in ("l2uplink0", "end0"):
            lab.ip("link", "set", d, "mtu", "1500", "addrgenmode", "none", "up")
            subprocess.run(["ethtool", "-K", d, "tx", "off", "tso", "off", "gso", "off", "gro", "off"], check=True)
            features = subprocess.check_output(["ethtool", "-k", d], text=True)
            print(features, flush=True)
            for f in ("tx-checksumming", "tcp-segmentation-offload",
                      "generic-segmentation-offload", "generic-receive-offload"):
                assert f"{f}: off" in features, (d, f)
        assert not lab.ip("-4", "route", "show", "default")
        assert not json.loads(lab.ip("-j", "addr", "show", "dev", "l2uplink0"))[0]["addr_info"]
        link = lab.link("l2uplink0")
        assert link["promiscuity"] == 0 and "master" not in link
        event("TOPOLOGY", backend=backend, ns=lab.nsid(), links=lab.links())
        return link["ifindex"]

def idle(pid, index, backend):
    if backend == "tap":
        lab.idle(pid, index)
    else:
        with lab.inside(pid):
            link = lab.link("l2uplink0")
            assert link["ifindex"] == index and link["promiscuity"] == 0
            assert {"UP", "LOWER_UP"} <= set(link["flags"])

class Adapter(lab.Adapter):
    def __init__(self, pid, role, index, backend, *args):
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
                assert a["interface"] == dev and a["mtu"] == 1500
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

    def finish(self, rc=0, send_signal=signal.SIGTERM, timeout=5):
        if send_signal is not None:
            assert self.proc.poll() is None, self.output()
            self.proc.send_signal(send_signal)
        assert self.proc.wait(timeout=timeout) == rc, self.output()
        if rc == 1:
            assert "control timeout" in self.output(), self.output()
        summaries = self.events("SUMMARY")
        assert len(summaries) == 1, self.output()
        s = summaries[0]
        if self.backend == "tap":
            assert set(s) == COMMON, s
        else:
            assert COMMON <= set(s) and all(s[k] == 0 for k in DROPS), s
            assert s["l2_kernel_rx_packets"] is not None and s["l2_kernel_rx_drops"] == 0, s
        idle(self.pid, self.index, self.backend)
        with lab.udp(self.pid, *self.bind):
            pass
        event("EXIT", role=self.role, backend=self.backend, rc=rc, summary=s)
        return s

def receive(sock, pred, seconds):
    return lab.receive(sock, pred, seconds)

def payload(n, token):
    return lab.frame(n, token)

def ingress(sock, data, expect=True):
    got = receive(sock, lambda b, a: a[2] != socket.PACKET_OUTGOING and b[:14] == data[:14],
                  3 if expect else .45)
    if expect:
        assert got is not None and got[0] == data, ("missing/corrupt frame", data.hex(), got)
    else:
        assert got is None, ("rejected frame delivered", got)

def exchange(tx, rx, n, token, direction, phase):
    data = payload(n, token)
    assert tx.send(data) == n
    ingress(rx, data)
    event("EXACT", direction=direction, phase=phase, bytes=n,
          sha256=hashlib.sha256(data).hexdigest())
    # No copy returned to the source or delivered twice at the destination.
    ingress(tx, data, False)
    ingress(rx, data, False)

def reject(sock, target, sink, token):
    data = payload(64, token)
    assert sock.sendto(data, target) == len(data)
    ingress(sink, data, False)
    event("REJECT", source=sock.getsockname(), target=target, token=token)

def exact_summary(s, tx, rx, tb, rb, *, changes=0, unready=0, invalid=0):
    assert (s["tx_frames"], s["rx_frames"], s["tx_bytes"], s["rx_bytes"]) == (tx, rx, tb, rb), s
    assert s["peer_changes"] == changes and s["unready_drop"] == unready, s
    assert s["invalid"] == invalid, s
    assert s["hello"] >= 1 and s["ack"] >= 1, s

def pre_ready_monitor(pid, backend):
    # Observe the Adapter-facing link, including bridge-originated frames.
    with lab.inside(pid):
        sock = socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(3))
        try:
            sock.bind(("tap0" if backend == "tap" else "l2uplink0", 0))
            return sock
        except BaseException:
            sock.close()
            raise

def pre_ready_frames(sock, backend, expected):
    # TAP delivery to its FD is visible as PACKET_OUTGOING; veth delivery
    # is received ingress. No additional test frames have been sent yet.
    frames = []
    deadline = time.monotonic() + .2
    while time.monotonic() < deadline:
        sock.settimeout(max(.001, deadline-time.monotonic()))
        try:
            data, addr = sock.recvfrom(65535)
        except TimeoutError:
            break
        if (addr[2] == socket.PACKET_OUTGOING) == (backend == "tap"):
            frames.append(data)
    event("PRE_READY_L2", backend=backend, injected_matches=frames.count(expected),
          frames=[dict(bytes=len(b), ethertype=b[12:14].hex(),
                       sha256=hashlib.sha256(b).hexdigest()) for b in frames])
    assert frames.count(expected) == 1, "pre-ready probe not seen exactly once at backend"
    assert all(14 <= len(b) <= 1514 for b in frames), "unexpected pre-ready frame length"
    if backend == "packet":
        assert frames == [expected], "unexpected traffic on dedicated veth"
    return len(frames)

def drop_hello(pid, source, dest):
    # Drop at the receiving server namespace's INPUT hook. OUTPUT drop
    # returns EPERM to sendto(), which is a different failure than silent loss.
    # Only the 8-byte client->server UDP control messages are affected.
    with lab.inside(pid):
        rules = f"""table inet v03 {{
          chain input {{
            type filter hook input priority 0; policy accept;
            iifname "udp0" ip saddr {source[0]} ip daddr {dest[0]} udp sport {source[1]} udp dport {dest[1]} udp length 16 counter drop
          }}
        }}"""
        subprocess.run(["nft", "-f", "-"], input=rules, text=True, check=True)
        print(subprocess.check_output(["nft", "list", "table", "inet", "v03"], text=True), flush=True)

def interop(cp, sp, ci, si, cb, sb):
    with contextlib.ExitStack() as st:
        cr, sr = st.enter_context(lab.raw(cp)), st.enter_context(lab.raw(sp))
        monitor = st.enter_context(pre_ready_monitor(sp, sb))
        server = Adapter(sp, "server", si, sb, "--bind", f"{S}:{PORT}", "--allow-source", C)
        st.callback(server.close)
        assert server.bind == (S, PORT)

        # Before any HELLO, permitted IP data is not a session; disallowed HELLO gets no ACK.
        with lab.udp(cp, BAD_C, PORT) as bad, lab.udp(cp, C) as early:
            bad.sendto(HELLO, server.bind)
            assert receive(bad, lambda b,a: True, .45) is None
            reject(early, server.bind, sr, 1)
            pre_ready_probe = payload(64, 2)
            assert sr.send(pre_ready_probe) == len(pre_ready_probe)
            assert receive(early, lambda b,a: True, .45) is None
            assert not server.events("READY")

        client = Adapter(cp, "client", ci, cb, "--bind", f"{C}:{PORT}", "--peer", f"{S}:{PORT}")
        st.callback(client.close)
        assert client.bind == (C, PORT)
        server.ready(client.bind)
        client.ready(server.bind)
        unready_frames = pre_ready_frames(monitor, sb, pre_ready_probe)
        monitor.close()
        event("FIXED_READY", client=client.bind, server=server.bind)
        exchange(cr, sr, 64, 3, "client-to-server", "fixed")
        exchange(sr, cr, 64, 4, "server-to-client", "fixed")
        # Retain the legacy 1514-byte regression; size/MTU boundaries belong to V04.
        exchange(cr, sr, 1514, 5, "client-to-server", "fixed")
        exchange(sr, cr, 1514, 6, "server-to-client", "fixed")
        for pid, addr, p, target, sink, token in (
                (cp, BAD_C, PORT, server.bind, sr, 7), (cp, C, 0, server.bind, sr, 8),
                (sp, BAD_S, PORT, client.bind, cr, 9), (sp, S, 0, client.bind, cr, 10)):
            with lab.udp(pid, addr, p) as wrong:
                reject(wrong, target, sink, token)
                wrong.sendto(HELLO if pid == cp and addr == BAD_C else ACK, target)
                if addr == BAD_C:
                    assert receive(wrong, lambda b,a: True, .45) is None
                if pid == sp:
                    time.sleep(.15)
        assert not server.events("PEER_CHANGED") and len(client.events("READY")) == 1
        # Reconfirm bidirectional traffic after the rejection cases.
        exchange(cr, sr, 64, 11, "client-to-server", "after-reject")
        exchange(sr, cr, 64, 12, "server-to-client", "after-reject")
        cs = client.finish(send_signal=signal.SIGINT)
        exact_summary(cs, 3, 3, 1642, 1642, invalid=4)

        # Real replacement client with dynamic port; occupy old port, prove it cannot be reused.
        old = st.enter_context(lab.udp(cp, C, PORT))
        dynamic = Adapter(cp, "client", ci, cb, "--peer", f"{S}:{PORT}", "--bind", f"{C}:0")
        st.callback(dynamic.close)
        assert dynamic.bind[0] == C and dynamic.bind[1] not in (0, PORT)
        dynamic.ready(server.bind)
        change = server.wait("PEER_CHANGED", 5)
        assert change["old"] == list(client.bind) and change["new"] == list(dynamic.bind)
        assert len(server.events("READY")) == 1
        event("DYNAMIC_READY", client=dynamic.bind, server=server.bind, change=change)
        reject(old, server.bind, sr, 13)
        exchange(cr, sr, 64, 14, "client-to-server", "dynamic")
        exchange(sr, cr, 64, 15, "server-to-client", "dynamic")
        assert receive(old, lambda b,a: True, .45) is None

        # Stop only client->server control (HELLO). No ACK should arrive as consequence.
        # The two actual Adapters must keep moving data, then independently time out.
        start = time.monotonic()
        drop_hello(sp, dynamic.bind, server.bind)
        time.sleep(max(0, start + 15 - time.monotonic()))
        exchange(cr, sr, 64, 16, "client-to-server", "control-blocked")
        exchange(sr, cr, 64, 17, "server-to-client", "control-blocked")
        ds = dynamic.finish(1, None, 22)
        ss = server.finish(1, None, 5)
        elapsed = time.monotonic()-start
        assert 23 <= elapsed <= 35, elapsed
        exact_summary(ds, 2, 2, 128, 128)
        # server rejected early frame+bad HELLO, both wrong-source data, bad HELLO,
        # same-IP wrong-port ACK, and old-port data. Reconcile pre-ready
        # drop count against the independent Adapter-facing capture.
        exact_summary(ss, 5, 5, 1770, 1770, changes=1, unready=unready_frames, invalid=7)
        assert len(server.events("PEER_CHANGED")) == 1
        with lab.inside(sp):
            rules = json.loads(subprocess.check_output(["nft","-j","list","table","inet","v03"], text=True))
            counters = [e["counter"] for r in rules["nftables"] if "rule" in r
                        for e in r["rule"]["expr"] if "counter" in e]
            assert len(counters) == 1 and counters[0]["packets"] >= 2, rules
            assert ds["hello"] - ds["ack"] == counters[0]["packets"], (ds, counters)
            event("CONTROL_TIMEOUT", elapsed_seconds=round(elapsed,3), client_summary=ds,
                  server_summary=ss, dropped=counters[0])
            subprocess.run(["nft", "delete", "table", "inet", "v03"], check=True)

def main():
    global BIN, CASE
    BIN, parent, expected, CASE = sys.argv[1:]
    cb, sb = COMBOS[CASE]
    assert os.geteuid() == 0 and USER.pw_uid != 0 and USER.pw_gid != 0
    assert lab.nsid() != parent and [x["ifname"] for x in lab.links()] == ["lo"]
    assert hashlib.sha256(Path(BIN).read_bytes()).hexdigest() == expected
    outer = lab.nsid()
    signal.signal(signal.SIGTERM, lab.interrupted)
    signal.signal(signal.SIGINT, lab.interrupted)
    event("START", client=cb, server=sb, sha256=expected)
    with lab.keeper() as cp, lab.keeper() as sp:
        assert os.readlink(f"/proc/{cp}/ns/net") != os.readlink(f"/proc/{sp}/ns/net")
        lab.ip("link", "add", "dtq-c", "type", "veth", "peer", "name", "dtq-s")
        lab.ip("link", "set", "dtq-c", "netns", str(cp))
        lab.ip("link", "set", "dtq-s", "netns", str(sp))
        ci, si = setup(cp,"dtq-c",C,BAD_C,cb), setup(sp,"dtq-s",S,BAD_S,sb)
        interop(cp,sp,ci,si,cb,sb)
        for pid, backend in ((cp,cb),(sp,sb)):
            with lab.inside(pid):
                if backend == "tap":
                    for d in ("tap0", "brp", "br-test"):
                        lab.ip("link","del",d)
                else:
                    lab.ip("link","del","l2uplink0")
                assert {x["ifname"] for x in lab.links()} <= {"lo","udp0"}
    assert lab.nsid() == outer and [x["ifname"] for x in lab.links()] == ["lo"]
    event("PASS", client=cb, server=sb, cleanup=True)

if __name__ == "__main__":
    main()
