#!/usr/bin/env python3
"""Compute project progress from the generated asm/ output.

Usage:
    python3 tools/progress.py [asm]              # print report
    python3 tools/progress.py [asm] --readme     # also update README.md

Metrics
  * Disassembly coverage - share of each code section's bytes (ignoring
    alignment padding) that is decoded as instructions rather than left as
    unknown bytes.
  * Function naming - share of function bytes whose name is meaningful:
      named    hand-written (config/symbols.txt) or a confident automatic name
               (kernel import, Lua binding, Lua API, destructor, ...)
      class    belongs to a known class via RTTI but the method is unknown
               (Class__vfunc_NN)
      unnamed  func_XXXXXXXX
The headline completion figure counts named bytes fully and class-only bytes
as half, over all code.
"""
import csv
import os
import re
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
LIB_SECTIONS = ["D3D", "D3DX", "XGRPH", "DSOUND", "WMADEC", "XNET", "XPP"]
LINE = re.compile(r"^/\* [0-9A-F]{8} ((?:[0-9a-f]{2} ?)+?)\s*\*/  (\S+)")
START = "<!-- progress:start -->"
END = "<!-- progress:end -->"


def tier(name):
    if name.startswith("func_"):
        return "unnamed"
    if "__vfunc_" in name:
        return "class"
    return "named"


def coverage(asmdir, section):
    fn = os.path.join(asmdir, section.lstrip(".").lower() + ".s")
    code = data = 0
    for line in open(fn):
        m = LINE.match(line)
        if not m:
            continue
        raw = m.group(1).split()
        op = m.group(2)
        if op in (".byte", ".long", ".asciz"):
            if op == ".byte" and set(raw) <= {"cc", "90"}:
                continue  # alignment padding
            data += len(raw)
        else:
            code += len(raw)
    return code, data


def bar(pct, width=20):
    full = int(round(pct / 100 * width))
    return "█" * full + "░" * (width - full)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    asmdir = args[0] if args else os.path.join(ROOT, "asm")
    funcs = list(csv.DictReader(open(os.path.join(asmdir, "functions.csv"))))

    groups = {"Game code (.text)": [".text"], "XDK libraries": LIB_SECTIONS}
    rows = []
    totals = {"named": 0, "class": 0, "unnamed": 0, "count_named": 0, "count": 0,
              "code": 0, "data": 0}
    for label, secs in groups.items():
        t = {"named": 0, "class": 0, "unnamed": 0, "count_named": 0, "count": 0}
        for f in funcs:
            if f["section"] not in secs:
                continue
            k = tier(f["name"])
            t[k] += int(f["size"])
            t["count"] += 1
            if k == "named":
                t["count_named"] += 1
        code = data = 0
        for s in secs:
            c, d = coverage(asmdir, s)
            code += c
            data += d
        total = t["named"] + t["class"] + t["unnamed"]
        rows.append((label, t, total, code, data))
        for k in ("named", "class", "unnamed", "count_named", "count"):
            totals[k] += t[k]
        totals["code"] += code
        totals["data"] += data

    def pcts(t, total):
        named = 100 * t["named"] / total
        cls = 100 * t["class"] / total
        return named, cls, named + cls / 2

    all_total = totals["named"] + totals["class"] + totals["unnamed"]
    _n, _c, headline = pcts(totals, all_total)
    cov_all = 100 * totals["code"] / (totals["code"] + totals["data"])

    out = []
    out.append(f"**Overall completion: {headline:.2f}%** `{bar(headline)}`")
    out.append("")
    out.append("| Area | Disassembled | Named | Class known | Completion | Functions named |")
    out.append("|---|---|---|---|---|---|")
    for label, t, total, code, data in rows:
        named, cls, comp = pcts(t, total)
        cov = 100 * code / (code + data)
        out.append(f"| {label} | {cov:.2f}% | {named:.2f}% | {cls:.2f}% | **{comp:.2f}%** "
                   f"| {t['count_named']:,} / {t['count']:,} |")
    n, c, comp = pcts(totals, all_total)
    out.append(f"| **All code** | {cov_all:.2f}% | {n:.2f}% | {c:.2f}% | **{comp:.2f}%** "
               f"| {totals['count_named']:,} / {totals['count']:,} |")
    out.append("")
    out.append("*Disassembled* = bytes decoded as instructions (padding excluded). "
               "*Named* = function bytes with a real name. *Class known* = "
               "RTTI says which class the virtual function belongs to, but not "
               "what it does. *Completion* = named + ½ class-known, by bytes. "
               "Regenerate with `make progress`.")
    report = "\n".join(out)
    print(report)

    if "--readme" in sys.argv:
        path = os.path.join(ROOT, "README.md")
        text = open(path, encoding="utf-8").read()
        if START in text and END in text:
            pre = text.split(START)[0]
            post = text.split(END)[1]
            text = pre + START + "\n" + report + "\n" + END + post
            open(path, "w", encoding="utf-8").write(text)
            print("README.md updated", file=sys.stderr)
        else:
            print("README.md has no progress markers", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
