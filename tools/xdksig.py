#!/usr/bin/env python3
"""Name statically linked XDK library functions by signature matching.

Reads the OOVPA signature files of XbSymbolDatabase (MIT code / ODbL data,
https://github.com/Cxbx-Reloaded/XbSymbolDatabase) purely as data, and
matches them against default.xbe.  Nothing from that project is executed.

    git clone --depth 1 https://github.com/Cxbx-Reloaded/XbSymbolDatabase build/XbSymbolDatabase
    python3 tools/xdksig.py baserom/default.xbe build/XbSymbolDatabase -o build/xdk_symbols.txt

Optionally merge the output of the project's own scanner (`make xdk-cli`
builds and runs it), which also resolves globals and cross-referenced
functions:

    python3 tools/xdksig.py ... --cli-output build/xbsdb_cli.txt

Rules that keep false positives out:
  * signatures are tried from the XDK version closest to the game's
    (5659) outward, and a version only counts if it matches exactly once;
  * a signature needs at least MIN_BYTES concrete bytes;
  * if two different names land on the same address, both are dropped.
"""
import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import xbe as xbelib  # noqa: E402

LIBS = {  # database folder -> sections the library can live in
    "D3D8": ["D3D", "D3DX", ".text"],
    "DSound": ["DSOUND", ".text"],
    "XGraphic": ["XGRPH", ".text"],
    "XNet": ["XNET", ".text"],
    "Xapi": [".text", "XPP"],
    "XOnline": [".text", "XNET"],
    "XActEng": [".text"],
}
MIN_BYTES = 8

HEADER = re.compile(r"OOVPA_(?:SIG_HEADER_)?(?:NO_)?XREF(?:_DETECT|_EXTEND)?\(\s*(\w+)\s*,\s*(\d+)")
PAIR = re.compile(r"\{\s*(0x[0-9A-Fa-f]+|\d+)\s*,\s*(0x[0-9A-Fa-f]+|\d+)\s*\}")
OVM = re.compile(r"OV_MATCH\(\s*(0x[0-9A-Fa-f]+|\d+)\s*((?:,\s*(?:0x[0-9A-Fa-f]+|\d+)\s*)+)\)")
XREF = re.compile(r"XREF_ENTRY\(\s*(0x[0-9A-Fa-f]+|\d+)\s*,")


def parse_inl(path):
    """Yield (name, version, {offset: byte}) for every signature in a file."""
    text = open(path, encoding="utf-8", errors="replace").read()
    text = re.sub(r"//[^\n]*", "", text)
    heads = list(HEADER.finditer(text))
    for i, h in enumerate(heads):
        body = text[h.end():heads[i + 1].start() if i + 1 < len(heads) else len(text)]
        if "MATCH_DUMMY" in body[:200]:
            continue
        pairs = {}
        for x in XREF.finditer(body):  # 4 wildcard bytes: skip
            pass
        body_wo_xref = XREF.sub("XREF(", body)
        for m in PAIR.finditer(body_wo_xref):
            pairs[int(m.group(1), 0)] = int(m.group(2), 0)
        for m in OVM.finditer(body_wo_xref):
            off = int(m.group(1), 0)
            for k, b in enumerate(v for v in m.group(2).split(",") if v.strip()):
                pairs[off + k] = int(b.strip(), 0)
        if pairs:
            yield h.group(1), int(h.group(2)), pairs


def to_regex(pairs):
    out = []
    pos = 0
    for off in sorted(pairs):
        if off > pos:
            out.append(b".{%d}" % (off - pos))
        out.append(re.escape(bytes([pairs[off]])))
        pos = off + 1
    return re.compile(b"".join(out), re.S)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("xbe")
    ap.add_argument("db", help="path to an XbSymbolDatabase checkout")
    ap.add_argument("-o", "--out", default="build/xdk_symbols.txt")
    ap.add_argument("--cli-output",
                    help="output of XbSymbolDatabaseCLI to merge (names only, no 'func' flag)")
    ap.add_argument("--version", type=int, default=0,
                    help="XDK build to prefer (default: read from the XBE)")
    a = ap.parse_args()

    x = xbelib.parse(a.xbe)
    target = a.version or max(l.build for l in x.libraries)
    secs = {s.name: s for s in x.sections}
    blobs = {n: x.data[s.raw_addr:s.raw_addr + s.raw_size] for n, s in secs.items()}
    root = os.path.join(a.db, "src", "OOVPADatabase")

    found = {}   # addr -> set(names)
    by_name = {}
    for lib, lib_secs in LIBS.items():
        d = os.path.join(root, lib)
        if not os.path.isdir(d):
            continue
        sigs = {}
        for fn in sorted(os.listdir(d)):
            if fn.endswith(".inl"):
                for name, ver, pairs in parse_inl(os.path.join(d, fn)):
                    if len(pairs) >= MIN_BYTES:
                        sigs.setdefault(name, []).append((ver, pairs))
        hits = 0
        for name, versions in sigs.items():
            versions.sort(key=lambda vp: (abs(vp[0] - target), -vp[0]))
            for ver, pairs in versions:
                rx = to_regex(pairs)
                matches = []
                for sn in lib_secs:
                    if sn not in secs:
                        continue
                    s = secs[sn]
                    for m in rx.finditer(blobs[sn]):
                        matches.append(s.vaddr + m.start())
                        if len(matches) > 1:
                            break
                    if len(matches) > 1:
                        break
                if len(matches) == 1:
                    found.setdefault(matches[0], set()).add(name)
                    by_name[name] = (matches[0], lib, ver)
                    hits += 1
                    break
                if len(matches) > 1:
                    break  # ambiguous at the closest version: do not guess
        print(f"{lib:<9} {len(sigs):5} signatures, {hits:5} matched", file=sys.stderr)

    entries = {}  # addr -> (name, is_func, comment)
    for addr in sorted(found):
        names = found[addr]
        if len(names) != 1:
            continue
        name = next(iter(names))
        _a, lib, ver = by_name[name]
        entries[addr] = (name, True, f"{lib} sig {ver}")

    if a.cli_output:
        # "LIB__Name = 0xADDR" lines from the official scanner.  These include
        # globals (render-state tables, device pointers), so they are merged as
        # names only; the official name wins on an address conflict.
        cli = {}
        for line in open(a.cli_output, errors="replace"):
            m = re.match(r"^(\w+?)__(\w+) = 0x([0-9a-fA-F]+)\s*$", line.strip())
            if m:
                cli.setdefault(int(m.group(3), 16), []).append((m.group(1), m.group(2)))
        taken = {}
        for addr, items in cli.items():
            if x.section_for(addr) is None:
                continue  # offsets/constants (e.g. _tls_array = 4), not addresses
            if len({n for _l, n in items}) != 1:
                continue
            lib, name = items[0]
            if name in taken and taken[name] != addr:
                name = f"{lib}_{name}"
            taken[name] = addr
            old = entries.get(addr)
            entries[addr] = (name, bool(old and old[1]), f"{lib} XbSymbolDatabaseCLI")
        print(f"merged {len(cli)} names from {a.cli_output}", file=sys.stderr)

    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "w") as f:
        f.write(f"# Generated by tools/xdksig.py from XbSymbolDatabase (ODbL data); XDK {target}\n")
        for addr in sorted(entries):
            name, is_func, cmt = entries[addr]
            f.write(f"{addr:08X} {name}{' func' if is_func else ''}  # {cmt}\n")
    print(f"{len(entries)} XDK symbols written to {a.out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
