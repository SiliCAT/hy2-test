#!/usr/bin/env bash
# N06.S: native startup/lifecycle regression; temporary resources only.
set -Eeuo pipefail
trap 'rc=$?; printf "FAIL: line %s (RC=%s): %s\n" "$LINENO" "$rc" "$BASH_COMMAND" >&2' ERR
A=${DTQ_CLIENT:?set DTQ_CLIENT to the client Incus instance}
B=${DTQ_SERVER:?set DTQ_SERVER to the server Incus instance}
UA=${DTQ_UNDERLAY_CLIENT:?set DTQ_UNDERLAY_CLIENT}
UB=${DTQ_UNDERLAY_SERVER:?set DTQ_UNDERLAY_SERVER}
BIN=/usr/local/libexec/hy2-dtq
CFG=/etc/hy2-dtq/config.yaml
SCENARIO=${1:?scenario: client-first, server-first, client-timeout, server-timeout, peer-change}
case "$SCENARIO" in
    client-first|server-first|client-timeout|server-timeout|peer-change) ;;
    *) echo "FAIL: unknown scenario $SCENARIO"; exit 1 ;;
esac
PROFILE_A=official
PROFILE_B=official
RESEARCH_SHA=eb4d9a6a29a04a6c6324d7e557db37f8b59a1d634df8afedf7e2ce4e2d8e587c
OFFICIAL_SHA=fc25edff9948708cb00a4ff01f3bccde677660aca050133bb1ad46c6860362d2
profile() {
    case "$1" in
        research) printf '%s %s\n' hysteria "$RESEARCH_SHA" ;;
        official) printf '%s %s\n' hysteria-official-v2.14.0 "$OFFICIAL_SHA" ;;
        *) echo "FAIL: unknown profile $1" >&2; return 1 ;;
    esac
}
PA=$(profile "$PROFILE_A"); PB=$(profile "$PROFILE_B")
read -r HA SHA_A <<< "$PA"
read -r HB SHA_B <<< "$PB"
SRC=${2:?path to hy2-adapter-linux-amd64}
C_SHA=69c549119dd7ea9f4e9383ca05abae4e53ddabeff8566d33a8a10b7ba5c6a97f
[[ "$A" != "$B" ]] || { echo "FAIL: endpoints must differ"; exit 1; }
printf '%s  %s\n' "$C_SHA" "$SRC" | sha256sum -c -
RUN="dtq-n06s-$(date +%s)-$$"
WORK="/tmp/$RUN"
OWN_A=0; OWN_B=0
echo "===== N06.S $SCENARIO: native / native, official HY2 ====="
HS="$RUN-hy-server"; HC="$RUN-hy-client"
AS="$RUN-adapter-server"; AC="$RUN-adapter-client"
OLD_AS="$RUN-adapter-server"; OLD_AC="$RUN-adapter-client"; OLD_HC="$RUN-hy-client"
RA="$RUN-raw-a"; RB="$RUN-raw-b"
EA="$RUN-echo-a"; EB="$RUN-echo-b"

