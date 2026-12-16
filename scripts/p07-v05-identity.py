#!/usr/bin/env python3
"""Record and gate V05 binary, frozen source, target ABI and execution mode."""
import hashlib, json, os, pathlib, re, sys

arch, directory = sys.argv[1:]
assert arch in ("amd64","arm64","armv5")
root=pathlib.Path(directory)
src=pathlib.Path("prototypes/external-tap/native/adapter.c")
frozen="95ffb8b11a72adc5485084692e7b92e5669c04da2a23369e87b45962bf345c3f"
sha=hashlib.sha256(src.read_bytes()).hexdigest()
assert sha==frozen,(sha,frozen)
name="hy2-adapter-linux-"+arch
b=(root/"dist"/name).read_bytes()
digest=hashlib.sha256(b).hexdigest()
assert (root/"dist"/"SHA256SUMS").read_text().split()==[digest,name]
if arch=="amd64":
    assert digest=="34941812ff433cd832c3bd98a14e391b97b03beb6c32c30fb017517bb48189ef",digest
abi=(root/"evidence"/"v05-af-packet-abi.txt").read_text().splitlines()
assert len(abi)==2 and abi[1]=="V05_ABI_VERDICT=PASS" and abi[0].startswith("V05_ABI "),abi
fields=dict(x.split("=",1) for x in abi[0].split()[1:])
expected={"pointer":4 if arch=="armv5" else 8,
          "time_t":8,"ifreq":32 if arch=="armv5" else 40,
          "sockaddr_ll":20,"tpacket_auxdata":20,"packet_mreq":16,"tpacket_stats":8,
          "msghdr":28 if arch=="armv5" else 56,"cmsghdr":12 if arch=="armv5" else 16,
          "cmsg_len":32 if arch=="armv5" else 36,"cmsg_space":32 if arch=="armv5" else 40,
          "sockaddr_nl":12,"nlmsghdr":16,"ifinfomsg":16,"rtattr":4,"cap_header":8,"cap_data":12}
assert all(fields[k]==str(v) for k,v in expected.items()),fields
assert fields["endian"]=="little" and fields["ignore_header"] in ("0","1") and fields["gso_header"] in ("0","1")
assert fields["timeval"].isdigit() and fields["so_rcvtimeo"].isdigit()
record=dict(schema=1,arch=arch,binary=name,sha256=digest,size=len(b),
            source=str(src),source_sha256=sha,commit=os.environ["GITHUB_SHA"],
            run_id=os.environ["GITHUB_RUN_ID"],run_attempt=os.environ["GITHUB_RUN_ATTEMPT"],
            execution="qemu-arm-arm926-cli-abi-only" if arch=="armv5" else "native",
            abi=fields)
if arch=="armv5":
    audit=(root/"evidence"/"mapping-symbols.txt").read_text().splitlines()
    record["isa_mapping"]={k:sum(bool(re.search(r"\$"+k+r"(?:\.|$)",x.split()[-1])) for x in audit if x.strip()) for k in ("a","t","d")}
    assert record["isa_mapping"]["a"]>0,record
    # The previous link audit had no mapped Thumb code. If that changes,
    # fail for a new instruction audit rather than assume compatibility.
    assert record["isa_mapping"]["t"]==0,record
data=json.dumps(record,indent=2,sort_keys=True)+"\n"
(root/"dist"/"candidate.json").write_text(data)
(root/"evidence"/"candidate.json").write_text(data)
print("V05_IDENTITY "+json.dumps(record,sort_keys=True),flush=True)
