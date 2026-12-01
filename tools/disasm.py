#!/usr/bin/env python3
"""Recursive-descent x86 disassembler for default.xbe.

Produces one listing per XBE section in asm/ plus symbol / function tables.
Every byte of every section appears exactly once in the listings, in the form

    /* VADDR    RAW BYTES                */  mnemonic operands   ; comment

so `tools/verify.py` can rebuild the sections from the listings and check them
against the original executable byte for byte.

Names come from (in priority order):
  1. config/symbols.txt  (hand-written:  ADDRESS NAME  [# comment])
  2. kernel thunk table  (xboxkrnl ordinals)
  3. MSVC RTTI           (vtables -> Class::vftable, Class::vfunc_NN)
  4. auto names          (func_XXXXXXXX, loc_XXXXXXXX, jtbl_, str_, dat_)

Usage:
    python3 tools/disasm.py baserom/default.xbe [-o asm] [--sections .text,D3D]
"""
import argparse
import bisect
import collections
import os
import re
import struct
import sys
import time

import capstone
from capstone import x86

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import xbe as xbelib  # noqa: E402
from xboxkrnl import EXPORTS  # noqa: E402

# Sections that contain x86 code.  The rest are data even though the XBE
# marks almost everything EXECUTABLE.
CODE_SECTIONS = [".text", "D3D", "D3DX", "XGRPH", "DSOUND", "WMADEC", "XNET", "XPP"]

PAD_BYTES = {0xCC, 0x90}


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def demangle_rtti(name):
    """Very small demangler for MSVC RTTI type names (.?AVfoo@bar@@)."""
    m = re.match(r"^\.\?A[VUW](.*)@@$", name)
    if not m or "?" in m.group(1):
        return None
    parts = m.group(1).split("@")
    return "::".join(reversed(parts))


def is_printable_string(b):
    if len(b) < 4:
        return False
    good = sum(1 for c in b if 32 <= c < 127 or c in (9, 10, 13))
    return good == len(b)


