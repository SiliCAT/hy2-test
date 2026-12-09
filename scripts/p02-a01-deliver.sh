#!/usr/bin/env bash
# Verify the exact previously qualified artifacts, run A01, remove binaries.
set -Eeuo pipefail
if [[ $# != 3 ]]; then
    echo "Usage: $0 REMOTE:INSTANCE HY2_ZIP DTQ_ZIP" >&2
    exit 2
fi
instance=$1
[[ "$instance" =~ ^[a-zA-Z0-9_-]+:[a-zA-Z0-9_-]+$ ]]
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
printf 'Harness commit: '
git -C "$root" rev-parse HEAD
work=$(mktemp -d /tmp/dtq-a01-delivery.XXXXXXXX)
guest=""
cleanup() {
    local rc=$?
    trap - EXIT
    if [[ -n "$guest" ]]; then
        if incus exec "$instance" -- rm -rf -- "$guest" &&
           incus exec "$instance" -- test ! -e "$guest"; then
            echo "Guest delivery cleanup: PASS"
        else
            echo "Guest delivery cleanup: FAIL ($guest)" >&2
            rc=1
        fi
    fi
    rm -rf -- "$work" || rc=1
    echo "A01 delivery exit: $rc"
    exit "$rc"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
python3 - "$2" "$3" "$work" <<'PY'
import hashlib, io, pathlib, sys, tarfile, zipfile
def sha(data):
    return hashlib.sha256(data).hexdigest()
pairs = (
    (sys.argv[1], "47a7aa4e2e546f8dd624de48e1e8487263238fe1ea9455e4a0c7dce3190caf4c",
     "hysteria-v2.14.0-linux.tar.gz", "bin/hysteria-linux-amd64",
     "eb4d9a6a29a04a6c6324d7e557db37f8b59a1d634df8afedf7e2ce4e2d8e587c", "hysteria"),
    (sys.argv[2], "02292604d4702ca9b98086cfeb1346b46df5df58663f613e6a430a8bff9f858a",
     "dtq-linux-amd64.tar.gz", "bin/dtq",
     "9e6a85234a02ae577c443f973234a6d9b35d8fc19263a14985bc16cb512d6160", "dtq"),
)
for source, zip_hash, tarname, member, binary_hash, name in pairs:
    blob=pathlib.Path(source).read_bytes()
    if sha(blob)!=zip_hash:
        raise SystemExit("ZIP hash mismatch: "+name)
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        if z.testzip() is not None:
            raise SystemExit("ZIP CRC failure: "+name)
        with tarfile.open(fileobj=io.BytesIO(z.read(tarname)),mode="r:gz") as t:
            matches=[m for m in t.getmembers() if m.isfile() and m.name.removeprefix("./")==member]
            if len(matches)!=1:
                raise SystemExit("Unexpected tar member: "+member)
            data=t.extractfile(matches[0]).read()
    if sha(data)!=binary_hash:
        raise SystemExit("Binary hash mismatch: "+name)
    pathlib.Path(sys.argv[3],name).write_bytes(data)
    print(name, "ZIP and binary SHA256: PASS",flush=True)
PY
candidate=$(incus exec "$instance" -- mktemp -d /tmp/dtq-a01-delivery.XXXXXXXX)
[[ "$candidate" =~ ^/tmp/dtq-a01-delivery\.[a-zA-Z0-9]{8}$ ]]
guest=$candidate
for bin in hysteria dtq; do
    incus file push "$work/$bin" "$instance$guest/$bin"
    incus exec "$instance" -- chmod 0755 "$guest/$bin"
done
incus exec "$instance" -- python3 - "$guest/hysteria" "$guest/dtq" \
    < "$root/scripts/p02-a01.py"
