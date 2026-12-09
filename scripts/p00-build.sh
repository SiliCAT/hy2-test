#!/usr/bin/env bash
# B01-B05: qualify one pinned upstream without changing its production source.
set -Eeuo pipefail
export LC_ALL=C TZ=UTC

if [[ $# != 2 ]]; then
    echo "Usage: $0 hysteria|sing-quic OUTPUT_DIRECTORY" >&2
    exit 2
fi
component=$1
case "$component" in
    hysteria|sing-quic) ;;
    *) echo "Unknown component: $component" >&2; exit 2 ;;
esac

root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
# shellcheck source=../configs/p00-sources.sh
source "$root/configs/p00-sources.sh"
expected_go=$(<"$root/.go-version")
mkdir -p "$2"
out=$(cd -- "$2" && pwd)
evidence="$out/evidence"
dist="$out/dist"
mkdir -p "$evidence" "$dist"
test ! -e "$evidence/stages.tsv"
test -z "$(ls -A "$dist")"
printf 'stage\tstate\tutc\n' > "$evidence/stages.tsv"

work=$(mktemp -d "${RUNNER_TEMP:-/tmp}/hy2-p00.XXXXXXXX")
src="$work/source"
stage=INIT

event() {
    printf '%s\t%s\t%s\n' "$stage" "$1" "$(date -u +%FT%TZ)" |
        tee -a "$evidence/stages.tsv"
}
begin() { stage=$1; event START; }
finish() { event PASS; }

# Qualification only: allow added checksums and lossless workspace checksum deduplication.
# Retain exact added lines for review before freezing the final build baseline.
audit_checksums() {
    local phase=$1
    shift
    git status --porcelain=v1 --untracked-files=all | tee "$evidence/source-status-$phase.txt"
    git diff HEAD -- | tee "$evidence/source-diff-$phase.patch"
    python3 - "$phase" "$evidence" "$@" <<'PY'
import base64
import pathlib
import re
import subprocess
import sys

phase, evidence, *files = sys.argv[1:]
root = pathlib.Path(evidence)
allowed = {p for p in files if p.endswith(".sum")}
changed = set(subprocess.check_output(["git", "diff", "--name-only", "-z", "HEAD"]).decode().rstrip("\0").split("\0")) - {""}
untracked = subprocess.check_output(["git", "ls-files", "--others", "--exclude-standard", "-z"])
if changed - allowed or untracked:
    raise SystemExit(f"Unexpected source/manifest changes: {sorted(changed - allowed)}; untracked={untracked!r}")

def parse(data, name):
    entries = {}
    for line in data.decode("utf-8").splitlines():
        fields = line.split()
        if len(fields) != 3 or not re.fullmatch(r"h1:[A-Za-z0-9+/]{43}=", fields[2]):
            raise SystemExit(f"{name}: invalid checksum line: {line!r}")
        if len(base64.b64decode(fields[2][3:], validate=True)) != 32:
            raise SystemExit(f"{name}: invalid hash length")
        key = tuple(fields[:2])
        if key in entries and entries[key] != fields[2]:
            raise SystemExit(f"{name}: conflicting checksum for {key}")
        entries[key] = fields[2]
    return entries

report = []
deduplicated = []
# go.work.sum supplements the member modules' go.sum files. Only allow a
# redundant workspace line to disappear if an identical checksum remains
# in a tracked member go.sum both before and after the Go commands.
member_sums = [p for p in files if p.endswith("/go.sum")]
member_before = {
    p: parse(subprocess.check_output(["git", "show", f"HEAD:{p}"]), p)
    for p in member_sums
}
member_after = {p: parse(pathlib.Path(p).read_bytes(), p) for p in member_sums}
for name in files:
    original = subprocess.check_output(["git", "show", f"HEAD:{name}"])
    current = pathlib.Path(name).read_bytes()
    if name not in allowed:
        if current != original:
            raise SystemExit(f"{name}: immutable manifest changed")
        continue
    before, after = parse(original, name), parse(current, name)
    for key, checksum in before.items():
        if after.get(key) == checksum:
            continue
        if key in after:
            raise SystemExit(f"{name}: replaced checksum for {key}")
        copies = [
            p for p in member_sums
            if member_before[p].get(key) == checksum
            and member_after[p].get(key) == checksum
        ]
        if name != "go.work.sum" or not copies:
            raise SystemExit(f"{name}: removed checksum without identical retained member copy for {key}")
        deduplicated.append(f"{name}\t{key[0]} {key[1]} {checksum}\t{','.join(copies)}")
    for key in sorted(after.keys() - before.keys()):
        report.append(f"{name}\t{key[0]} {key[1]} {after[key]}")
    snapshot = root / f"checksums-{phase}" / name
    snapshot.parent.mkdir(parents=True, exist_ok=True)
    snapshot.write_bytes(current)
output = "\n".join(report) + ("\n" if report else "")
(root / f"checksum-additions-{phase}.tsv").write_text(output, encoding="utf-8")
print(output, end="")
removed = "\n".join(deduplicated) + ("\n" if deduplicated else "")
(root / f"checksum-deduplicated-{phase}.tsv").write_text(removed, encoding="utf-8")
print(removed, end="")
print(f"Checksum audit {phase}: {len(report)} additive entries; {len(deduplicated)} redundant workspace entries removed; no source, manifest version, or checksum value changes")
PY
}

