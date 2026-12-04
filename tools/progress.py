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
      class    belongs to a known class but the method is unknown
               (Class__vfunc_NN from RTTI, Class__method_ADDR from this-calls)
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
    if "__vfunc_" in name or "__method_" in name:
        return "class"
    return "named"


# names generated from a trivial body (see README); they count as named
CATEGORY_NAMES = r"UnreachedCode|SehFunclet|Wrap_\w+|TailFragment|VirtualForward|SetFields|InitFields|GetExpr|TestExpr|GetFloatExpr"
MECHANICAL = re.compile(r"^(?:\w+__)??(nullsub|ReturnThis|ReturnZero|ReturnOne|ReturnTrue|ReturnFalse|"
                        r"GetMember(Ptr|Float|Byte|Word)?[0-9A-F]+|SetMember(Byte|Float)?[0-9A-F]+|"
                        r"ClearMember[0-9A-F]+|CtorZero[48]|CtorFromArg|CopyMember0ToArg|"
                        r"GetElementPtr[0-9A-F]+|GetDwordElementPtr|GetGlobal_\w+|ClearGlobal_\w+|"
                        r"SetGlobalToThis_\w+|StoreMemberPtrToArg[0-9A-F]+|GetMemberPlus[0-9A-F]+_[0-9A-F]+|"
                        r"GetIndirect[0-9A-F]+_[0-9A-F]+|JmpTo_\w+|GetGlobalFloat_\w+|ReturnConst[0-9A-F]+|"
                        r"ReturnThisIgnoreArg|ReturnArg|IncMember[0-9A-F]+|DecMember[0-9A-F]+|GetCountedArrayEnd|"
                        r"GetElement[0-9A-F]+|GetInlineElement[0-9A-F]+|"
                        # second pass (tools: accessors2/symeval): exact shapes, then expressions, then categories
                        r"NullsubArgs[0-9A-F]+|ReturnByte[0-9A-F]+|ReturnMinusOne|ReturnAddrOf_\w+|ReturnFloatArg|"
                        r"Get(Inline)?ElementPtr\w*|GetInlineDwordPtr\w*|SetMember\w*To\w+|StoreVtable\w*|"
                        r"GetMember\w+|CopyMember\w+|ReadKpcr\w+|ForwardTo\w+|GetIndirect\w+|CopyCtor4|IsMember\w+|"
                        r"UnlockCrtLock[0-9A-F]+|SetGlobal_\w+|AllocGlobal_\w+|SetMemberPair0|CtorZeroFields|ZeroFields|"
                        r"GetArgMember\w+|GetTableEntry_\w+|GetWordElement\w+|Expr_\w+|" + CATEGORY_NAMES + r")_[0-9A-F]{8}$")
CATEGORY = re.compile(r"^(?:\w+__)??(" + CATEGORY_NAMES + r")_[0-9A-F]{8}$")

# MSVC's multi-byte no-ops between functions (lea ecx, [ecx + 0]; mov edi, edi; ...)
NOP_PADDING = {"8d 49 00", "8d 9b 00 00 00 00", "8d a4 24 00 00 00 00", "8b ff", "8d 64 24 00",
               "8d 40 00", "8d 76 00", "8d 74 26 00", "8d 80 00 00 00 00", "8d 92 00 00 00 00"}

LABEL = re.compile(r"^(?:glabel )?([A-Za-z_][A-Za-z0-9_]*):?$")