logs() { incus exec "$1" -- journalctl -u "$2.service" --no-pager -o cat; }
stop() { incus exec "$1" -- systemctl stop "$2.service" 2>/dev/null || true; }
cleanup() {
    stop "$A" "$AC"; stop "$B" "$AS"
    stop "$A" "$RA"; stop "$B" "$RB"
    stop "$A" "$EA"; stop "$B" "$EB"
    stop "$A" "$HC"; stop "$B" "$HS"
    stop "$A" "$OLD_AC"; stop "$B" "$OLD_AS"; stop "$A" "$OLD_HC"
}
release_resources() {
    local rc=0 host own
    for side in A B; do
        if [[ $side == A ]]; then host=$A; own=$OWN_A
        else host=$B; own=$OWN_B; fi
        if (( own )); then
            incus exec "$host" -- rm -rf -- "$WORK" || rc=1
        fi
    done
    return "$rc"
}
on_exit() {
    rc=$?
    trap - EXIT
    cleanup
    if (( rc != 0 )); then
        echo "FAIL: N06.S $SCENARIO (RC=$rc); diagnostic journals"
        for pair in "$A $HC" "$B $HS" "$A $AC" "$B $AS" "$A $OLD_AC" "$B $OLD_AS" "$A $OLD_HC" "$A $RA" "$B $RB" "$A $EA" "$B $EB"; do
            read -r host unit <<< "$pair"
            echo "===== $host / $unit ====="
            logs "$host" "$unit" || true
        done
    fi
    release_resources || rc=1
    if [[ "$(identity "$A")" != "$IA" || "$(identity "$B")" != "$IB" ]]; then
        echo 'FAIL: original identity differs after cleanup' >&2
        rc=1
    fi
    exit "$rc"
}
start() {
    local host=$1 unit=$2; shift 2
    incus exec "$host" -- systemd-run --unit="$unit" \
        --property=RuntimeMaxSec=180s --property=TimeoutStopSec=5s "$@"
}
wait_log() {
    local host=$1 unit=$2 marker=$3 out i
    for ((i=0;i<64;i++)); do
        out=$(logs "$host" "$unit" 2>/dev/null || true)
        case "$marker" in
            RAW_READY|ECHO_READY|ECHO_PASS)
                if grep -Fxq -- "$marker" <<< "$out"; then return 0; fi ;;
            *)
                if grep -Fq -- "$marker" <<< "$out"; then return 0; fi ;;
        esac
        sleep 0.25
    done
    echo "FAIL: $unit missing $marker" >&2; return 1
}
wait_udp() {
    local host=$1 port=$2 i
    for ((i=0;i<40;i++)); do
        if incus exec "$host" -- sh -c 'test -n "$(ss -H -lun "sport = :$1")"' sh "$port"; then return 0; fi
        sleep 0.25
    done
    echo "FAIL: UDP port $port not ready on $host" >&2; return 1
}
preflight() {
    incus exec "$1" -- bash -s -- "$2" "$3" "$4" "$5" <<'EOF'
set -Eeuo pipefail
trap 'rc=$?; printf "FAIL: remote preflight line %s (RC=%s): %s\n" "$LINENO" "$rc" "$BASH_COMMAND" >&2' ERR
cd /usr/local/libexec/hy2-dtq
printf '%s  %s\n' \
    3e39cb888249cb78ccdfc0ebd5e38c407339c1bc1b9ccc97ddfdb4e62a65bbe2 adapter.py \
    "$4" "$3" \
    eb4d9a6a29a04a6c6324d7e557db37f8b59a1d634df8afedf7e2ce4e2d8e587c hysteria |
    sha256sum -c -
"./$3" version
openssl x509 -checkend 300 -noout -in /etc/hy2-dtq/cert.pem
ip -4 -o address show dev br-test | grep -F " $1/30 "
ip -4 route get "$2" | grep -F 'dev eth1'
ip -json link show master br-test | jq -e 'map(.ifname)==["tap0"]'
ip -details -json link show dev tap0 | jq -e '.[0] | .mtu==1500 and .master=="br-test" and .linkinfo.info_data.persist==true and .linkinfo.info_data.user=="hy2-tap" and (.flags|index("UP")!=null) and (.flags|index("LOWER_UP")==null)'
for p in 19000 19001 19002 19003 19100; do
    test -z "$(ss -H -uan "sport = :$p")" || { echo "UDP conflict: $p"; exit 1; }
done
test -z "$(ss -H -ltn 'sport = :19100')" || { echo 'TCP conflict: 19100'; exit 1; }
id hy2-tap
EOF
}
identity() {
    incus exec "$1" -- bash -c '
        set -euo pipefail
        for dev in br-test tap0 eth1; do
            ip -details -json link show dev "$dev" | jq -c ".[0] | {ifindex,address,mtu,master,kind:.linkinfo.info_kind,persist:.linkinfo.info_data.persist,user:.linkinfo.info_data.user}"
        done
        cd /etc/systemd/network
        sha256sum 30-hy2-*.netdev 30-hy2-*.network 30-hy2-bridge.network.d/50-overlay-address.conf /etc/hy2-dtq/config.yaml
    '
}
check_adapter() {
    incus exec "$1" -- bash -s -- "$2" <<'EOF'
set -euo pipefail
pid=$(systemctl show -p MainPID --value "$1.service")
test "$pid" -gt 0
uid=$(id -u hy2-tap)
awk -v uid="$uid" '
/^Uid:/ {print; if($2!=uid || $3!=uid || $4!=uid || $5!=uid) exit 1; u=1}
/^Cap(Prm|Eff|Amb):/ {print; if($2 !~ /^0+$/) exit 1; n++}
END {if(!u || n!=3) exit 1}
' "/proc/$pid/status"
ip -details -json link show dev tap0 | jq -e '.[0] | (.flags|index("LOWER_UP")!=null) and .linkinfo.info_slave_data.state=="forwarding"'
ip -json link show dev br-test | jq -e '.[0].flags|index("LOWER_UP")!=null'
EOF
}
RAW=$(cat <<'PY'
import hashlib, socket, sys, time
mode, mac, label = sys.argv[1:]
frame = b'\xff'*6 + bytes.fromhex(mac.replace(':','')) + b'\x88\xb5' + hashlib.shake_256(('DTQ L04.02.03 '+label).encode()).digest(1500)
assert len(frame) == 1514
with socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(3)) as s:
    s.bind(('br-test',0))
    if mode == 'tx':
        assert s.send(frame) == len(frame)
        print('RAW_TX',label,len(frame),hashlib.sha256(frame).hexdigest(),flush=True)
    else:
        print('RAW_READY',flush=True)
        end = time.monotonic()+8
        while True:
            remaining = end-time.monotonic()
            if remaining <= 0: raise TimeoutError('RAW frame missing')
            s.settimeout(remaining)
            data, addr = s.recvfrom(65535)
            if addr[2] == socket.PACKET_OUTGOING or data[:14] != frame[:14]: continue
            assert data == frame, (len(data),len(frame))
            print('RAW_PASS',label,len(data),hashlib.sha256(data).hexdigest(),flush=True)
            break