cleanup() {
    rc=$?
    trap - EXIT
    set +e
    if [[ -d "$src/.git" ]]; then
        git -C "$src" status --porcelain=v1 --untracked-files=all > "$evidence/source-status-final.txt"
        git -C "$src" diff HEAD -- > "$evidence/source-diff-final.patch"
    fi
    if (( rc != 0 )); then
        event FAIL
    fi
    # Go module directories are intentionally read-only; use the Go cleanup API.
    if [[ -d "$work/modcache" ]]; then
        (cd "$work"; GOWORK=off go clean -modcache) > "$evidence/cache-cleanup.txt" 2>&1
        clean_rc=$?
        if (( clean_rc != 0 )); then
            echo "go clean -modcache failed: $clean_rc" >&2
            # The path is the private mktemp directory created by this script.
            chmod -R u+w -- "$work/modcache"
        fi
    fi
    if ! rm -rf -- "$work"; then
        echo "Temporary directory cleanup failed: $work" >&2
        if (( rc == 0 )); then rc=1; stage=CLEANUP; event FAIL; fi
    fi
    printf '%s\n' "$rc" > "$evidence/exit-code.txt"
    exit "$rc"
}
trap cleanup EXIT

export GOTOOLCHAIN=local GOENV=off GOFLAGS=-mod=readonly
export GOOS=linux GOARCH=amd64 CGO_ENABLED=0 GOAMD64=v1 GOARM64=v8.0
export GOPROXY=https://proxy.golang.org,direct GOSUMDB=sum.golang.org
export GOPRIVATE= GONOPROXY= GONOSUMDB= GOINSECURE=
export GOMODCACHE="$work/modcache" GOCACHE="$work/gocache"
unset GOEXPERIMENT

case "$component" in
    hysteria)
        url=$HY_REPO
        commit=$HY_COMMIT
        ;;
    sing-quic)
        url=$SING_REPO
        commit=$SING_COMMIT
        ;;
esac

begin B01
git init -q "$src"
git -C "$src" remote add origin "$url"
if [[ "$component" == hysteria ]]; then
    git -C "$src" fetch --no-tags --depth=1 origin "refs/tags/$HY_TAG:refs/tags/$HY_TAG"
    test "$(git -C "$src" rev-parse "refs/tags/$HY_TAG")" = "$HY_TAG_OBJECT"
    test "$(git -C "$src" rev-parse "refs/tags/$HY_TAG^{commit}")" = "$commit"
else
    git -C "$src" fetch --no-tags --depth=1 origin "$commit"
    test "$(git -C "$src" rev-parse FETCH_HEAD)" = "$commit"
fi
git -C "$src" checkout --detach "$commit"
cd "$src"
test "$(git rev-parse HEAD)" = "$commit"
test -z "$(git status --porcelain=v1 --untracked-files=all)"
{
    printf 'component=%s\nsource=%s\ncommit=%s\n' "$component" "$url" "$commit"
    printf 'research_commit=%s\n' "$(git -C "$root" rev-parse HEAD)"
    if [[ "$component" == hysteria ]]; then
        printf 'tag=%s\ntag_object=%s\n' "$HY_TAG" "$HY_TAG_OBJECT"
    fi
    printf 'utc=%s\n' "$(date -u +%FT%TZ)"
    git log -1 --format='upstream_commit_date=%cI'
} > "$evidence/source.txt"

