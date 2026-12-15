#!/usr/bin/env python3
"""N07.01: validate build-job provenance and extract the exact candidate, without executing it."""
import argparse
import hashlib
import json
import pathlib
import re
import struct
import zipfile

ELF_MACHINE = {"amd64": 62, "arm64": 183}
SOURCE = "prototypes/external-tap/native/adapter.c"

def require(ok, reason):
    if not ok:
        raise SystemExit("FAIL: " + reason)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def main():
    p = argparse.ArgumentParser()
    p.add_argument("zip", type=pathlib.Path)
    p.add_argument("output", type=pathlib.Path)
    p.add_argument("--zip-sha256", required=True)
    p.add_argument("--expected-sha256", required=True)
    p.add_argument("--commit", required=True)
    p.add_argument("--run-id", required=True)
    p.add_argument("--run-attempt", required=True)
    p.add_argument("--source-sha256", required=True)
    p.add_argument("--arch", choices=tuple(ELF_MACHINE), default="amd64")
    a = p.parse_args()
    name = "hy2-adapter-linux-" + a.arch
    for value in (a.zip_sha256, a.expected_sha256, a.source_sha256):
        require(re.fullmatch("[0-9a-f]{64}", value), "invalid expected SHA256")
    require(re.fullmatch("[0-9a-f]{40}", a.commit), "invalid commit")
    require(a.run_id.isdecimal() and a.run_attempt.isdecimal(), "invalid run identity")
    require(sha(a.zip.read_bytes()) == a.zip_sha256, "ZIP SHA256 mismatch")
    with zipfile.ZipFile(a.zip) as z:
        require(sorted(z.namelist()) == sorted([name, "SHA256SUMS", "candidate.json"]), "unexpected ZIP members")
        require(z.testzip() is None, "ZIP CRC failure")
        require(z.getinfo(name).file_size <= 4 * 1024 * 1024, "unexpected binary size")
        data = z.read(name)
        manifest = z.read("SHA256SUMS").decode().split()
        meta = json.loads(z.read("candidate.json"))
    require(manifest == [a.expected_sha256, name], "manifest mismatch")
    require(sha(data) == a.expected_sha256, "binary SHA256 mismatch")
    require(meta == {
        "schema": 1, "arch": a.arch, "binary": name,
        "sha256": a.expected_sha256, "size": len(data),
        "source": SOURCE, "source_sha256": a.source_sha256,
        "commit": a.commit, "run_id": a.run_id, "run_attempt": a.run_attempt,
    }, "candidate provenance mismatch")
    # ELF64 little endian ET_EXEC, expected native machine; static linkage checked by readelf.
    require(len(data) >= 64 and data[:6] == b"\x7fELF\x02\x01"
            and struct.unpack_from("<HH", data, 16) == (2, ELF_MACHINE[a.arch]), "unexpected ELF ABI")
    a.output.mkdir(parents=True, exist_ok=True)
    with (a.output / name).open("xb") as f:
        f.write(data)
    (a.output / name).chmod(0o755)
    print(json.dumps(meta, sort_keys=True))
    print("PASS: N07.01 candidate provenance, ZIP, manifest and ELF identity")

if __name__ == "__main__":
    main()
