#!/usr/bin/env bash
# Deploy frozen HY2/Adapter and run exactly one lifecycle case.
set -Eeuo pipefail
if [[ $# != 3 ]]; then
    echo "Usage: $0 REMOTE:INSTANCE HY2_ZIP L01|L02.01|L02.02|L02.03|L03.01.01|L03.01.02|L03.02|L03.03|L03.02.01|L03.02.02|L03.02.03|L03.02.04" >&2
    exit 2
fi
instance=$1
case_id=$3
case "$case_id" in L01|L02.01|L02.02|L02.03|L03.01.01|L03.01.02|L03.02|L03.03|L03.02.01|L03.02.02|L03.02.03|L03.02.04) ;; *) exit 2;; esac
[[ "$instance" =~ ^[a-zA-Z0-9_-]+:[a-zA-Z0-9_-]+$ ]]
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
printf 'Harness commit: '
git -C "$root" rev-parse HEAD
adapter="$root/prototypes/external-tap/adapter.py"
runner="$root/scripts/p07-external-tap-lifecycle.py"
hash=$(sha256sum "$adapter")
hash=${hash%% *}
[[ "$hash" == 77f5edea27d39a9bcafc7117e91151ae87d165179600e82e9c4a081bdfcd440b ]]
sha256sum "$adapter" "$runner"
work=$(mktemp -d /tmp/dtq-external-delivery.XXXXXXXX)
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
    echo "P07 delivery exit: $rc"
    exit "$rc"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
python3 - "$2" "$work/hysteria" <<'PY'
import hashlib,io,pathlib,sys,tarfile,zipfile
blob=pathlib.Path(sys.argv[1]).read_bytes()
if hashlib.sha256(blob).hexdigest()!="47a7aa4e2e546f8dd624de48e1e8487263238fe1ea9455e4a0c7dce3190caf4c":
    raise SystemExit("HY2 ZIP hash mismatch")
with zipfile.ZipFile(io.BytesIO(blob)) as z:
    if z.testzip() is not None:
        raise SystemExit("ZIP CRC failure")
    with tarfile.open(fileobj=io.BytesIO(z.read("hysteria-v2.14.0-linux.tar.gz")),mode="r:gz") as t:
        matches=[m for m in t.getmembers() if m.isfile() and m.name.removeprefix("./")=="bin/hysteria-linux-amd64"]
        if len(matches)!=1:
            raise SystemExit("unexpected tar member")
        data=t.extractfile(matches[0]).read()
if hashlib.sha256(data).hexdigest()!="eb4d9a6a29a04a6c6324d7e557db37f8b59a1d634df8afedf7e2ce4e2d8e587c":
    raise SystemExit("HY2 binary hash mismatch")
pathlib.Path(sys.argv[2]).write_bytes(data)
print("Original HY2 ZIP/binary SHA256: PASS",flush=True)
PY
candidate=$(incus exec "$instance" -- mktemp -d /tmp/dtq-external-delivery.XXXXXXXX)
[[ "$candidate" =~ ^/tmp/dtq-external-delivery\.[a-zA-Z0-9]{8}$ ]]
guest=$candidate
incus file push "$work/hysteria" "$instance$guest/hysteria"
incus file push "$adapter" "$instance$guest/adapter.py"
incus exec "$instance" -- chmod 0755 "$guest/hysteria"
incus exec "$instance" -- python3 - "$guest/hysteria" "$guest/adapter.py" "$hash" "$case_id" < "$runner"
