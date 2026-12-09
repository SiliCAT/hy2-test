#!/usr/bin/env bash
# B07.01–03 and read-only resource survey for B07.04.
# Run from an Incus management shell; never installs a service.
set -Eeuo pipefail
export LC_ALL=C
if [[ $# != 2 ]]; then
    echo "Usage: $0 REMOTE:INSTANCE ARTIFACT.zip" >&2
    exit 2
fi
instance=$1
[[ "$instance" =~ ^[a-zA-Z0-9_-]+:[a-zA-Z0-9_-]+$ ]]
remote=${instance%%:*}
name=${instance#*:}
archive=$2
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
for cmd in incus python3 sha256sum grep mktemp; do command -v "$cmd" >/dev/null; done
work=$(mktemp -d /tmp/hy2-b07.XXXXXXXX)
guest=
cleanup() {
    local rc=$?
    trap - EXIT
    if [[ -n "$guest" ]]; then
        if incus exec "$instance" -- rm -rf -- "$guest" &&
           incus exec "$instance" -- test ! -e "$guest"; then
            echo "Guest cleanup: PASS"
        else
            echo "Guest cleanup: FAIL ($guest)" >&2
            rc=1
        fi
    fi
    rm -rf -- "$work" || rc=1
    echo "B07 preflight exit: $rc"
    exit "$rc"
}
trap cleanup EXIT

echo "===== B07.01: Environment identity ====="
date -u +%FT%TZ
printf 'Harness commit: '
git -C "$root" rev-parse HEAD
# Use selected API fields only; do not print raw config or cloud-init.
incus query "$remote:/1.0" | python3 -c '
import json,sys
j=json.load(sys.stdin); j=j.get("metadata",j); e=j.get("environment",{})
print(json.dumps({k:e.get(k) for k in ("server_version","kernel","kernel_version","kernel_architecture","server_os","server_os_version")},indent=2))
'
incus query "$remote:/1.0/instances/$name" | python3 -c '
import json,sys
j=json.load(sys.stdin); j=j.get("metadata",j)
c=j.get("expanded_config",j.get("config",{}))
keys=("volatile.base_image","security.privileged","security.nesting","security.guestapi","linux.kernel_modules","limits.cpu","limits.cpu.allowance","limits.memory","limits.memory.enforce","limits.memory.swap")
out={k:c.get(k) for k in keys}
out["raw.lxc_present"]=bool(c.get("raw.lxc"))
out["instance_type"]=j.get("type")
out["architecture"]=j.get("architecture")
out["status"]=j.get("status")
out["profiles"]=j.get("profiles")
print(json.dumps(out,indent=2))
if j.get("status")!="Running" or j.get("type")!="container":
    raise SystemExit("Target must be a running container")
'
incus exec "$instance" -- bash -s <<'GUEST'
set -euo pipefail
uname -srmo
cat /etc/os-release
test "$(uname -m)" = x86_64
cloud-init status --long
for f in /run/reboot-required /run/reboot-needed; do
    if [ -e "$f" ]; then echo "Reboot pending: $f" >&2; exit 1; fi
done
echo "Reboot markers: absent"
echo "===== B07.04: Read-only resource survey ====="
nproc
grep -m1 '^model name' /proc/cpuinfo || true
grep -E '^(MemTotal|MemAvailable|SwapTotal|SwapFree):' /proc/meminfo
grep -E '^(CapEff|NoNewPrivs|Seccomp|Seccomp_filters):' /proc/self/status
for f in /proc/sys/net/core/{rmem_default,rmem_max,wmem_default,wmem_max} /proc/sys/net/ipv4/udp_mem /proc/sys/net/ipv4/udp_rmem_min /proc/sys/net/ipv4/udp_wmem_min; do
    if [ -r "$f" ]; then printf '%s=' "$f"; cat "$f"; else printf '%s=unavailable\n' "$f"; fi
done
ip -j link show | python3 -c 'import json,sys; print(json.dumps([{k:x.get(k) for k in ("ifname","mtu","operstate")} for x in json.load(sys.stdin)],indent=2))'
python3 - <<'PY'
import os, pathlib, posixpath
p=pathlib.Path
raw=p("/proc/self/cgroup").read_text().splitlines()
print("self cgroup:",raw)
paths=[x.split(":",2)[2] for x in raw if x.startswith("0::")]
fields=("cpu.max","cpu.stat","cpuset.cpus.effective","memory.max","memory.high","memory.current","memory.peak","memory.events","memory.swap.max","pids.max","pids.current")
matches=[]
if len(paths)==1:
    cg=paths[0]
    for line in p("/proc/self/mountinfo").read_text().splitlines():
        left,right=line.split(" - ",1)
        if right.split()[0]!="cgroup2": continue
        mount_root, mountpoint=left.split()[3:5]
        if mount_root=="/": rel=cg.lstrip("/")
        elif cg==mount_root: rel=""
        elif cg.startswith(mount_root.rstrip("/")+"/"): rel=cg[len(mount_root):].lstrip("/")
        else: continue
        target=p(mountpoint)/rel
        try:
            if str(os.getpid()) in (target/"cgroup.procs").read_text().split():
                matches.append((target,p(mountpoint)))
        except OSError: pass
if not matches:
    print("cgroup scope: UNVERIFIED; do not attribute root statistics to experiment")
else:
    target,top=matches[0]
    print("cgroup scope: verified own PID",target)
    cur=target
    while True:
        print("==",cur,"==")
        for f in fields:
            try: print(f, (cur/f).read_text().strip().replace("\n","; "))
            except OSError: print(f,"unavailable")
        if cur==top or cur.parent==cur: break
        cur=cur.parent
    print("Only visible ancestors surveyed; host-side limits may be hidden.")
PY
GUEST
echo "B07.01: collection complete (review required)"

echo "===== B07.02: Pinned artifact verification ====="
# No extraction of untrusted paths. The outer hash is a repository-pinned
# reference, not just the SHA256SUMS shipped inside the same artifact.
python3 - "$archive" "$root/configs/p00-artifact.sha256" "$work" <<'PY'
import hashlib,io,pathlib,sys,tarfile,zipfile
archive,lock,work=map(pathlib.Path,sys.argv[1:])
expected={n:h for h,n in (line.split(None,1) for line in lock.read_text().splitlines())}
def sha(b): return hashlib.sha256(b).hexdigest()
def verify(data,key):
    if sha(data)!=expected[key]: raise SystemExit("Hash mismatch: "+key)
    print(key+": OK")
blob=archive.read_bytes()
verify(blob,"github-actions-artifact-16258009559.zip")
with zipfile.ZipFile(io.BytesIO(blob)) as z:
    if z.testzip() is not None: raise SystemExit("ZIP CRC failure")
    tarname="hysteria-v2.14.0-linux.tar.gz"
    packed=z.read(tarname)
    verify(packed,tarname)
    with tarfile.open(fileobj=io.BytesIO(packed),mode="r:gz") as t:
        members={}
        for m in t.getmembers():
            n=m.name.removeprefix("./")
            if m.isfile():
                if n in members: raise SystemExit("Duplicate tar member")
                members[n]=m
        def read(n): return t.extractfile(members[n]).read()
        rows=read("SHA256SUMS").decode().splitlines()
        seen=set()
        for row in rows:
            h,n=row.split("  ",1); n=n.removeprefix("./")
            if n in seen or sha(read(n))!=h: raise SystemExit("Internal manifest mismatch: "+n)
            seen.add(n)
        if len(seen)!=17 or seen!=set(members)-{"SHA256SUMS"}:
            raise SystemExit("Unexpected manifest membership")
        print("Internal SHA256SUMS: 17/17 PASS")
        for arch in ("amd64","arm64"):
            n="bin/hysteria-linux-"+arch
            verify(read(n),n)
            if members[n].mode & 0o777 != 0o755: raise SystemExit("Unexpected executable mode")
        print(read("source.txt").decode(),end="")
        (work/"hysteria").write_bytes(read("bin/hysteria-linux-amd64"))
PY

# A new private temporary directory is the only guest-side write.
candidate=$(incus exec "$instance" -- mktemp -d /tmp/hy2-b07.XXXXXXXX)
[[ "$candidate" =~ ^/tmp/hy2-b07\.[a-zA-Z0-9]{8}$ ]]
guest=$candidate
incus file push "$work/hysteria" "$instance$guest/hysteria"
incus exec "$instance" -- chmod 0755 "$guest" "$guest/hysteria"
incus exec "$instance" -- sha256sum "$guest/hysteria" | tee "$work/guest.sha256"
grep -Eq '^eb4d9a6a29a04a6c6324d7e557db37f8b59a1d634df8afedf7e2ce4e2d8e587c[[:space:]]' "$work/guest.sha256"
echo "B07.02: PASS"

echo "===== B07.03: Unprivileged version/help ====="
incus exec "$instance" --user 65534 --group 65534 -- timeout 10s "$guest/hysteria" version | tee "$work/version.txt"
grep -Eq '^Version:[[:space:]]+v2\.14\.0$' "$work/version.txt"
grep -Eq '^CommitHash:[[:space:]]+c2b181e0b0e72b077e4b0b7297735af14d1f9929$' "$work/version.txt"
grep -Eq '^Toolchain:[[:space:]]+go1\.26\.12 linux/amd64$' "$work/version.txt"
grep -Eq '^Architecture:[[:space:]]+amd64$' "$work/version.txt"
incus exec "$instance" --user 65534 --group 65534 -- timeout 10s "$guest/hysteria" --help
echo "B07.03: PASS (version/help only)"
echo "B07.04: survey only; resource policy pending"
echo "B07.05: parameter review pending"
echo "B07 preflight: EXECUTION COMPLETE"