if [[ "$component" == hysteria ]]; then
    depfiles=(go.work go.work.sum app/go.mod app/go.sum core/go.mod core/go.sum extras/go.mod extras/go.sum)
    export GOWORK="$src/go.work"
else
    depfiles=(go.mod go.sum)
    export GOWORK=off
fi
sha256sum "${depfiles[@]}" > "$evidence/dependencies-before.sha256"
finish

begin B02
test "$(go env GOVERSION)" = "go$expected_go"
test "$(go env GOHOSTOS)/$(go env GOHOSTARCH)" = linux/amd64
go version | tee "$evidence/go-version.txt"
uname -a > "$evidence/runner.txt"
cat /etc/os-release >> "$evidence/runner.txt"
for arch in amd64 arm64; do
    GOARCH="$arch" go env -json GOVERSION GOHOSTOS GOHOSTARCH GOOS GOARCH GOAMD64 GOARM64 CGO_ENABLED GOTOOLCHAIN GOFLAGS GOWORK GOMOD GOPROXY GOSUMDB GOEXPERIMENT \
        > "$evidence/go-env-$arch.json"
done
printf 'GOOS=linux\nCGO_ENABLED=0\nGOAMD64=v1\nGOARM64=v8.0\nGOFLAGS=-mod=readonly\n' > "$evidence/build-policy.txt"
finish

begin B03
go mod download -json all > "$evidence/module-download.json-stream"
go mod verify | tee "$evidence/module-verify-initial.txt"
go list -m -json all | jq -s . > "$evidence/module-graph.json"
audit_checksums b03 "${depfiles[@]}"
sha256sum "${depfiles[@]}" > "$evidence/dependencies-qualified.sha256"
# C02: compare with independently verified Run 48247691153.
# Normalize only machine-specific absolute paths; preserve all other graph fields.
python3 - "$evidence" <<'PY'
import json
import pathlib
import sys

root = pathlib.Path(sys.argv[1])
graph = json.loads((root / "module-graph.json").read_text(encoding="utf-8"))
def normalize(value):
    if isinstance(value, dict):
        return {k: normalize(v) for k, v in value.items() if k not in ("Dir", "GoMod")}
    if isinstance(value, list):
        return [normalize(v) for v in value]
    return value

modules = sorted(map(normalize, graph), key=lambda m: m["Path"])
(root / "module-graph-normalized.json").write_text(
    json.dumps(modules, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n",
    encoding="utf-8",
)
(root / "module-versions.tsv").write_text(
    "".join(m["Path"] + "\t" + m.get("Version", "(main)") + "\n" for m in modules),
    encoding="utf-8",
)
PY
lock="$root/configs/p00-locks/$component"
cp "$lock/evidence.sha256" "$evidence/frozen-evidence.sha256"
(cd "$evidence"; sha256sum -c frozen-evidence.sha256)
for name in dependencies-before.sha256 dependencies-qualified.sha256 checksum-additions-b03.tsv checksum-deduplicated-b03.tsv module-versions.tsv; do
    cmp "$lock/$name" "$evidence/$name"
done
echo "Frozen dependency baseline: PASS ($component)"
finish

begin B04
if [[ "$component" == hysteria ]]; then
    packages=(./core/internal/frag ./core/client ./core/server)
else
    packages=(./hysteria2)
fi
go list -json "${packages[@]}" | jq -s '[.[] | {ImportPath, TestGoFiles, XTestGoFiles}]' \
    > "$evidence/test-packages.json"
rc=0
go test -json -count=1 -timeout=5m "${packages[@]}" |
    tee "$evidence/tests.jsonl" || rc=$?
printf '%s\n' "$rc" > "$evidence/test-exit-code.txt"
jq -s '[.[] | select(.Action == "pass" or .Action == "fail" or .Action == "skip") |
    {Package, Test, Action, Elapsed}]' "$evidence/tests.jsonl" > "$evidence/test-summary.json"
test "$rc" -eq 0