def coverage(asmdir, section):
    """Return (code, referenced data, unknown) byte counts for a section.

    Non-instruction bytes count as referenced data when the nearest label
    above them is a data label (dat_/jtbl_/str_ or any named non-function
    symbol that code refers to); bytes after a function body with no label of
    their own are unknown."""
    fn = os.path.join(asmdir, section.lstrip(".").lower() + ".s")
    code = data = unknown = 0
    in_data = False
    for line in open(fn):
        line = line.rstrip("\n")
        if line.startswith("glabel "):
            in_data = False
            continue
        lm = LABEL.match(line)
        if lm:
            in_data = not lm.group(1).startswith("loc_")
            continue
        m = LINE.match(line)
        if not m:
            continue
        raw = m.group(1).split()
        op = m.group(2)
        if op in (".byte", ".long", ".asciz"):
            if op == ".byte" and (set(raw) <= {"cc", "90"} or " ".join(raw) in NOP_PADDING):
                continue  # alignment padding
            if in_data or op != ".byte":
                data += len(raw)
            else:
                unknown += len(raw)
        else:
            code += len(raw)
            in_data = False
    return code, data, unknown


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
              "code": 0, "data": 0, "unknown": 0}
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
        code = data = unknown = 0
        for s in secs:
            c, d, u = coverage(asmdir, s)
            code += c
            data += d
            unknown += u
        total = t["named"] + t["class"] + t["unnamed"]
        rows.append((label, t, total, code, data, unknown))
        for k in ("named", "class", "unnamed", "count_named", "count"):
            totals[k] += t[k]
        totals["code"] += code
        totals["data"] += data
        totals["unknown"] += unknown

    def pcts(t, total):
        named = 100 * t["named"] / total
        cls = 100 * t["class"] / total
        return named, cls, named + cls / 2

    all_total = totals["named"] + totals["class"] + totals["unnamed"]
    _n, _c, headline = pcts(totals, all_total)
    cov_all = 100 * (totals["code"] + totals["data"]) / \
        (totals["code"] + totals["data"] + totals["unknown"])

    out = []
    out.append(f"**Overall completion: {headline:.2f}%** `{bar(headline)}`")
    out.append("")
    out.append("| Area | Classified | Named | Class known | Completion | Functions named |")
    out.append("|---|---|---|---|---|---|")
    for label, t, total, code, data, unknown in rows:
        named, cls, comp = pcts(t, total)
        cov = 100 * (code + data) / (code + data + unknown)
        out.append(f"| {label} | {cov:.2f}% | {named:.2f}% | {cls:.2f}% | **{comp:.2f}%** "
                   f"| {t['count_named']:,} / {t['count']:,} |")
    n, c, comp = pcts(totals, all_total)
    out.append(f"| **All code** | {cov_all:.2f}% | {n:.2f}% | {c:.2f}% | **{comp:.2f}%** "
               f"| {totals['count_named']:,} / {totals['count']:,} |")
    cov_path = os.path.join(ROOT, "config", "coverage.txt")
    if os.path.exists(cov_path):
        executed = set()
        for line in open(cov_path):
            line = line.split("#", 1)[0].split()
            if line:
                executed.add(line[0].upper())
        ex = {"named": 0, "class": 0, "unnamed": 0, "count": 0, "count_named": 0}
        for f in funcs:
            if f["address"].upper() in executed:
                k = tier(f["name"])
                ex[k] += int(f["size"])
                ex["count"] += 1
                ex["count_named"] += k == "named"
        tot = ex["named"] + ex["class"] + ex["unnamed"]
        if tot:
            n, c, comp = pcts(ex, tot)
            out.append(f"| **Code that runs** (seen in xemu) | — | {n:.2f}% | {c:.2f}% | **{comp:.2f}%** "
                       f"| {ex['count_named']:,} / {ex['count']:,} |")
    mech = [f for f in funcs if MECHANICAL.match(f["name"])]
    mech_bytes = sum(int(f["size"]) for f in mech)
    cat = [f for f in mech if CATEGORY.match(f["name"])]
    all_bytes = sum(int(f["size"]) for f in funcs)
    out.append("")
    out.append(f"Of the named functions, {len(mech):,} ({mech_bytes / all_bytes * 100:.2f}% of all code) are "
               "trivial stubs and accessors with mechanical names that only describe the body "
               "(`nullsub_`, `ReturnZero_`, `GetMember10_`, `SetMember4_`, `CtorZero8_`, `JmpTo_`, "
               "`Expr_GetM8PlusM4Times4_`, ...). Almost none of them is called from anywhere. "
               f"{len(cat):,} of those are only named by category (`SetFields_`, `GetExpr_`, `Wrap_<callee>_`, `UnreachedCode_`, "
               "`SehFunclet_`, ...), with the body in the comment.")
    out.append("")
    out.append("*Code that runs* = functions observed executing in xemu "
               "(`config/coverage.txt`, from `tools/coverage.py`). ")
    out.append("*Classified* = code-section bytes that are either decoded "
               "instructions or data the code refers to (padding excluded); the "
               "rest is still unknown. "
               "*Named* = function bytes with a real name. *Class known* = "
               "the class a function belongs to is known (virtual functions from "
               "RTTI, other methods from `this` calls), but not what it does. "
               "*Completion* = named + ½ class-known, by bytes. "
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