PY
)
ECHO=$(cat <<'PY'
import socket, sys, hashlib
mode, local, remote = sys.argv[1:]
port=19100
data=hashlib.shake_256(b'DTQ L04.02.03 TCP UDP').digest(1200)
def readn(s,n):
    b=bytearray()
    while len(b)<n:
        chunk=s.recv(n-len(b))
        if not chunk: raise EOFError('short TCP data')
        b.extend(chunk)
    return bytes(b)
if mode=='server':
    with socket.socket() as t, socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as u:
        t.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        t.bind((local,port)); t.listen(1); t.settimeout(10)
        u.bind((local,port)); u.settimeout(10)
        print('ECHO_READY',flush=True)
        c,peer=t.accept()
        with c:
            c.settimeout(5); assert peer[0]==remote
            received=readn(c,len(data)); assert received==data; c.sendall(received)
        received,peer=u.recvfrom(65535); assert peer[0]==remote and received==data
        assert u.sendto(received,peer)==len(data)
        print('ECHO_PASS',flush=True)
else:
    with socket.socket() as t:
        t.bind((local,0)); t.settimeout(5); t.connect((remote,port)); t.sendall(data)
        assert readn(t,len(data))==data
        print('TCP_PASS',local,remote,len(data),flush=True)
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as u:
        u.bind((local,0)); u.settimeout(5); u.connect((remote,port)); u.send(data)
        assert u.recv(65535)==data
        print('UDP_PASS',local,remote,len(data),flush=True)
PY
)
mac() { incus exec "$1" -- bash -o pipefail -c 'ip -json link show dev br-test | jq -er ".[0].address"'; }
raw_test() {
    local src=$1 dst=$2 unit=$3 label=$4 m
    m=$(mac "$src")
    start "$dst" "$unit" /usr/bin/python3 -u -c "$RAW" rx "$m" "$label"
    wait_log "$dst" "$unit" RAW_READY
    incus exec "$src" -- /usr/bin/python3 -u -c "$RAW" tx "$m" "$label"
    wait_log "$dst" "$unit" "RAW_PASS $label 1514"
    logs "$dst" "$unit"
}
echo_test() {
    local src=$1 dst=$2 unit=$3 srcip=$4 dstip=$5
    start "$dst" "$unit" /usr/bin/python3 -u -c "$ECHO" server "$dstip" "$srcip"
    wait_log "$dst" "$unit" ECHO_READY
    incus exec "$src" -- /usr/bin/python3 -u -c "$ECHO" client "$srcip" "$dstip"
    wait_log "$dst" "$unit" ECHO_PASS
    logs "$dst" "$unit"
}