if [[ "$component" == hysteria ]]; then
    # Use the upstream release recipe (including its own version metadata).
    printf 'HY_APP_PLATFORMS=linux/amd64,linux/arm64\nHY_APP_VERSION=%s\nHY_APP_COMMIT=%s\npython3 hyperbole.py build -r\n' \
        "${HY_TAG#app/}" "$commit" >> "$evidence/build-policy.txt"
    HY_APP_PLATFORMS=linux/amd64,linux/arm64 \
    HY_APP_VERSION="${HY_TAG#app/}" HY_APP_COMMIT="$commit" \
        python3 hyperbole.py build -r
    test -x build/hysteria-linux-amd64
    test -x build/hysteria-linux-arm64
else
    # Library qualification only: no pretend executable or adapter.
    printf 'go build -trimpath ./hysteria2 (linux/amd64 and linux/arm64)\n' >> "$evidence/build-policy.txt"
    for arch in amd64 arm64; do
        GOARCH="$arch" go build -trimpath ./hysteria2
        printf '%s PASS (library compilation only)\n' "$arch" | tee -a "$evidence/library-build.txt"
    done
fi
finish

begin B05
if [[ "$component" == hysteria ]]; then
    timeout 10s build/hysteria-linux-amd64 version | tee "$evidence/hysteria-version.txt"
    timeout 10s build/hysteria-linux-amd64 --help > "$evidence/hysteria-help.txt"
    grep -F -- "${HY_TAG#app/}" "$evidence/hysteria-version.txt"
    for arch in amd64 arm64; do
        binary="build/hysteria-linux-$arch"
        file "$binary" > "$evidence/file-$arch.txt"
        readelf -h "$binary" > "$evidence/elf-$arch.txt"
        go version -m "$binary" > "$evidence/buildinfo-$arch.txt"
        grep -F "go$expected_go" "$evidence/buildinfo-$arch.txt"
        grep -F "GOOS=linux" "$evidence/buildinfo-$arch.txt"
        grep -F "GOARCH=$arch" "$evidence/buildinfo-$arch.txt"
        grep -F "CGO_ENABLED=0" "$evidence/buildinfo-$arch.txt"
        if [[ "$arch" == amd64 ]]; then
            grep -E 'Machine:.*Advanced Micro Devices X86-64' "$evidence/elf-$arch.txt"
        else
            grep -E 'Machine:.*AArch64' "$evidence/elf-$arch.txt"
        fi
    done
    printf 'amd64: version/help executed\narm64: cross-built and ELF/build info inspected; not executed\n' \
        > "$evidence/runtime-scope.txt"
else
    printf 'Both architectures: package compiled; native package tests only if present. No adapter/binary/runtime claim.\n' \
        > "$evidence/runtime-scope.txt"
fi

go mod verify | tee "$evidence/module-verify-final.txt"
go list -m -json all | jq -s . > "$evidence/module-graph-final.json"
cmp "$evidence/module-graph.json" "$evidence/module-graph-final.json"
sha256sum "${depfiles[@]}" > "$evidence/dependencies-after.sha256"
audit_checksums b05 "${depfiles[@]}"
cmp "$evidence/dependencies-qualified.sha256" "$evidence/dependencies-after.sha256"
test "$(git rev-parse HEAD)" = "$commit"
sha256sum "$evidence/module-graph.json" > "$evidence/module-graph.sha256"

if [[ "$component" == hysteria ]]; then
    pkg="$work/package"
    mkdir -p "$pkg/bin"
    cp build/hysteria-linux-{amd64,arm64} "$pkg/bin/"
    cp "$evidence"/{source.txt,go-version.txt,build-policy.txt,buildinfo-amd64.txt,buildinfo-arm64.txt,dependencies-before.sha256,dependencies-qualified.sha256,dependencies-after.sha256,checksum-additions-b03.tsv,checksum-deduplicated-b03.tsv,module-graph.json,module-graph-normalized.json,module-versions.tsv,frozen-evidence.sha256,runtime-scope.txt} "$pkg/"
    # Tar preserves executable bits when the outer Actions artifact is a ZIP.
    (
        cd "$pkg"
        sha256sum bin/* ./*.txt ./*.json ./*.sha256 ./*.tsv > SHA256SUMS
        sha256sum -c SHA256SUMS
    )
    archive="hysteria-${HY_TAG#app/}-linux.tar.gz"
    tar -C "$pkg" -czf "$dist/$archive" .
    (cd "$dist"; sha256sum "$archive" > "$archive.sha256"; sha256sum -c "$archive.sha256")
fi
finish
echo "B01-B05 completed: $component"
