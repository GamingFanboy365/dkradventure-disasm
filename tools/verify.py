#!/usr/bin/env python3
"""Rebuild every section from the asm/ listings and compare with the XBE.

Each listing line carries `/* VADDR  BYTES */`.  This script collects those
bytes, checks that each section is covered exactly once with no gaps or
overlaps, then rebuilds the whole executable (header + sections) and compares
its SHA-1 with the original.

Usage:
    python3 tools/verify.py baserom/default.xbe [asm]
"""
import hashlib
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import xbe as xbelib  # noqa: E402

LINE = re.compile(r"^/\* ([0-9A-F]{8}) ((?:[0-9a-f]{2} ?)+?)\s*\*/")


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    x = xbelib.parse(sys.argv[1])
    asmdir = sys.argv[2] if len(sys.argv) > 2 else "asm"
    out = bytearray(len(x.data))
    out[:x.size_of_headers] = x.data[:x.size_of_headers]
    ok = True
    for s in x.sections:
        fn = os.path.join(asmdir, s.name.lstrip(".").lower() + ".s")
        if not os.path.exists(fn):
            print(f"MISSING  {fn}")
            ok = False
            continue
        buf = bytearray(s.raw_size)
        covered = bytearray(s.raw_size)
        expect = s.vaddr
        for n, line in enumerate(open(fn), 1):
            m = LINE.match(line)
            if not m:
                continue
            va = int(m.group(1), 16)
            raw = bytes.fromhex(m.group(2).replace(" ", ""))
            if va != expect:
                print(f"{fn}:{n}: expected {expect:08X}, got {va:08X}")
                ok = False
            o = va - s.vaddr
            if any(covered[o:o + len(raw)]):
                print(f"{fn}:{n}: overlap at {va:08X}")
                ok = False
            buf[o:o + len(raw)] = raw
            covered[o:o + len(raw)] = b"\1" * len(raw)
            expect = va + len(raw)
        missing = covered.count(0)
        orig = x.data[s.raw_addr:s.raw_addr + s.raw_size]
        same = bytes(buf) == orig
        status = "OK" if same and not missing else "FAIL"
        if status == "FAIL":
            ok = False
        print(f"{status:4} {s.name:<8} {s.raw_size:#9x} bytes  uncovered={missing}")
        out[s.raw_addr:s.raw_addr + s.raw_size] = buf
    # bytes between sections (page padding) are copied verbatim
    covered_ranges = [(0, x.size_of_headers)] + [(s.raw_addr, s.raw_addr + s.raw_size) for s in x.sections]
    covered_ranges.sort()
    pos = 0
    for a, b in covered_ranges:
        if a > pos:
            out[pos:a] = x.data[pos:a]
        pos = max(pos, b)
    out[pos:] = x.data[pos:]
    h1 = hashlib.sha1(x.data).hexdigest()
    h2 = hashlib.sha1(out).hexdigest()
    print(f"original sha1 {h1}")
    print(f"rebuilt  sha1 {h2}")
    if h1 != h2:
        ok = False
    print("MATCH" if ok else "MISMATCH")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