class Disassembler:
    def __init__(self, xbe, symbols_path=None):
        self.x = xbe
        self.md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
        self.md.detail = True
        self.md.syntax = capstone.CS_OPT_SYNTAX_INTEL
        self.code_secs = [s for s in xbe.sections if s.name in CODE_SECTIONS]
        self.insns = {}            # addr -> (size, mnemonic, op_str, bytes)
        self.funcs = set()         # function entry points
        self.labels = set()        # branch targets
        self.data_refs = set()     # addresses referenced as data
        self.jump_tables = {}      # addr -> number of entries
        self.byte_tables = {}      # addr -> length
        self.names = {}            # addr -> name
        self.user_names = {}
        self.comments = {}
        self.xrefs = collections.defaultdict(set)
        self.strings = {}          # addr -> decoded text
        if symbols_path and os.path.exists(symbols_path):
            self.load_symbols(symbols_path)

    # -- address helpers -------------------------------------------------
    def code_sec(self, va):
        for s in self.code_secs:
            if s.vaddr <= va < s.vaddr + s.raw_size:
                return s
        return None

    def in_image(self, va):
        return self.x.section_for(va) is not None

    def u32(self, va):
        b = self.x.read(va, 4)
        return struct.unpack("<I", b)[0] if len(b) == 4 else None

    def load_symbols(self, path):
        for line in open(path, encoding="utf-8"):
            line = line.split("#", 1)[0].strip()
            if not line:
                continue
            parts = line.split()
            addr = int(parts[0], 16)
            self.user_names[addr] = parts[1]
            if len(parts) > 2 and parts[2] == "func":
                self.funcs.add(addr)

    # -- analysis --------------------------------------------------------
    def find_rtti(self):
        """Locate vtables via RTTI CompleteObjectLocators."""
        data = self.x.data
        tds = {}
        for m in re.finditer(rb"\.\?A[VUW][\x21-\x7e]+?@@\x00", data):
            name_off = m.start()
            # TypeDescriptor = {pVFTable, spare, name[]}
            td_off = name_off - 8
            td_va = self.off_to_va(td_off)
            if td_va is None:
                continue
            tds[td_va] = data[name_off:m.end() - 1].decode()
        rdata = [s for s in self.x.sections if s.name in (".rdata", ".data")]
        dwords = {}
        for s in rdata:
            blob = data[s.raw_addr:s.raw_addr + s.raw_size]
            for i in range(0, len(blob) - 3, 4):
                dwords[s.vaddr + i] = struct.unpack_from("<I", blob, i)[0]
        # COL = {sig, offset, cdOffset, pTypeDescriptor, pClassHierarchy}
        cols = {}
        for va, v in dwords.items():
            if v in tds and dwords.get(va - 12) == 0:
                cols[va - 12] = (tds[v], dwords.get(va - 8, 0))
        self.vtables = {}
        for va, v in dwords.items():
            if v in cols:
                vt = va + 4
                name, off = cols[v]
                cls = demangle_rtti(name) or name
                entries = []
                p = vt
                while True:
                    f = dwords.get(p)
                    if f is None or not self.code_sec(f) or (p != vt and p in cols):
                        break
                    if p != vt and any(dwords.get(p) == c for c in ()):
                        break
                    entries.append(f)
                    p += 4
                    if dwords.get(p) in cols:  # next vtable's COL pointer
                        break
                self.vtables[vt] = (cls, off, entries)
        self.typedescs = tds
        self.cols = cols

    def off_to_va(self, off):
        if off < self.x.size_of_headers:
            return self.x.base + off
        for s in self.x.sections:
            if s.raw_addr <= off < s.raw_addr + s.raw_size:
                return s.vaddr + off - s.raw_addr
        return None

    def decode_at(self, va):
        s = self.code_sec(va)
        if not s:
            return None
        off = s.raw_addr + va - s.vaddr
        end = s.raw_addr + s.raw_size
        code = self.x.data[off:min(off + 16, end)]
        for insn in self.md.disasm(code, va, 1):
            return insn
        return None

    def mem_operand_jt(self, insn):
        """Return table address for `jmp [reg*4 + disp]` style jumps."""
        if insn.id != x86.X86_INS_JMP or len(insn.operands) != 1:
            return None
        op = insn.operands[0]
        if op.type == x86.X86_OP_MEM and op.mem.scale == 4 and op.mem.index != 0 \
                and op.mem.base == 0 and op.mem.disp:
            return op.mem.disp & 0xFFFFFFFF
        return None

    def trace(self, seeds):
        work = list(seeds)
        while work:
            va = work.pop()
            while True:
                if va in self.insns or va in self.claimed_data:
                    break
                insn = self.decode_at(va)
                if insn is None:
                    break
                # do not decode over a known jump table
                if any(va <= t < va + insn.size for t in self.claimed_data_starts(va, insn.size)):
                    break
                self.insns[va] = (insn.size, insn.mnemonic, insn.op_str, bytes(insn.bytes))
                nxt = va + insn.size
                groups = set(insn.groups)
                jt = self.mem_operand_jt(insn)
                if jt is not None:
                    self.read_jump_table(va, jt, work)
                    break
                for op in insn.operands:
                    if op.type == x86.X86_OP_IMM:
                        tgt = op.imm & 0xFFFFFFFF
                        if x86.X86_GRP_CALL in groups or x86.X86_GRP_JUMP in groups:
                            continue
                        self.note_data_ref(va, tgt)
                    elif op.type == x86.X86_OP_MEM and op.mem.base == 0 and op.mem.index == 0:
                        self.note_data_ref(va, op.mem.disp & 0xFFFFFFFF)
                    elif op.type == x86.X86_OP_MEM and op.mem.base == 0 and op.mem.disp:
                        d = op.mem.disp & 0xFFFFFFFF
                        if self.in_image(d):
                            self.note_data_ref(va, d)
                if x86.X86_GRP_CALL in groups:
                    op = insn.operands[0]
                    if op.type == x86.X86_OP_IMM:
                        tgt = op.imm & 0xFFFFFFFF
                        if self.code_sec(tgt):
                            self.funcs.add(tgt)
                            self.xrefs[tgt].add(va)
                            work.append(tgt)
                elif x86.X86_GRP_JUMP in groups:
                    op = insn.operands[0]
                    if op.type == x86.X86_OP_IMM:
                        tgt = op.imm & 0xFFFFFFFF
                        if self.code_sec(tgt):
                            self.labels.add(tgt)
                            self.xrefs[tgt].add(va)
                            work.append(tgt)
                    if insn.id == x86.X86_INS_JMP:
                        break
                if x86.X86_GRP_RET in groups or insn.id in (x86.X86_INS_INT3, x86.X86_INS_HLT, x86.X86_INS_UD2):
                    break
                va = nxt

    def claimed_data_starts(self, va, size):
        return [t for t in range(va, va + size) if t in self.claimed_data]

    def read_jump_table(self, jva, table, work):
        n = 0
        p = table
        while True:
            if p in self.insns:
                break
            if n and (p in self.labels or p in self.funcs):
                break
            v = self.u32(p)
            if v is None or not self.code_sec(v):
                break
            # targets of a switch are near the jump itself
            if abs(v - jva) > 0x10000:
                break
            self.labels.add(v)
            self.xrefs[v].add(jva)
            work.append(v)
            for k in range(4):
                self.claimed_data.add(p + k)
            n += 1
            p += 4
        if n:
            self.jump_tables[table] = n
            self.data_refs.add(table)

    def note_data_ref(self, frm, tgt):
        if self.in_image(tgt):
            self.data_refs.add(tgt)
            self.xrefs[tgt].add(frm)

    def scan_code_pointers(self):
        """Function pointers stored in data sections (vtables, callbacks)."""
        seeds = []
        for s in self.x.sections:
            if s.name in CODE_SECTIONS:
                continue
            blob = self.x.data[s.raw_addr:s.raw_addr + s.raw_size]
            for i in range(0, len(blob) - 3, 4):
                v = struct.unpack_from("<I", blob, i)[0]
                cs = self.code_sec(v)
                if not cs:
                    continue
                prev = self.x.read(v - 1, 1)
                # accept pointers that sit on a likely function boundary
                if v == cs.vaddr or (prev and prev[0] in (0xCC, 0x90, 0xC3)) or v % 16 == 0:
                    seeds.append(v)
        return seeds

    def sweep_gaps(self):
        """Disassemble unreached gaps that start like functions."""
        added = True
        rounds = 0
        while added and rounds < 8:
            added = False
            rounds += 1
            seeds = []
            for s in self.code_secs:
                va = s.vaddr
                end = s.vaddr + s.raw_size
                while va < end:
                    if va in self.insns:
                        va += self.insns[va][0]
                        continue
                    if va in self.claimed_data:
                        va += 1
                        continue
                    b = self.x.read(va, 1)[0]
                    if b in PAD_BYTES:
                        va += 1
                        continue
                    if self.looks_like_prologue(va):
                        seeds.append(va)
                    # skip to the next decoded instruction
                    nxt = va + 1
                    while nxt < end and nxt not in self.insns and nxt not in self.claimed_data:
                        if self.x.read(nxt - 1, 1)[0] in (0xCC, 0x90, 0xC3) and self.looks_like_prologue(nxt):
                            seeds.append(nxt)
                        nxt += 1
                    va = nxt
            seeds = [v for v in seeds if v not in self.insns]
            if seeds:
                self.funcs.update(seeds)
                self.trace(seeds)
                added = True

    PROLOGUES = [
        b"\x55\x8b\xec",        # push ebp; mov ebp, esp
        b"\x83\xec",            # sub esp, imm8
        b"\x81\xec",            # sub esp, imm32
        b"\x6a\xff\x68",        # push -1; push handler (SEH)
        b"\x56\x8b\xf1",        # push esi; mov esi, ecx  (thiscall)
        b"\x53\x56\x57",        # push ebx/esi/edi
        b"\x56\x57",
        b"\x8b\x44\x24",        # mov eax, [esp+x]
        b"\x8b\x4c\x24",
        b"\x8b\x54\x24",
        b"\xd9\x44\x24",        # fld dword [esp+x]
        b"\x51\x56",
        b"\x8b\x81", b"\x8b\x41", b"\x8b\x01", b"\x8b\xc1",
        b"\xa1",                # mov eax, [abs]
        b"\x33\xc0",            # xor eax, eax
        b"\xb8",                # mov eax, imm32
        b"\xc2", b"\xc3",       # ret
        b"\xe9",                # jmp (thunk)
        b"\xff\x25",            # jmp [import]
    ]

    def looks_like_prologue(self, va):
        b = self.x.read(va, 3)
        if not any(b.startswith(p) for p in self.PROLOGUES):
            return False
        prev = self.x.read(va - 1, 1)
        if prev and prev[0] not in (0xCC, 0x90, 0xC3, 0xC2) and va % 16:
            return False
        return True

    def find_strings(self):
        for s in self.x.sections:
            if s.name not in (".rdata", ".data"):
                continue
            blob = self.x.data[s.raw_addr:s.raw_addr + s.raw_size]
            for m in re.finditer(rb"[\x09\x0a\x0d\x20-\x7e]{4,}\x00", blob):
                va = s.vaddr + m.start()
                if va % 4 == 0 or va in self.data_refs or (m.start() and blob[m.start() - 1] == 0):
                    self.strings[va] = m.group()[:-1].decode("latin-1")

    def run(self, extra_seeds=()):
        t0 = time.time()
        self.claimed_data = set()
        self.find_rtti()
        seeds = [self.x.entry] + list(extra_seeds)
        for vt, (cls, off, entries) in self.vtables.items():
            seeds.extend(entries)
        for a in self.user_names:
            if self.code_sec(a) and a in self.funcs:
                seeds.append(a)
        for s in self.code_secs:
            seeds.append(s.vaddr)
        self.funcs.update(seeds)
        self.trace(seeds)
        log(f"  descent: {len(self.insns)} insns, {len(self.funcs)} funcs ({time.time()-t0:.1f}s)")
        ptrs = [p for p in self.scan_code_pointers() if p not in self.insns]
        self.funcs.update(ptrs)
        self.trace(ptrs)
        log(f"  data ptrs: {len(self.insns)} insns, {len(self.funcs)} funcs ({time.time()-t0:.1f}s)")
        self.sweep_gaps()
        log(f"  gap sweep: {len(self.insns)} insns, {len(self.funcs)} funcs ({time.time()-t0:.1f}s)")
        self.funcs = {f for f in self.funcs if f in self.insns}
        self.find_strings()
        self.assign_names()

    def assign_names(self):
        n = self.names
        for t, o in self.x.kernel_imports:
            n[t] = "__imp__" + EXPORTS.get(o, f"ord_{o}")
        for vt, (cls, off, entries) in self.vtables.items():
            base = ident(cls)
            suffix = f"_{off:X}" if off else ""
            n.setdefault(vt, f"{base}__vftable{suffix}")
            for i, f in enumerate(entries):
                n.setdefault(f, f"{base}__vfunc_{i:02X}")
        for td, name in self.typedescs.items():
            d = demangle_rtti(name)
            n.setdefault(td, ident(d or name) + "__RTTI_TypeDescriptor")
        n[self.x.entry] = "_mainXapiStartup"  # XAPI entry stub (mainCRTStartup)
        for a in sorted(self.funcs):
            n.setdefault(a, f"func_{a:08X}")
        for a in sorted(self.labels):
            n.setdefault(a, f"loc_{a:08X}")
        for a in self.jump_tables:
            n.setdefault(a, f"jtbl_{a:08X}")
        for a in self.strings:
            n.setdefault(a, f"str_{a:08X}")
        for a in self.data_refs:
            n.setdefault(a, f"dat_{a:08X}")
        n.update(self.user_names)

    # -- output ----------------------------------------------------------
    def sym(self, v):
        return self.names.get(v)

    HEX = re.compile(r"0x[0-9a-f]+")

    def symbolize(self, op_str):
        def rep(m):
            v = int(m.group(), 16)
            s = self.sym(v)
            return s if s else m.group()
        return self.HEX.sub(rep, op_str)

    def comment_for(self, insn_va, op_str):
        out = []
        for m in self.HEX.finditer(op_str):
            v = int(m.group(), 16)
            if v in self.strings:
                t = self.strings[v]
                t = t if len(t) <= 60 else t[:57] + "..."
                out.append(repr(t))
        return "; " + ", ".join(out) if out else ""

    def write(self, outdir, only=None):
        os.makedirs(outdir, exist_ok=True)
        for s in self.x.sections:
            if only and s.name not in only:
                continue
            fn = os.path.join(outdir, s.name.lstrip(".").lower() + ".s")
            with open(fn, "w") as f:
                self.write_section(f, s)
            log(f"  wrote {fn}")

    def write_section(self, f, s):
        flags = "|".join(s.flag_names())
        f.write(f"/* section {s.name}  vaddr {s.vaddr:08X}  size {s.raw_size:#x}  ({flags}) */\n")
        f.write(f".section {s.name}\n\n")
        va = s.vaddr
        end = s.vaddr + s.raw_size
        is_code = s.name in CODE_SECTIONS
        label_points = set(self.names)
        sorted_labels = sorted(a for a in label_points if s.vaddr <= a < end)
        while va < end:
            name = self.names.get(va)
            if name:
                if va in self.funcs:
                    f.write("\n")
                    xr = self.xrefs.get(va)
                    if xr:
                        f.write(f"/* {len(xr)} xref(s) */\n")
                    f.write(f"glabel {name}\n")
                else:
                    f.write(f"{name}:\n")
            if is_code and va in self.insns:
                size, mn, ops, raw = self.insns[va]
                text = f"{mn} {self.symbolize(ops)}".rstrip()
                cmt = self.comment_for(va, ops)
                f.write(f"/* {va:08X} {raw.hex(' '):<30} */  {text:<48}{cmt}\n".rstrip() + "\n")
                va += size
                continue
            # data: run until next label / insn / jump table entry boundary
            nxt_label = bisect.bisect_right(sorted_labels, va)
            stop = sorted_labels[nxt_label] if nxt_label < len(sorted_labels) else end
            if is_code:
                p = va + 1
                while p < stop and p not in self.insns:
                    p += 1
                stop = p
            if va in self.jump_tables:
                for i in range(self.jump_tables[va]):
                    a = va + i * 4
                    v = self.u32(a)
                    f.write(f"/* {a:08X} {self.x.read(a, 4).hex(' '):<30} */  .long {self.sym(v) or hex(v)}\n")
                va += self.jump_tables[va] * 4
                continue
            if va in self.strings and not is_code:
                t = self.strings[va]
                ln = len(t) + 1
                raw = self.x.read(va, ln)
                if ln <= stop - va:
                    for i in range(0, ln, 16):
                        chunk = raw[i:i + 16]
                        if i == 0:
                            f.write(f"/* {va+i:08X} {chunk.hex(' '):<47} */  .asciz {encode_c(t)}\n")
                        else:
                            f.write(f"/* {va+i:08X} {chunk.hex(' '):<47} */\n")
                    va += ln
                    continue
            # pointers in data sections
            if not is_code and va % 4 == 0 and stop - va >= 4:
                v = self.u32(va)
                if self.sym(v) and self.sym(v) != name:
                    f.write(f"/* {va:08X} {self.x.read(va, 4).hex(' '):<47} */  .long {self.sym(v)}\n")
                    va += 4
                    continue
            n = min(stop - va, 16 - (va % 16) if va % 16 else 16)
            n = max(n, 1)
            if not is_code and va % 4 == 0 and n >= 4:
                # break before the next symbolizable pointer
                for k in range(4, n, 4):
                    if self.sym(self.u32(va + k) or 0):
                        n = k
                        break
            raw = self.x.read(va, n)
            f.write(f"/* {va:08X} {raw.hex(' '):<47} */  .byte {', '.join(f'0x{c:02X}' for c in raw)}\n")
            va += n
        # bss (virtual size beyond raw data)
        if s.vsize > s.raw_size:
            f.write(f"\n/* {s.vsize - s.raw_size:#x} bytes of zero-initialised data (not stored in file) */\n")
            f.write(f"/* {end:08X} */  .skip {s.vsize - s.raw_size:#x}\n")

    def write_tables(self, outdir):
        with open(os.path.join(outdir, "functions.csv"), "w") as f:
            f.write("address,section,size,name,xrefs\n")
            fl = sorted(self.funcs)
            for i, a in enumerate(fl):
                s = self.code_sec(a)
                end = fl[i + 1] if i + 1 < len(fl) and self.code_sec(fl[i + 1]) is s else s.vaddr + s.raw_size
                f.write(f"{a:08X},{s.name},{end - a},{self.names[a]},{len(self.xrefs.get(a, ()))}\n")
        with open(os.path.join(outdir, "vtables.csv"), "w") as f:
            f.write("address,class,offset,entries\n")
            for vt in sorted(self.vtables):
                cls, off, ent = self.vtables[vt]
                f.write(f"{vt:08X},{cls},{off},{len(ent)}\n")
        with open(os.path.join(outdir, "symbols.txt"), "w") as f:
            for a in sorted(self.names):
                f.write(f"{a:08X} {self.names[a]}\n")
        with open(os.path.join(outdir, "kernel_imports.csv"), "w") as f:
            f.write("thunk,ordinal,name\n")
            for t, o in self.x.kernel_imports:
                f.write(f"{t:08X},{o},{EXPORTS.get(o, '')}\n")