echo '===== Preflight ====='
command -v incus >/dev/null || { echo 'FAIL: Workspace01 missing incus' >&2; exit 1; }
for host in "$A" "$B"; do
    echo "===== Required tools: $host ====="
    incus exec "$host" -- bash -c '
        for cmd in jq ip ss openssl python3 systemd-run systemctl journalctl; do
            command -v "$cmd" >/dev/null || { echo "FAIL: missing $cmd" >&2; exit 1; }
        done
    '
done
echo "===== Preflight: $A ====="
preflight "$A" 198.18.0.1 "$UB" "$HA" "$SHA_A"
echo "===== Preflight: $B ====="
preflight "$B" 198.18.0.2 "$UA" "$HB" "$SHA_B"
IA=$(identity "$A"); IB=$(identity "$B")
for host in "$A" "$B"; do
    incus exec "$host" -- bash -s -- "$WORK" <<'EOF'
set -euo pipefail
test ! -e "$1"
test ! -L "$1"
EOF
done
trap on_exit EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
for side in A B; do
    if [[ $side == A ]]; then host=$A; else host=$B; fi
    incus exec "$host" -- mkdir -m 0755 "$WORK"
    if [[ $side == A ]]; then OWN_A=1; else OWN_B=1; fi
    incus file push "$SRC" "$host$WORK/hy2-adapter"
    incus exec "$host" -- bash -s -- "$WORK" "$C_SHA" <<'EOF'
set -euo pipefail
chown root:root "$1/hy2-adapter"
chmod 0755 "$1/hy2-adapter"
printf '%s  %s\n' "$2" "$1/hy2-adapter" | sha256sum -c -
test "$(uname -m)" = x86_64
"$1/hy2-adapter" --help
EOF
done
# Create a separate client configuration; do not expose credentials or edit the original.
incus exec "$A" -- python3 - "$CFG" "$WORK/client.yaml" <<'PY'
import os, re, sys
src, dst = sys.argv[1:]
with open(src) as f:
    text = f.read()
