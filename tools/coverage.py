#!/usr/bin/env python3
"""Turn xemu translation logs into function coverage.

xemu (QEMU) logs every block of guest code the first time it translates it
when started with `-d in_asm -D <log>`; the block's start address and raw
bytes are enough to know which code ran.  This marks every function in
asm/functions.csv that had at least one executed block, and writes:

    config/coverage.txt    executed function addresses (plus executed bytes)

Several logs (different play sessions) can be merged; existing entries in
config/coverage.txt are kept unless --replace is given.

    python3 tools/coverage.py inasm.log [more.log ...] [--replace]
"""
import argparse
import bisect
import csv
import os
import re

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
BLOCK = re.compile(r"IN: [^\n]*\n0x([0-9a-f]+):[^\n]*\nOBJD-T: ([0-9a-f]*)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("logs", nargs="+")
    ap.add_argument("--asm", default=os.path.join(ROOT, "asm"))
    ap.add_argument("--out", default=os.path.join(ROOT, "config", "coverage.txt"))
    ap.add_argument("--replace", action="store_true")
    a = ap.parse_args()

    funcs = sorted((int(r["address"], 16), int(r["size"]), r["section"])
                   for r in csv.DictReader(open(os.path.join(a.asm, "functions.csv"))))
    starts = [f[0] for f in funcs]
    hit = {}
    if os.path.exists(a.out) and not a.replace:
        for line in open(a.out):
            line = line.split("#", 1)[0].split()
            if len(line) >= 2:
                hit[int(line[0], 16)] = int(line[1])

    blocks = set()
    for log in a.logs:
        text = open(log, errors="replace").read()
        for m in BLOCK.finditer(text):
            start = int(m.group(1), 16)
            if 0x10000 <= start < 0x360000:           # the game image only
                blocks.add((start, len(m.group(2)) // 2))
    per_func = {}
    for start, n in blocks:
        i = bisect.bisect_right(starts, start) - 1
        if i < 0:
            continue
        fa, size, _sec = funcs[i]
        if start < fa + size:
            per_func[fa] = per_func.get(fa, 0) + n
    for fa, n in per_func.items():
        hit[fa] = max(hit.get(fa, 0), n)

    with open(a.out, "w") as f:
        f.write("# Functions observed executing in xemu (tools/coverage.py).\n")
        f.write("# address  executed_bytes\n")
        for fa in sorted(hit):
            f.write(f"{fa:08X} {hit[fa]}\n")
    by_sec = {}
    for fa, size, sec in funcs:
        if fa in hit:
            by_sec[sec] = by_sec.get(sec, 0) + 1
    print(f"{len(blocks)} game blocks from {len(a.logs)} log(s); "
          f"{len(hit)} of {len(funcs)} functions executed")
    print("  by section:", ", ".join(f"{k} {v}" for k, v in sorted(by_sec.items())))


if __name__ == "__main__":
    main()
