#!/bin/bash
# Reuse frozen V02/V03/V04 fixtures against one exact native candidate.
set -Eeuo pipefail
export LC_ALL=C
unset PYTHONOPTIMIZE
cd "$(dirname -- "$0")/.."
test "$#" = 2
bin=$(realpath "$1")
out=$(realpath "$2")
mkdir -p "$out"
sha=$(sha256sum "$bin" | awk '{print $1}')
printf '%s  %s\n' "$sha" "$bin" | sha256sum -c -
fail=0
run_case() {
    local name=$1 rc=0; shift
    sudo bash "$@" >"$out/$name.log" 2>&1 || rc=$?
    printf '%s rc=%s\n' "$name" "$rc"
    return "$rc"
}
# Every fixture owns its own temporary network namespace; no parent writes.
if run_case V02-runtime scripts/p07-v02-af-packet-run.sh "$bin"; then :; else fail=1; fi
cat "$out/V02-runtime.log"
parallel_group() {
    local runner=$1; shift
    local -a cases=("$@") pids=()
    local j
    for case in "${cases[@]}"; do
        run_case "$case" "$runner" "$bin" "$sha" "$case" >"$out/$case.rc" &
        pids+=("$!")
    done
    for j in "${!pids[@]}"; do
        if wait "${pids[j]}"; then :; else fail=1; fi
        cat "$out/${cases[j]}.rc" "$out/${cases[j]}.log"
    done
}
parallel_group scripts/p07-v03-interop-run.sh V03.01 V03.02 V03.03 V03.04
parallel_group scripts/p07-v04-dataplane-run.sh V04.01 V04.02 V04.03 V04.04
printf '%s  %s\n' "$sha" "$bin" | sha256sum -c -
test "$fail" = 0
python3 - "$out" <<'PY'
import json, pathlib,sys
root=pathlib.Path(sys.argv[1])
def logs(name):
    lines=(root/(name+".log")).read_text().splitlines()
    es=[json.loads(s) for s in lines if s.startswith("{")]
    assert "PARENT_NAMESPACE_UNCHANGED rc=0" in lines,name
    return lines,es
lines,es=logs("V02-runtime")
assert {e["case"] for e in es if e["event"]=="PASS"}=={"V02.02","V02.03","V02.04"}
assert sum(e["event"]=="EXACT" for e in es)==4
assert any(e["event"]=="V02_VERDICT" and e["verdict"]=="PASS" for e in es)
for name in ["V03.01","V03.02","V03.03","V03.04"]:
    lines,es=logs(name)
    ev=[e for e in es if e.get("case")==name]
    assert sum(e["event"]=="EXACT" for e in ev)==10,name
    assert sum(e["event"]=="CONTROL_TIMEOUT" for e in ev)==1,name
    assert sum(e["event"]=="PASS" for e in ev)==1,name
    assert "STAGED_EXECUTABLE_CLEANUP PASS" in lines,name
for name,verdict,n in [("V04.01","BOUNDARY_VERDICT",1),("V04.02","BOUNDARY_VERDICT",1),
                      ("V04.03","OFFLOAD_VERDICT",1),("V04.04","PAIR_VERDICT",2)]:
    lines,es=logs(name)
    ev=[e for e in es if e.get("case")==name]
    assert sum(e["event"]==verdict for e in ev)==1,name
    assert sum(e["event"]=="SUMMARY_VERIFIED" for e in ev)==n,name
    assert [e for e in ev if e["event"]=="PASS"]==[dict(event="PASS",case=name,cleanup=True)],name
    assert "STAGED_EXECUTABLE_CLEANUP PASS" in lines,name
print("V05_NATIVE_RUNTIME=PASS")
PY