pattern = r"(?m)^udpForwarding:\s*\n  - listen: 127\.0\.0\.1:19002\s*\n    remote: 127\.0\.0\.1:19003\s*\n    timeout: 60s\s*\Z"
m = re.search(pattern, text)
assert m is not None, "unexpected frozen client forwarding config; no modification made"
assert len(re.findall(r"(?m)^udpForwarding:", text)) == 1
new = "udpForwarding:\n  - listen: 127.0.0.1:19002\n    remote: 127.0.0.1:19002\n    timeout: 60s\n"
with os.fdopen(os.open(dst, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
    f.write(text[:m.start()] + new)
print(new, end="")
PY

echo '===== Start Original HY2 ====='
start "$B" "$HS" "$BIN/$HB" server -c "$CFG"
wait_udp "$B" 19000
start "$A" "$HC" "$BIN/$HA" client -c "$WORK/client.yaml"
wait_udp "$A" 19002

start_adapter() {
    local side=$1 host unit
    if [[ $side == server ]]; then host=$B; unit=$AS; else host=$A; unit=$AC; fi
    start "$host" "$unit" --property=User=hy2-tap --property=Group=hy2-tap \
        --property=CapabilityBoundingSet= --property=AmbientCapabilities= \
        --property=NoNewPrivileges=yes --property=Restart=no \
        "$WORK/hy2-adapter" "$side" --tap tap0 --port 19002
    wait_log "$host" "$unit" '"event": "TAP_ATTACHED"'
    check_adapter "$host" "$unit"
    incus exec "$host" -- bash -s -- "$unit" "$WORK/hy2-adapter" <<'EOF'
set -euo pipefail
pid=$(systemctl show -p MainPID --value "$1.service")
test "$(readlink "/proc/$pid/exe")" = "$2"
EOF
    logs "$host" "$unit" | grep '^{' | incus exec "$host" -- jq -es --arg role "$side" '
        map(select(.event=="TAP_ATTACHED")) |
        length==1 and .[0].role==$role and .[0].tap=="tap0" and
        .[0].bind[0]=="127.0.0.1" and
        (if $role=="client" then .[0].bind[1]>0 and .[0].bind[1]!=19002
         else .[0].bind[1]==19002 end)'
}
no_ready() {
    local host=$1 unit=$2 out
    out=$(logs "$host" "$unit")
    if grep -Fq '"event": "DATA_ENABLED"' <<< "$out"; then
        echo "FAIL: unexpectedly ready without opposite Adapter"; return 1
    fi
}
await_timeout() {
    local host=$1 unit=$2 state i
    for ((i=0;i<170;i++)); do
        state=$(incus exec "$host" -- systemctl show -p ActiveState --value "$unit.service")
        [[ $state != failed ]] || break
        sleep .25
    done
    test "$state" = failed
    incus exec "$host" -- systemctl show -p Result -p ExecMainCode -p ExecMainStatus "$unit.service"
    test "$(incus exec "$host" -- systemctl show -p ExecMainStatus --value "$unit.service")" = 1
    test "$(incus exec "$host" -- systemctl show -p Result --value "$unit.service")" = exit-code
    no_ready "$host" "$unit"
    logs "$host" "$unit" | grep -Fx 'control timeout'
    logs "$host" "$unit" | grep '^{' | incus exec "$host" -- jq -es '
        map(select(.event=="SUMMARY")) | length==1 and
        .[0].tx_frames==0 and .[0].rx_frames==0 and .[0].ack==0'
    logs "$host" "$unit" | grep -F '"event": "SUMMARY"'
    incus exec "$host" -- bash -o pipefail -c 'ip -details -json link show dev tap0 | jq -e '"'"'.[0] | .linkinfo.info_data.persist==true and .master=="br-test" and (.flags|index("LOWER_UP")==null)'"'"''
    incus exec "$host" -- systemctl reset-failed "$unit.service"
    echo "PASS: timeout exit 1; Persistent TAP retained"
}
echo '===== N06.S independent Adapter start ====='
case "$SCENARIO" in
    client-first|server-first)
        if [[ $SCENARIO == client-first ]]; then first=client; second=server; host=$A; unit=$AC
        else first=server; second=client; host=$B; unit=$AS; fi
        start_adapter "$first"
        sleep 12
        incus exec "$host" -- systemctl is-active --quiet "$unit.service"
        no_ready "$host" "$unit"
        echo 'PASS: first Adapter remains active but not ready after 12 seconds'
        start_adapter "$second"
        ;;
    client-timeout|server-timeout)
        if [[ $SCENARIO == client-timeout ]]; then first=client; host=$A; unit=$AC
        else first=server; host=$B; unit=$AS; fi
        start_adapter "$first"
        await_timeout "$host" "$unit"
        test "$(identity "$A")" = "$IA"; test "$(identity "$B")" = "$IB"
        if [[ $first == client ]]; then AC="$RUN-adapter-client-gen2"; else AS="$RUN-adapter-server-gen2"; fi
        echo '===== Explicit new Adapter generation ====='
        start_adapter server
        start_adapter client
        ;;
    peer-change)
        start_adapter server
        start_adapter client
        ;;
esac
wait_log "$A" "$AC" '"event": "DATA_ENABLED"'
wait_log "$B" "$AS" '"event": "DATA_ENABLED"'
logs "$A" "$AC"; logs "$B" "$AS"
check_adapter "$A" "$AC"; check_adapter "$B" "$AS"
if [[ $SCENARIO == peer-change ]]; then
    echo '===== HY2 client restart; keep both Adapter processes ====='
    pid_a=$(incus exec "$A" -- systemctl show -p MainPID --value "$AC.service")
    pid_b=$(incus exec "$B" -- systemctl show -p MainPID --value "$AS.service")
    stop "$A" "$HC"
    HC="$RUN-hy-client-gen2"
    start "$A" "$HC" "$BIN/$HA" client -c "$WORK/client.yaml"
    wait_udp "$A" 19002
    if wait_log "$B" "$AS" '"event": "PEER_CHANGED"'; then
        logs "$B" "$AS" | grep '^{' | incus exec "$B" -- jq -es '
            map(select(.event=="PEER_CHANGED")) | length>=1 and
            all(.[]; .old[0]=="127.0.0.1" and .new[0]=="127.0.0.1" and .old[1]!=.new[1])'
        echo 'PASS: dynamic peer change observed'
    else
        echo 'OBSERVATION: no PEER_CHANGED marker; actual source-port change not established'
    fi
    test "$(incus exec "$A" -- systemctl show -p MainPID --value "$AC.service")" = "$pid_a"
    test "$(incus exec "$B" -- systemctl show -p MainPID --value "$AS.service")" = "$pid_b"
    check_adapter "$A" "$AC"; check_adapter "$B" "$AS"