def ident(name):
    """Turn a (possibly still mangled) class name into an assembler symbol."""
    name = name.replace("::", "__")
    if name.startswith(".?A"):
        name = "rtti_" + name[4:]
    name = re.sub(r"[^A-Za-z0-9_]", "_", name)
    return re.sub(r"_{3,}", "__", name).strip("_")


def encode_c(t):
    out = []
    for c in t:
        if c == '"':
            out.append('\\"')
        elif c == "\\":
            out.append("\\\\")
        elif c == "\n":
            out.append("\\n")
        elif c == "\r":
            out.append("\\r")
        elif c == "\t":
            out.append("\\t")
        else:
            out.append(c)
    return '"' + "".join(out) + '"'


def log(msg):
    print(msg, file=sys.stderr, flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("xbe")
    ap.add_argument("-o", "--out", default="asm")
    ap.add_argument("--symbols", default=os.path.join(os.path.dirname(__file__), "..", "config", "symbols.txt"))
    ap.add_argument("--sections", help="comma separated list of sections to write")
    a = ap.parse_args()
    x = xbelib.parse(a.xbe)
    d = Disassembler(x, a.symbols)
    log("analysing...")
    d.run()
    log(f"{len(d.funcs)} functions, {len(d.insns)} instructions, "
        f"{len(d.vtables)} vtables, {len(d.jump_tables)} jump tables, {len(d.strings)} strings")
    only = set(a.sections.split(",")) if a.sections else None
    d.write(a.out, only)
    d.write_tables(a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