fi

echo '===== Bidirectional raw Ethernet (1514 B) ====='
raw_test "$A" "$B" "$RB" "$RUN-A-B"
raw_test "$B" "$A" "$RA" "$RUN-B-A"

echo '===== ARP and IPv4 MTU1500 ====='
for side in A B; do
    if [[ $side == A ]]; then host=$A; dst=198.18.0.2; else host=$B; dst=198.18.0.1; fi
    incus exec "$host" -- ip -4 route get "$dst"
    incus exec "$host" -- ip neigh del "$dst" dev br-test 2>/dev/null || true
    incus exec "$host" -- ping -4 -I br-test -M do -s 1472 -c 3 -W 2 "$dst"
    incus exec "$host" -- ip -json neigh show to "$dst" dev br-test | incus exec "$host" -- jq -e 'length==1 and .[0].lladdr!=null and (.[0].state|any(.=="REACHABLE" or .=="STALE" or .=="DELAY" or .=="PROBE"))'
done

echo '===== TCP and UDP over Overlay ====='
echo_test "$A" "$B" "$EB" 198.18.0.1 198.18.0.2
echo_test "$B" "$A" "$EA" 198.18.0.2 198.18.0.1
check_adapter "$A" "$AC"; check_adapter "$B" "$AS"
test "$(identity "$A")" = "$IA"; test "$(identity "$B")" = "$IB"

echo '===== Stop adapters and inspect counters ====='
incus exec "$A" -- systemctl is-active --quiet "$HC.service"
incus exec "$B" -- systemctl is-active --quiet "$HS.service"
incus exec "$A" -- systemctl is-active --quiet "$AC.service"
incus exec "$B" -- systemctl is-active --quiet "$AS.service"
incus exec "$A" -- systemctl stop "$AC.service"
incus exec "$B" -- systemctl stop "$AS.service"
for pair in "$A $AC" "$B $AS"; do
    read -r host unit <<< "$pair"
    wait_log "$host" "$unit" '"event": "SUMMARY"'
    out=$(logs "$host" "$unit"); printf '%s\n' "$out"
    printf '%s\n' "$out" | grep '^{' | incus exec "$host" -- jq -es 'map(select(.event=="SUMMARY")) | length==1 and .[0].tx_frames>0 and .[0].rx_frames>0 and .[0].tx_bytes>=1514 and .[0].rx_bytes>=1514'
done
logs "$A" "$HC"; logs "$B" "$HS"
cleanup

echo '===== Cleanup and device identity ====='
for host in "$A" "$B"; do
    incus exec "$host" -- bash -s <<'EOF'
set -euo pipefail
for p in 19000 19001 19002 19003 19100; do test -z "$(ss -H -uan "sport = :$p")"; done
test -z "$(ss -H -ltn 'sport = :19100')"
for i in $(seq 1 20); do
    if ip -json link show dev tap0 | jq -e '.[0].flags|index("LOWER_UP")==null' >/dev/null && ip -json link show dev br-test | jq -e '.[0].flags|index("LOWER_UP")==null' >/dev/null; then break; fi
    sleep .2
done
ip -details -json link show dev tap0 | jq -e '.[0] | .linkinfo.info_data.persist==true and .master=="br-test" and (.flags|index("UP")!=null) and (.flags|index("LOWER_UP")==null) and .linkinfo.info_slave_data.state=="disabled"'
ip -json link show master br-test | jq -e 'map(.ifname)==["tap0"]'
ip -json link show dev br-test | jq -e '.[0].flags|index("LOWER_UP")==null'
EOF
done
test "$(identity "$A")" = "$IA"; test "$(identity "$B")" = "$IB"
release_resources
OWN_A=0; OWN_B=0
test "$(identity "$A")" = "$IA"; test "$(identity "$B")" = "$IB"
trap - EXIT INT TERM
echo "PASS: N06.S $SCENARIO"
