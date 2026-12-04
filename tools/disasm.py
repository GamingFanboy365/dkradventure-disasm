#!/usr/bin/env python3
"""Recursive-descent x86 disassembler for default.xbe.

Produces one listing per XBE section in asm/ plus symbol / function tables.
Every byte of every section appears exactly once in the listings, in the form

    /* VADDR    RAW BYTES                */  mnemonic operands   ; comment

so `tools/verify.py` can rebuild the sections from the listings and check them
against the original executable byte for byte.

Names come from (in priority order):
  1. config/symbols.txt      hand-written:  ADDRESS NAME [func]  # comment
  2. build/xdk_symbols.txt  XDK library signatures (tools/xdksig.py)
  3. analysis passes        Lua bindings (luaL_reg tables), RTTI scalar
                            deleting destructors
  4. kernel thunk table     xboxkrnl ordinals
  5. MSVC RTTI              vtables -> Class__vftable, Class__vfunc_NN
  6. auto names             func_XXXXXXXX, loc_XXXXXXXX, jtbl_, str_, dat_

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
BITWISE_MNEMONICS = frozenset(("and", "or", "xor", "test"))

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
    def __init__(self, xbe, symbols_path=None, lib_symbols_path=None):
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
        self.forced_labels = set()  # "ADDR name label" lines: never a function start
        self.comments = {}
        self.xrefs = collections.defaultdict(set)
        self.strings = {}          # addr -> decoded text
        self.lib_names = {}
        self.data_ranges = []      # (start, end) of tables inside code sections
        if symbols_path and os.path.exists(symbols_path):
            self.load_symbols(symbols_path)
            dr = os.path.join(os.path.dirname(symbols_path), "data_ranges.txt")
            if os.path.exists(dr):
                for l in open(dr):
                    f = l.split("#")[0].split()
                    if len(f) >= 2:
                        self.data_ranges.append((int(f[0], 16), int(f[1], 16)))
        if lib_symbols_path and os.path.exists(lib_symbols_path):
            self.load_symbols(lib_symbols_path, into=self.lib_names)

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

    def load_symbols(self, path, into=None):
        into = self.user_names if into is None else into
        for line in open(path, encoding="utf-8"):
            line = line.split("#", 1)[0].strip()
            if not line:
                continue
            parts = line.split()
            addr = int(parts[0], 16)
            into[addr] = parts[1]
            if len(parts) > 2 and parts[2] == "func":
                self.funcs.add(addr)
            elif len(parts) > 2 and parts[2] == "label":
                self.forced_labels.add(addr)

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
                    # a short string right after the vtable ('W: \0' = 0x00203A57)
                    # can look like a code address; real entries are 16-aligned
                    # except _purecall, whose low byte is not printable
                    b = f.to_bytes(4, "little")
                    if f % 16 and b[3] == 0 and all(32 <= c < 127 for c in b[:3]):
                        break
                    entries.append(f)
                    p += 4
                    if dwords.get(p) in cols:  # next vtable's COL pointer
                        break
                self.vtables[vt] = (cls, off, entries)
        self.typedescs = tds
        self.cols = cols
        # class hierarchy: COL+16 -> ClassHierarchyDescriptor
        self.hierarchy = {}
        for col, (tdname, off) in cols.items():
            chd = dwords.get(col + 16)
            if chd is None or chd not in dwords:
                continue
            nbase = dwords.get(chd + 8, 0)
            bca = dwords.get(chd + 12)
            if not bca or nbase > 64:
                continue
            bases = []
            for i in range(nbase):
                bcd = dwords.get(bca + 4 * i)
                td = dwords.get(bcd) if bcd else None
                if td in tds:
                    bases.append(demangle_rtti(tds[td]) or tds[td])
            if bases:
                self.hierarchy[bases[0]] = bases[1:]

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
                        if insn.mnemonic in BITWISE_MNEMONICS:
                            continue  # a bit mask, never an address
                        if insn.mnemonic in ("mov", "push") and self.code_sec(tgt):
                            self.imm_code_ptrs.add(tgt)  # callback stored by code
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
                            self.call_targets.add(tgt)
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

    def repair_jump_tables(self, weak_seeds):
        """A data-pointer seed can land inside a jump table that the descent
        had not reached yet (a 16-byte aligned entry that happens to match a
        value in .data).  The table reader then stops at the decoded bytes.
        When the next dword is a plausible case target and the code there was
        only ever reached from such a seed, discard that decoding and read the
        rest of the table."""
        jumps = {}
        for a, (_sz, mn, ops, _raw) in self.insns.items():
            if mn == "jmp" and "*4" in ops:
                t = self.mem_operand_jt_from_text(ops)
                if t in self.jump_tables:
                    jumps[t] = a
        repaired = 0
        for table, jva in jumps.items():
            p = table + 4 * self.jump_tables[table]
            if p not in self.insns or p not in weak_seeds or self.xrefs.get(p):
                continue
            v = self.u32(p)
            if v is None or not (jva - 0x10000 < v < table) or v not in self.insns:
                continue
            # drop the bogus run: from p up to the next instruction reached
            # from elsewhere
            va = p
            gone = set()
            while va in self.insns and (va == p or not self.xrefs.get(va)):
                nxt = va + self.insns[va][0]
                del self.insns[va]
                self.funcs.discard(va)
                self.labels.discard(va)
                gone.add(va)
                va = nxt
            for refs in self.xrefs.values():
                refs -= gone
            work = []
            n = self.jump_tables.pop(table)
            self.read_jump_table(jva, table, work)
            self.trace(work)
            repaired += self.jump_tables.get(table, 0) - n
        if repaired:
            log(f"  repaired jump tables: {repaired} more entries")

    @staticmethod
    def mem_operand_jt_from_text(ops):
        m = re.search(r"\+ 0x([0-9a-f]+)\]", ops)
        return int(m.group(1), 16) if m else None

    def note_data_ref(self, frm, tgt):
        if self.in_image(tgt):
            self.data_refs.add(tgt)
            self.xrefs[tgt].add(frm)

    def scan_code_pointers(self, any_boundary=False):
        """Function pointers stored in data sections (vtables, callbacks).
        any_boundary: return every value that lands in a code section."""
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
                if any_boundary or v == cs.vaddr or (prev and prev[0] in (0xCC, 0x90, 0xC3)) or v % 16 == 0:
                    seeds.append(v)
        return seeds

    def sweep_gaps(self):
        """Disassemble unreached gaps that start like functions."""
        added = True
        rounds = 0
        while added and rounds < 64:
            added = False
            rounds += 1
            seeds = []
            for s in self.code_secs:
                va = s.vaddr
                end = s.vaddr + s.raw_size
                prev_term = False
                while va < end:
                    if va in self.insns:
                        mn = self.insns[va][1]
                        prev_term = mn in ("ret", "jmp")
                        va += self.insns[va][0]
                        continue
                    if prev_term and self.validates_as_code(va, packed=True):
                        seeds.append(va)
                        prev_term = False
                        va += 1
                        while va < end and va not in self.insns:
                            va += 1
                        continue
                    prev_term = False
                    if va in self.claimed_data:
                        va += 1
                        continue
                    b = self.x.read(va, 1)[0]
                    if b in PAD_BYTES:
                        va += 1
                        continue
                    if (self.looks_like_prologue(va) and not self.garbage_start(va)) \
                            or self.validates_as_code(va):
                        seeds.append(va)
                    # skip to the next decoded instruction
                    nxt = va + 1
                    while nxt < end and nxt not in self.insns and nxt not in self.claimed_data:
                        if self.x.read(nxt - 1, 1)[0] in (0xCC, 0x90, 0xC3) and \
                                ((self.looks_like_prologue(nxt) and not self.garbage_start(nxt))
                                 or self.validates_as_code(nxt)):
                            seeds.append(nxt)
                        nxt += 1
                    va = nxt
            seeds = [v for v in seeds if v not in self.insns]
            if seeds:
                self.funcs.update(seeds)
                # trace() pops from the end: hand it the seeds highest
                # address first so code is traced in address order.  A switch
                # then reads its jump table before a later seed that lands on
                # the table can decode the entries as instructions.
                self.trace(sorted(seeds, reverse=True))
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

    BAD_MNEMONICS = {"in", "out", "insb", "insd", "outsb", "outsd", "hlt", "cli", "sti",
                     "arpl", "bound", "into", "les", "lds", "aaa", "aas", "daa", "das",
                     "aam", "aad", "salc", "int1", "iretd", "lock", "wait", "sahf", "lahf",
                     "retf", "pushal", "popal"}

    def garbage_start(self, va, count=8):
        """True when the first few instructions at va decode as data
        (add [eax], al pairs, privileged or never-compiled opcodes, or a
        run of identifier text such as a register or opcode name table)."""
        head = self.x.read(va, 8)
        if len(head) == 8 and all(0x30 <= c <= 0x39 or 0x41 <= c <= 0x5A or
                                  0x61 <= c <= 0x7A or c == 0x5F for c in head):
            return True
        p = va
        for _ in range(count):
            insn = self.decode_at(p)
            if insn is None or insn.mnemonic in self.BAD_MNEMONICS or insn.bytes[:2] == b"\0\0":
                return True
            if x86.X86_GRP_RET in set(insn.groups) or insn.id == x86.X86_INS_JMP:
                return False
            p += insn.size
        return False

    def validates_as_code(self, va, limit=4096, packed=False):
        """Speculatively decode from va; accept only clean straight-line code
        that ends in ret/jmp after a 16-byte aligned start or padding
        (or, with packed=True, directly after a ret/jmp)."""
        prev = self.x.read(va - 1, 1)
        if not packed and va % 16 and not (prev and prev[0] in (0xCC, 0x90)):
            return False
        if self.x.read(va, 2) == b"\0\0" or self.garbage_start(va):
            return False
        p = va
        n = 0
        while p < va + limit:
            if p in self.claimed_data:
                return False
            if p in self.insns:
                return n >= 2
            insn = self.decode_at(p)
            if insn is None or insn.mnemonic in self.BAD_MNEMONICS or insn.id == x86.X86_INS_INT3:
                return False
            if insn.bytes[:2] == b"\0\0":  # add [eax], al: almost always data
                return False
            n += 1
            g = set(insn.groups)
            if x86.X86_GRP_RET in g or insn.id == x86.X86_INS_JMP:
                return n >= 2
            p += insn.size
        return False

    def looks_like_prologue(self, va):
        b = self.x.read(va, 3)
        if not any(b.startswith(p) for p in self.PROLOGUES):
            return False
        prev = self.x.read(va - 1, 1)
        if prev and prev[0] not in (0xCC, 0x90, 0xC3, 0xC2) and va % 16:
            return False
        return True

    def drop_fallthrough_starts(self):
        """A function never begins where the previous instruction falls
        through (MSVC does not share tails across functions).  Starts like
        that came from coincidental values in the data-pointer scan; drop
        them unless something else vouches for them."""
        vt_entries = {f for (_c, _o, ents) in self.vtables.values() for f in ents}
        keep = self.call_targets | vt_entries | set(self.user_names) | \
            set(self.lib_names) | {self.x.entry} | {s.vaddr for s in self.code_secs}
        ends = {}
        for a, (sz, mn, ops, _raw) in self.insns.items():
            ends[a + sz] = (mn, ops)
        dropped = 0
        # MSVC aligns loop heads with multi-byte NOPs (lea esp,[esp] etc.)
        # and jumps over them into the loop; padding there is not the start
        # of a new function.
        nop_padding = (b"\x8d\xa4\x24\x00\x00\x00\x00", b"\x8d\x9b\x00\x00\x00\x00",
                       b"\x8d\x64\x24\x00", b"\x8d\x49\x00", b"\x8b\xff", b"\x90")
        for f in list(self.funcs):
            if f in self.call_targets or f in vt_entries or f not in self.insns:
                continue
            prev = ends.get(f)
            raw = self.insns[f][3]
            if not prev or prev[0] != "jmp" or not any(raw == p for p in nop_padding):
                continue
            try:
                target = int(prev[1], 16)
            except ValueError:
                continue
            if f < target <= f + 16:
                self.funcs.discard(f)
                self.labels.add(f)
                dropped += 1
        for f in list(self.funcs):
            mn = ends.get(f)
            mn = mn and mn[0]
            if mn is None or f in keep:
                continue
            if mn not in ("ret", "jmp", "int3") and not mn.startswith("ret"):
                self.funcs.discard(f)
                self.labels.add(f)
                dropped += 1
        # switch cases and branch targets after a return: reached only by a
        # jump table or conditional jumps from the code just before them
        ptr_vals = set(self.scan_code_pointers())
        order = sorted(self.funcs)
        prev_start = None
        for f in order:
            xr = self.xrefs.get(f)
            if prev_start is None or f in keep or f in ptr_vals or not xr or \
                    not all(prev_start <= r < f and r in self.insns for r in xr):
                prev_start = f
                continue
            kinds = {self.insns[r][1] for r in xr}
            via_table = any(self.insns[r][1] == "jmp" and "*4" in self.insns[r][2] for r in xr)
            if via_table or all(k.startswith("j") and k != "jmp" for k in kinds):
                self.funcs.discard(f)
                self.labels.add(f)
                dropped += 1
            else:
                prev_start = f
        log(f"  dropped {dropped} fall-through function starts")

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
        for lo, hi in self.data_ranges:
            self.claimed_data.update(range(lo, hi))
        self.call_targets = set()
        self.imm_code_ptrs = set()
        self.find_rtti()
        seeds = [self.x.entry] + list(extra_seeds)
        for vt, (cls, off, entries) in self.vtables.items():
            seeds.extend(entries)
        for a in list(self.user_names) + list(self.lib_names):
            if self.code_sec(a) and a in self.funcs:
                seeds.append(a)
        for s in self.code_secs:
            seeds.append(s.vaddr)
        seeds = [v for v in seeds if v not in self.claimed_data]
        self.funcs.update(seeds)
        self.trace(seeds)
        log(f"  descent: {len(self.insns)} insns, {len(self.funcs)} funcs ({time.time()-t0:.1f}s)")
        # a "pointer" that lands inside an instruction the descent already
        # decoded is a constant (0x20000, 0x30000, ...), not a function
        interior = set()
        for a, (sz, *_rest) in self.insns.items():
            interior.update(range(a + 1, a + sz))
        # (and one whose first instructions decode as data is a pointer into
        # a table that happens to sit in a code section)
        ptrs = [p for p in self.scan_code_pointers()
                if p not in self.insns and p not in interior
                and not self.garbage_start(p)]
        del interior
        self.funcs.update(ptrs)
        self.trace(ptrs)
        # a pointer to an instruction already decoded as the continuation of
        # another function (e.g. handler tables whose entries sit back to
        # back after a ret) starts a function when the code before it ends
        ends_at = {}
        for a, (sz, mn, *_r) in self.insns.items():
            ends_at[a + sz] = mn
        back = [p for p in self.scan_code_pointers(any_boundary=True)
                if p in self.insns and p not in self.funcs
                and ends_at.get(p) in ("ret", "jmp")]
        del ends_at
        self.funcs.update(back)
        log(f"  data ptrs into decoded code: {len(back)} more funcs")
        log(f"  data ptrs: {len(self.insns)} insns, {len(self.funcs)} funcs ({time.time()-t0:.1f}s)")
        # function pointers written by code (mov [table], offset fn) that no
        # call or data pointer reaches, e.g. DirectSound's HRTF routine table;
        # only clean prologues that decode as straight-line code count
        interior = set()
        for a, (sz, *_rest) in self.insns.items():
            interior.update(range(a + 1, a + sz))
        imm = sorted(p for p in self.imm_code_ptrs
                     if p not in self.insns and p not in interior
                     and any(self.x.read(p, 3).startswith(q) for q in self.PROLOGUES)
                     and self.validates_as_code(p, packed=True))
        del interior
        self.funcs.update(imm)
        self.trace(imm)
        log(f"  code imm ptrs: {len(imm)} more funcs")
        self.sweep_gaps()
        log(f"  gap sweep: {len(self.insns)} insns, {len(self.funcs)} funcs ({time.time()-t0:.1f}s)")
        self.repair_jump_tables(set(ptrs) - self.call_targets)
        # library names that land on a decoded instruction are function entries
        # (names that land on data, e.g. D3D render-state globals, stay labels)
        self.funcs.update(a for a in self.lib_names if a in self.insns)
        # tail calls: a jmp to a 16-byte aligned address right after int3
        # padding enters a function that may have no other reference
        for a, (_sz, mn, ops, _raw) in self.insns.items():
            if mn == "jmp" and ops.startswith("0x"):
                t = int(ops, 16)
                if t % 16 == 0 and t in self.insns and t not in self.funcs \
                        and self.x.read(t - 1, 1) == b"\xcc":
                    self.funcs.add(t)
        self.funcs = {f for f in self.funcs if f in self.insns}
        # keep only starts on the instruction stream the listing prints; a
        # start inside another instruction came from overlapping decoding
        on_path = set()
        for s in self.code_secs:
            va, end = s.vaddr, s.vaddr + s.raw_size
            while va < end:
                if va in self.insns:
                    on_path.add(va)
                    va += self.insns[va][0]
                else:
                    va += 1
        self.funcs = {f for f in self.funcs if f in on_path}
        del on_path
        self.drop_fallthrough_starts()
        # a "function" that is a lone int3 is alignment padding some pointer or
        # sweep happened to land on (named entries are kept)
        pad = [f for f in self.funcs if self.insns[f][1] == "int3"
               and f not in self.user_names and f not in self.lib_names]
        for f in pad:
            self.funcs.discard(f)
            del self.insns[f]
        for f in self.forced_labels:
            if f in self.funcs:
                self.funcs.discard(f)
                self.labels.add(f)
        self.find_strings()
        self.sorted_insns = sorted(self.insns)
        self.sorted_funcs = sorted(self.funcs)
        self.auto_names = {}
        self.find_lua_tables()
        self.find_lua_method_tables()
        self.find_destructors()
        self.find_constructors()
        self.find_profiled_allocations()
        self.find_class_name_getters()
        self.find_class_registrations()
        self.find_serialisers()
        self.name_virtuals()
        self.find_this_calls()
        self.find_atexit_destructors()
        self.assign_names()

    # -- higher level naming passes ---------------------------------------
    LUA_STDLIBS = {"base", "coroutine", "debug", "math", "string", "table", "io", "os"}

    def func_containing(self, va):
        i = bisect.bisect_right(self.sorted_funcs, va) - 1
        return self.sorted_funcs[i] if i >= 0 else None

    def insns_after(self, va, count):
        i = bisect.bisect_left(self.sorted_insns, va)
        return [(a, self.insns[a]) for a in self.sorted_insns[i:i + count]]

    def cstr_ident(self, va):
        t = self.x.cstr(va) if self.in_image(va) else ""
        return t if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,63}", t or "") else None

    def find_lua_tables(self):
        """Find luaL_reg {name, func} arrays and name the C functions."""
        text = self.code_sec(self.x.entry)
        self.lua_libs = {}
        for s in self.x.sections:
            if s.name not in (".data", ".rdata"):
                continue
            va, end = s.vaddr, s.vaddr + s.raw_size - 8
            while va < end:
                entries = []
                p = va
                while p < end:
                    a, f = self.u32(p), self.u32(p + 4)
                    nm = self.cstr_ident(a)
                    if nm and text.vaddr <= f < text.vaddr + text.raw_size and f in self.insns:
                        entries.append((nm, f))
                        p += 8
                    else:
                        break
                if len(entries) >= 2 and self.u32(p) == 0 and self.u32(p + 4) == 0:
                    lib = self.lua_lib_name(va)
                    self.lua_libs[va] = (lib, entries)
                    va = p + 8
                else:
                    va += 4
        an = self.auto_names
        for tbl, (lib, entries) in self.lua_libs.items():
            std = lib in self.LUA_STDLIBS
            an[tbl] = f"luaReg_{lib}" if std else f"LuaReg_{lib}"
            for nm, f in entries:
                an.setdefault(f, f"lua_{lib}_{nm}" if std else f"Lua_{lib}_{nm}")
            reg = getattr(self, "_lua_reg_func", {}).get(tbl)
            if reg is not None:
                an.setdefault(reg, f"luaopen_{lib}" if std else f"LuaRegister_{lib}")
                if not std:
                    # engine libraries push one closure per entry that
                    # dispatches through the table by upvalue index
                    for a, (_sz, mn, ops, _raw) in self.insns_after(reg, 60):
                        if mn == "ret":
                            break
                        if mn == "push" and ops.startswith("0x") and int(ops, 16) in self.funcs:
                            an.setdefault(int(ops, 16), f"LuaDispatch_{lib}")
                            break

    def lua_lib_name(self, tbl):
        self._lua_reg_func = getattr(self, "_lua_reg_func", {})
        for ref in sorted(self.xrefs.get(tbl, ())):
            if ref not in self.insns:
                continue
            following = self.insns_after(ref, 40)
            # luaL_openlib(L, NULL, reg, 0) -> base library
            if len(following) > 1 and following[0][1][1] == "push" and \
                    following[1][1][1] == "push" and following[1][1][2] == "0":
                self._lua_reg_func[tbl] = self.func_containing(ref)
                return "base"
            for a, (_sz, mn, ops, _raw) in following[1:]:
                if mn == "ret":
                    break
                if mn == "push" and ops.startswith("0x"):
                    nm = self.cstr_ident(int(ops, 16))
                    if nm:
                        self._lua_reg_func[tbl] = self.func_containing(ref)
                        return nm
        return f"lib_{tbl:08X}"

    def find_lua_method_tables(self):
        """Script classes (Vehicle:, Agent:, Trigger:) use 16-byte entries
        {const char *name, 0, member-function pointer, this-adjust}; the
        pointers are filled in by C++ static initialisers at startup."""
        writes = {}
        regs = {}
        for a in self.sorted_insns:
            _sz, mn, ops, _raw = self.insns[a]
            if mn == "mov":
                m = re.fullmatch(r"(e[a-d]x), (0x[0-9a-f]+)", ops)
                if m:
                    v = int(m.group(2), 16)
                    regs[m.group(1)] = v if v in self.insns else None
                    continue
                m = re.fullmatch(r"dword ptr \[(0x[0-9a-f]+)\], (e[a-d]x)", ops)
                if m and regs.get(m.group(2)):
                    writes[int(m.group(1), 16)] = regs[m.group(2)]
                    continue
            if mn in ("call", "ret", "jmp"):
                regs = {}
        ents = {}
        for slot, f in writes.items():
            e = slot - 8
            if not self.in_image(e) or self.x.va_to_off(e) is None:
                continue
            nm = self.cstr_ident(self.u32(e) or 0)
            if nm:
                ents[e] = (nm, f)
        tables, cur = [], []
        for e in sorted(ents):
            if cur and e != cur[-1][0] + 16:
                tables.append(cur)
                cur = []
            cur.append((e,) + ents[e])
        if cur:
            tables.append(cur)
        self.lua_classes = {}
        for t in tables:
            if len(t) < 2:
                continue
            start = t[0][0]
            cls = None
            needle = f"0x{start:x}"
            refs = set(self.xrefs.get(start, ())) | {
                a for a in self.sorted_insns if needle in self.insns[a][2]}
            for ref in sorted(refs):
                for a, (_sz, mn, ops, _raw) in self.insns_after(ref, 6):
                    if mn == "push" and ops.startswith("0x"):
                        cls = self.cstr_ident(int(ops, 16))
                        if cls:
                            self.auto_names.setdefault(self.func_containing(ref), f"LuaClass_{cls}__thunk")
                            break
                if cls:
                    break
            cls = cls or f"class_{start:08X}"
            self.lua_classes[start] = (cls, [(n, f) for _e, n, f in t])
            self.auto_names[start] = f"LuaMethods_{cls}"
            for ref in refs:
                fn = self.func_containing(ref)
                if fn is not None:
                    self.auto_names.setdefault(fn, f"LuaClass_{cls}__Register")
        users = collections.Counter(f for _c, ms in self.lua_classes.values() for _n, f in ms)
        for cls, methods in self.lua_classes.values():
            for n, f in methods:
                owner = "ObjectProxy" if users[f] > 1 else cls
                self.auto_names.setdefault(f, f"Lua_{owner}_{n}")

    VT_STORE = re.compile(r"^dword ptr \[(e[a-z]{2})\], (0x[0-9a-f]+)$")

    def function_body(self, f):
        i = bisect.bisect_right(self.sorted_funcs, f)
        end = self.sorted_funcs[i] if i < len(self.sorted_funcs) else f + 0x10000
        j = bisect.bisect_left(self.sorted_insns, f)
        out = []
        while j < len(self.sorted_insns) and self.sorted_insns[j] < end:
            a = self.sorted_insns[j]
            out.append((a,) + self.insns[a])
            j += 1
        return out

    def find_constructors(self):
        """MSVC constructors store the vtable into `this` and return `this`;
        destructors reset it (own class first, then each base) and return
        nothing; functions that store a vtable into a fresh operator_new
        result are factories.  Only primary (offset 0) vtables are considered."""
        vt_entries = {e for _c, _o, ents in self.vtables.values() for e in ents}
        primary = {vt: cls for vt, (cls, off, _e) in self.vtables.items() if off == 0}
        new_fn = 0x001321B0
        an = self.auto_names
        ctor_of = collections.defaultdict(list)
        dtor_of = collections.defaultdict(list)
        for f in self.sorted_funcs:
            if f in an or f in self.user_names or f in self.lib_names:
                continue
            body = self.function_body(f)
            if not body or len(body) > 2000:
                continue
            this_regs = {"ecx"}
            fresh = set()          # registers holding an operator_new result
            this_store = []
            new_store = []
            returns_this = False
            for a, _sz, mn, ops, _raw in body:
                if mn == "mov":
                    m = re.fullmatch(r"(e[a-z]{2}), (e[a-z]{2})", ops)
                    if m:
                        dst, src = m.groups()
                        this_regs.discard(dst)
                        fresh.discard(dst)
                        if src in this_regs:
                            this_regs.add(dst)
                        if src in fresh:
                            fresh.add(dst)
                        continue
                    m = self.VT_STORE.match(ops)
                    if m and int(m.group(2), 16) in primary:
                        cls = primary[int(m.group(2), 16)]
                        if m.group(1) in this_regs:
                            this_store.append(cls)
                        elif m.group(1) in fresh:
                            new_store.append(cls)
                        continue
                    m = re.match(r"(e[a-z]{2}), ", ops)
                    if m:
                        this_regs.discard(m.group(1))
                        fresh.discard(m.group(1))
                elif mn == "call":
                    if ops.startswith("0x") and int(ops, 16) == new_fn:
                        fresh = {"eax"}
                    else:
                        fresh.discard("eax")
                    this_regs.discard("eax")
                    this_regs.discard("ecx")
                    this_regs.discard("edx")
                elif mn == "ret":
                    if "eax" in this_regs:
                        returns_this = True
                    break
            # did the function end by returning this?  (mov eax, <this reg>; ... ret)
            tail = body[-4:]
            for _a, _sz, mn, ops, _raw in tail:
                m = re.fullmatch(r"eax, (e[a-z]{2})", ops) if mn == "mov" else None
                if m and m.group(1) in ("esi", "edi", "ebx", "ecx", "ebp"):
                    returns_this = True
            if this_store and returns_this:
                ctor_of[this_store[-1]].append(f)
            elif this_store and not returns_this and f not in vt_entries:
                # a destructor resets the vtable to its own class first and to
                # each base after it; a constructor goes base -> derived and
                # always returns this, so it never lands here
                if all(b in (self.hierarchy.get(a) or []) for a, b in zip(this_store, this_store[1:])):
                    dtor_of[this_store[0]].append(f)
            elif new_store and not this_store and len(set(new_store)) == 1:
                an.setdefault(f, f"{ident(new_store[-1])}__new")
        for cls, fs in ctor_of.items():
            base = ident(cls)
            for k, f in enumerate(sorted(fs)):
                if f in vt_entries:
                    continue
                an.setdefault(f, f"{base}__ctor" if k == 0 else f"{base}__ctor_{k + 1}")
        taken = set(an.values()) | set(self.user_names.values())
        for cls, fs in dtor_of.items():
            base = ident(cls)
            k = 0
            for f in sorted(fs):
                if f in an:
                    continue
                name = f"{base}__dtor"
                while name in taken:
                    k += 1
                    name = f"{base}__dtor_{k + 1}"
                taken.add(name)
                an[f] = name

    def find_class_name_getters(self):
        """Virtual functions whose whole body is `mov eax, "<own class name>"; ret`
        are GetClassName; name_virtuals() then spreads the name to the slot."""
        an = self.auto_names
        for vt, (cls, off, entries) in self.vtables.items():
            if off:
                continue
            short = cls.split("::")[-1]
            for f in entries:
                body = self.insns_after(f, 2)
                if len(body) == 2 and body[0][1][1] == "mov" and body[1][1][1] == "ret":
                    m = re.fullmatch(r"eax, (0x[0-9a-f]+)", body[0][1][2])
                    if m and self.in_image(int(m.group(1), 16)):
                        if self.x.cstr(int(m.group(1), 16)) in (cls, short):
                            an.setdefault(f, f"{ident(cls)}__GetClassName")

    REGISTER_CLASS = 0x0017B830

    def find_class_registrations(self):
        """Static initialisers of the dynamic-creation registry (front-end
        layouts use _DYN_CREATE_): their whole body is
            push factory; push "BaseName"; push "ClassName"; call RegisterClass
        Name the stub ClassName__RegisterClass and the factory ClassName__Create."""
        an = self.auto_names
        an.setdefault(self.REGISTER_CLASS, "Oats_RegisterDynamicClass")
        n = 0
        for f in self.sorted_funcs:
            body = self.insns_after(f, 12)
            pushes = []
            hit = None
            keeps_this = False
            for _a, (_sz, mn, ops, _raw) in body:
                if mn == "mov" and ops.endswith(", ecx"):
                    keeps_this = True
                if mn == "push":
                    m = re.fullmatch(r"0x[0-9a-f]+", ops)
                    pushes.append(int(m.group(), 16) if m else None)
                elif mn == "call":
                    if ops == hex(self.REGISTER_CLASS) and len(pushes) >= 3:
                        hit = pushes[-3:]
                    break
                elif mn in ("ret", "jmp"):
                    break
            if not hit:
                continue
            factory, _base, name = hit
            if name is None or not self.in_image(name):
                continue
            cls = self.x.cstr(name)
            if not re.fullmatch(r"[A-Za-z_]\w*", cls or ""):
                continue
            # the variant that keeps and returns ecx is the constructor of a
            # static registrar object rather than a plain initialiser
            an.setdefault(f, f"{cls}__Registrar__ctor" if keeps_this else f"{cls}__RegisterClass")
            if factory in self.funcs:
                an.setdefault(factory, f"{cls}__Create")
            n += 1
        self.class_registrations = n

    FIELD_NAME = re.compile(r"^m[A-Z][A-Za-z0-9_-]*$")

    def find_serialisers(self):
        """Oats::cSerialiseObject: virtual slot 01 reads/writes the object's
        fields by name ("mBaseRect", "mAction-..."); an implementation that
        references two or more such names is Serialise."""
        an = self.auto_names
        for vt, (cls, off, entries) in self.vtables.items():
            if off or len(entries) < 2:
                continue
            f = entries[1]
            if f in an and "__vfunc_" not in an[f]:
                continue
            n = 0
            for _a, _sz, mn, ops, _raw in self.function_body(f):
                for h in re.findall(r"0x[0-9a-f]{6,8}", ops):
                    v = int(h, 16)
                    if v in self.strings and self.FIELD_NAME.match(self.strings[v]):
                        n += 1
            if n >= 2:
                an[f] = f"{ident(cls)}__Serialise"

    MEMPROF_PUSH = 0x001F6BE0

    def find_profiled_allocations(self):
        """The game wraps subsystem creation in memory-profiler scopes:
            Push("cFooManager"); p = operator_new(size); p->cFooManager(); Pop(...)
        The label names the constructor and the allocation gives sizeof."""
        an = self.auto_names
        self.class_sizes = {}
        self.profiled_ctors = []
        ins = self.sorted_insns
        for i, a in enumerate(ins):
            _sz, mn, ops, _raw = self.insns[a]
            if mn != "call" or not ops.startswith("0x") or int(ops, 16) != self.MEMPROF_PUSH:
                continue
            label = None
            for b in reversed(ins[max(0, i - 4):i]):
                m2, o2 = self.insns[b][1], self.insns[b][2]
                if m2 == "push" and o2.startswith("0x"):
                    t = self.x.cstr(int(o2, 16)) if self.in_image(int(o2, 16)) else ""
                    if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*(::[A-Za-z_][A-Za-z0-9_]*)*", t or ""):
                        label = t
                    break
            if not label:
                continue
            size = None
            for j in range(i + 1, min(i + 25, len(ins))):
                m2, o2 = self.insns[ins[j]][1], self.insns[ins[j]][2]
                if m2 == "push" and re.fullmatch(r"0x[0-9a-f]+|\d+", o2):
                    size = int(o2, 0)
                if m2 == "call" and o2.startswith("0x"):
                    tgt = int(o2, 16)
                    if tgt in (0x001321B0, 0x001321F0) and size:
                        # the constructor is the next call made with ecx = eax
                        for k in range(j + 1, min(j + 8, len(ins))):
                            m3, o3 = self.insns[ins[k]][1], self.insns[ins[k]][2]
                            if m3 == "call" and o3.startswith("0x"):
                                ctor = int(o3, 16)
                                prev = self.insns[ins[k - 1]]
                                if prev[1] == "mov" and prev[2] == "ecx, eax" and ctor in self.funcs:
                                    self.class_sizes[label] = size
                                    self.profiled_ctors.append((ctor, label, size))
                                    self.name_profiled_ctor(ctor, label)
                                break
                        break
                    if tgt == self.MEMPROF_PUSH:
                        break

    CLASS_LABEL = re.compile(r"^(?:[A-Za-z_]\w*::)*c[A-Z]\w*$")

    def name_profiled_ctor(self, ctor, label):
        """Labels shaped like a class (cFoo, Ns::cFoo) name the constructor.
        An RTTI name that ends with the label (Goblin::cSpriteRenderer for
        cSpriteRenderer) is kept; a constructor the vtable pass attributed to
        a different class is corrected (a class without a vtable whose first
        member is polymorphic looks like that member's constructor)."""
        if not self.CLASS_LABEL.match(label):
            return
        an = self.auto_names
        want = ident(label)
        old = an.get(ctor, "")
        if old.endswith("__ctor") or "__ctor_" in old:
            owner = old.rsplit("__ctor", 1)[0]
            if owner == want or owner.endswith("__" + want):
                return
        if old and not (old.endswith("__new") or "__vfunc_" in old or "__ctor" in old):
            return
        an[ctor] = f"{want}__ctor"

    def name_virtuals(self):
        """Give every virtual function its owning class, and spread known
        method names along each vtable slot family.

        owner(f at slot i of C) = the most-base class on C's primary-base
        chain whose vtable still holds f at slot i.  A slot family is all
        classes that inherit slot i from the same root; if exactly one method
        name is known anywhere in a family (hand, library or analysis name of
        the form Something__Method), all its implementations get
        Owner__Method."""
        by_class = {}
        for vt, (cls, off, entries) in self.vtables.items():
            if off == 0:
                by_class[cls] = entries
        def base_chain(c):
            # RTTI lists every base depth-first; classes without a vtable of
            # their own (abstract, optimised away) are skipped, not fatal
            return [b for b in (self.hierarchy.get(c) or []) if b in by_class]
        # functions used by several unrelated roots (e.g. _purecall) are skipped
        fam_of = {}
        owner = {}
        roots_using = collections.defaultdict(set)
        for c, ents in by_class.items():
            chain = base_chain(c)
            for i, f in enumerate(ents):
                root, o = c, c
                for b in chain:
                    if i >= len(by_class[b]):
                        break
                    root = b
                    if by_class[b][i] == f:
                        o = b
                fam_of[(c, i)] = (root, i)
                owner[(c, i)] = o
                roots_using[f].add((root, i))
        # identical-code-folded stubs (return 0, empty bodies, _purecall)
        # are shared by unrelated classes: name them neutrally
        shared = {f for f, r in roots_using.items() if len(r) > 1}
        for f in shared:
            if f not in self.user_names and f not in self.lib_names:
                self.auto_names.setdefault(f, f"shared_vfunc_{f:08X}")
        known = {}
        known.update(self.auto_names)
        known.update(self.lib_names)
        known.update(self.user_names)
        fam_names = collections.defaultdict(set)
        for (c, i), fam in fam_of.items():
            f = by_class[c][i]
            n = known.get(f, "")
            if f in shared or "__" not in n or "__vfunc_" in n or n.endswith("__new"):
                continue
            meth = n.split("__")[-1]
            if meth.startswith("ctor"):
                continue
            fam_names[fam].add(meth)
        an = self.auto_names
        def foreign_new(f, o):
            # "X__new" only says the function allocates an X; unless X is the
            # slot's own class (a clone), the slot says better what it is
            n = an.get(f, "")
            return "__new" in n and not re.fullmatch(re.escape(o) + r"__new(_[0-9A-F]{8})?", n)
        for (c, i), fam in fam_of.items():
            f = by_class[c][i]
            if f in shared or f in self.user_names or f in self.lib_names:
                continue
            o = ident(owner[(c, i)])
            names = fam_names.get(fam)
            if names and len(names) == 1:
                meth = next(iter(names))
                if f not in an or "__vfunc_" in an[f] or foreign_new(f, o):
                    an[f] = f"{o}__{meth}"
            elif f not in an or foreign_new(f, o):
                an[f] = f"{o}__vfunc_{i:02X}"
        self.vfunc_shared = shared

    THIS_REGS = ("esi", "edi", "ebx", "ebp")

    ATEXIT = 0x0021427B

    def find_atexit_destructors(self):
        """MSVC destroys global objects through `atexit`: a stub
        `push F; call atexit; pop ecx; ret` registers F, and F is
        `mov ecx, <global>; jmp Class::~Class`.  Name F
        atexit_<Class>_dtor_<global>, the stub atexit_register_<F>, and the
        global g_<Class>_<addr> when it has no better name."""
        known = {}
        known.update(self.auto_names)
        known.update(self.lib_names)
        known.update(self.user_names)
        an = self.auto_names
        for f in self.sorted_funcs:
            body = self.function_body(f)[:60]
            if not any(x[2] == "call" and x[3] == hex(self.ATEXIT) for x in body):
                continue
            regs = []
            for i in range(1, len(body)):
                if body[i][2] == "call" and body[i][3] == hex(self.ATEXIT) and body[i - 1][2] == "push":
                    m = re.fullmatch(r"0x[0-9a-f]+", body[i - 1][3])
                    if m:
                        regs.append(int(m.group(), 16))
            for g in regs:
                gb = self.insns_after(g, 2)
                if len(gb) == 2 and gb[0][1][1] == "mov" and gb[1][1][1] in ("jmp", "call"):
                    mm = re.fullmatch(r"ecx, (0x[0-9a-f]+)", gb[0][1][2])
                    tgt = gb[1][1][2]
                    tname = known.get(int(tgt, 16), "") if re.fullmatch(r"0x[0-9a-f]+", tgt) else ""
                    cm = re.fullmatch(r"(\w+?)__(?:dtor|Free)(?:_\w+)?", tname)
                    if mm and cm:
                        obj = int(mm.group(1), 16)
                        cls = cm.group(1)
                        if g not in self.user_names and (g not in an or an[g].startswith("func_")):
                            an[g] = f"atexit_{cls}_dtor_{obj:08X}"
                        if obj not in self.user_names and obj not in self.lib_names:
                            an.setdefault(obj, f"g_{cls}_{obj:08X}")
            if len(regs) == 1 and f not in self.user_names and f not in an:
                gname = an.get(regs[0]) or known.get(regs[0])
                if gname and not gname.startswith("func_"):
                    an[f] = f"dyninit_{gname[7:] if gname.startswith('atexit_') else gname}"

    def reads_ecx_first(self, f):
        """True if the first instruction touching ecx reads it (a __thiscall
        receiver), false if ecx is overwritten first or never used."""
        for _a, _sz, mn, ops, _raw in self.function_body(f)[:60]:
            if mn in ("ret", "jmp") and "ecx" not in ops:
                return False
            if not re.search(r"\becx\b", ops or ""):
                if mn == "call":
                    return False
                continue
            dest, _, src = (ops or "").partition(",")
            dest, src = dest.strip(), src.strip()
            if dest == "ecx" and mn in ("mov", "lea", "pop", "movzx", "movsx") and not re.search(r"\becx\b", src):
                return False
            if mn == "xor" and dest == "ecx" and src == "ecx":
                return False
            return True
        return False

    def find_this_calls(self):
        """Non-virtual methods: inside a function that belongs to class C,
        `mov <reg>, ecx` keeps `this`; a later `mov ecx, <reg>` followed
        (after any pushes) by `call F` passes the same object, so F is a
        method of C or of one of its bases.  F gets the most-derived class
        shared by every such caller (Class__method_ADDR: class known, method
        not); unrelated callers leave it alone.  Repeated so that newly
        classified methods classify their own callees."""
        classes = {}
        for c in set(self.hierarchy) | {cls for cls, _o, _e in self.vtables.values()}:
            classes.setdefault(ident(c), c)
        # classes without RTTI are known from their named ctors/dtors
        # (cString, Decal__cDecalManager)
        # (a hand name replaces the analysis name at the same address)
        for name in {**self.auto_names, **self.user_names}.values():
            m = re.fullmatch(r"((?:[A-Z][A-Za-z0-9]*__)?c[A-Z]\w*?)__(?:ctor|dtor)(?:_\w+)?", name)
            if m:
                classes.setdefault(m.group(1), m.group(1))
        # ... and from hand-named methods of namespaced classes
        # (MetallicaFX__cFX_Manager__Load -> MetallicaFX::cFX_Manager)
        for name in self.user_names.values():
            m = re.fullmatch(r"([A-Z][A-Za-z0-9]*__c[A-Z][A-Za-z0-9_]*?)__(?!.*__)[A-Za-z]\w*", name)
            if m:
                classes.setdefault(m.group(1), m.group(1))
        def global_class(short):
            # g_pFoo -> cFoo, or the one namespaced class Ns::cFoo
            if "c" + short in classes:
                return "c" + short
            hits = [k for k in classes if k.endswith("__c" + short)]
            return hits[0] if len(hits) == 1 else "c" + short
        for name in self.user_names.values():
            m = re.fullmatch(r"g_p([A-Z]\w*)", name)
            if m:
                c = global_class(m.group(1))
                classes.setdefault(c, c)
        def chain(c):
            return [c] + list(self.hierarchy.get(c) or [])
        def class_of(name):
            parts = name.split("__")
            for k in range(len(parts) - 1, 0, -1):
                c = classes.get("__".join(parts[:k]))
                if c:
                    return c
            return None
        an = self.auto_names
        # singletons: a hand-named global g_pFoo holds a cFoo*, so
        # `mov ecx, [g_pFoo]; call F` makes F a cFoo method
        global_this = {}
        for addr, name in self.user_names.items():
            m = re.fullmatch(r"g_p([A-Z]\w*)", name)
            if m:
                global_this[f"dword ptr [{hex(addr)}]"] = classes[global_class(m.group(1))]
        for _round in range(8):
            known = {}
            known.update(an)
            known.update(self.lib_names)
            known.update(self.user_names)
            seen = collections.defaultdict(set)
            # infer the class of other globals from the known methods called
            # through them (every such callee must agree on one class chain)
            gl_calls = collections.defaultdict(set)
            for f in self.sorted_funcs:
                g = None
                for _a, _sz, mn, ops, _raw in self.function_body(f):
                    if mn == "mov" and ops.startswith("ecx, dword ptr [0x"):
                        g = ops[5:]
                    elif mn == "call":
                        if g and re.fullmatch(r"0x[0-9a-f]+", ops):
                            gl_calls[g].add(int(ops, 16))
                        g = None
                    elif mn != "push" and ops.split(",")[0].strip() == "ecx":
                        g = None
            for g, callees in gl_calls.items():
                if g in global_this:
                    continue
                cls_seen = {class_of(known[c]) for c in callees if c in known}
                cls_seen.discard(None)
                if not cls_seen:
                    continue
                chains = [chain(c) for c in cls_seen]
                # the object is of the most-derived class among them; all must lie on one chain
                deepest = max(chains, key=len)
                if all(c in deepest for c in cls_seen):
                    global_this[g] = deepest[0]
            for f in self.sorted_funcs:
                ecx_global = None
                for _a, _sz, mn, ops, _raw in self.function_body(f):
                    if mn == "mov" and ops.startswith("ecx, "):
                        ecx_global = global_this.get(ops[5:])
                    elif mn == "call":
                        if ecx_global and re.fullmatch(r"0x[0-9a-f]+", ops):
                            seen[int(ops, 16)].add(ecx_global)
                        ecx_global = None
                    elif mn != "push" and ops.split(",")[0].strip() == "ecx":
                        ecx_global = None
            ctor_re = re.compile(r"__ctor(?:_\w+)?$")
            field_re = re.compile(r"(lea|mov) ecx, (?:dword ptr )?\[(\w+) \+ (0x[0-9a-f]+)\]$")
            # member fields: (class, offset, lea|mov) -> classes of the known
            # methods called on that field
            field_calls = []
            for f in self.sorted_funcs:
                name = known.get(f)
                cls = class_of(name) if name else None
                # register -> class of the object it points to: `this` arrives
                # in ecx; a constructor returns its object in eax
                regcls = {"ecx": cls} if cls else {}
                ecx_field = None
                for _a, _sz, mn, ops, _raw in self.function_body(f):
                    if mn == "ret":
                        break
                    if mn == "call":
                        target = int(ops, 16) if re.fullmatch(r"0x[0-9a-f]+", ops) else None
                        c = regcls.get("ecx")
                        if c and target is not None:
                            seen[target].add(c)
                        if ecx_field and target is not None:
                            field_calls.append((ecx_field, target))
                        ecx_field = None
                        for r in ("ecx", "eax", "edx"):
                            regcls.pop(r, None)
                        tn = known.get(target, "") if target is not None else ""
                        if ctor_re.search(tn):
                            tc = class_of(tn)
                            if tc:
                                regcls["eax"] = tc
                        continue
                    if mn == "push":
                        continue
                    dest = ops.split(",")[0].strip() if ops else ""
                    fm = field_re.fullmatch(f"{mn} {ops}")
                    if fm and fm.group(2) in regcls and fm.group(2) != "ecx":
                        ecx_field = (regcls[fm.group(2)], int(fm.group(3), 16), fm.group(1))
                        regcls.pop("ecx", None)
                        continue
                    if dest == "ecx":
                        ecx_field = None
                    if mn == "mov" and "," in ops:
                        src = ops.split(",", 1)[1].strip()
                        if src in regcls and dest in self.THIS_REGS + ("ecx", "eax"):
                            regcls[dest] = regcls[src]
                            continue
                    if dest in regcls and mn not in ("cmp", "test"):
                        regcls.pop(dest)
            field_type = {}
            by_field = collections.defaultdict(set)
            for key, target in field_calls:
                c = class_of(known[target]) if target in known else None
                if c:
                    by_field[key].add(c)
            for key, cs in by_field.items():
                chains = [chain(c) for c in cs]
                common = [c for c in chains[0] if all(c in ch for ch in chains[1:])]
                if common:
                    field_type[key] = common[0]
            for key, target in field_calls:
                if key in field_type:
                    seen[target].add(field_type[key])
            changed = 0
            for g, users in seen.items():
                if g not in self.funcs or g in self.user_names or g in self.lib_names:
                    continue
                if not self.reads_ecx_first(g):
                    continue
                cur = an.get(g, "")
                if cur and not cur.startswith("func_") and "__method_" not in cur:
                    continue
                chains = [chain(u) for u in users]
                common = [c for c in chains[0] if all(c in ch for ch in chains[1:])]
                if not common:
                    continue
                new_name = f"{ident(common[0])}__method_{g:08X}"
                if an.get(g) != new_name:
                    an[g] = new_name
                    changed += 1
            if not changed:
                break

    DTOR_TEST = re.compile(r"^byte ptr \[esp \+ (?:4|8|0xc|0x10)\], 1$")

    def find_destructors(self):
        """MSVC scalar deleting destructors: `call ~T; test [esp+n],1; je; call delete`."""
        callee_users = collections.defaultdict(set)
        found = []
        for vt, (cls, off, entries) in self.vtables.items():
            for slot, f in enumerate(entries[:2]):
                body = self.insns_after(f, 14)
                calls = []
                hit = False
                for a, (_sz, mn, ops, _raw) in body:
                    if mn == "call" and ops.startswith("0x"):
                        calls.append(int(ops, 16))
                    if mn == "test" and self.DTOR_TEST.match(ops):
                        found.append((f, cls, calls[0] if calls else None))
                        if calls:
                            callee_users[calls[0]].add(cls)
                        hit = True
                        break
                    if mn in ("ret", "jmp"):
                        break
                if hit or slot:
                    continue
                # slot 0 with the destructor body inlined: the `test [esp+n], 1`
                # that guards operator delete comes after the whole body, or
                # the flag is loaded into a register first; a slot-0 entry that
                # resets a vtable pointer is a destructor in any case (a
                # constructor is never virtual)
                vt_addrs = {hex(v) for v in self.vtables}
                this_regs = {"ecx"}
                for _a, _sz, mn, ops, _raw in self.function_body(f)[:400]:
                    if mn == "test" and self.DTOR_TEST.match(ops):
                        found.append((f, cls, None))
                        break
                    if mn == "mov" and ops.endswith(", ecx") and ops.split(",")[0] in self.THIS_REGS:
                        this_regs.add(ops.split(",")[0])
                    m = re.fullmatch(r"dword ptr \[(\w+)\], (0x[0-9a-f]+)", ops) if mn == "mov" else None
                    if m and m.group(1) in this_regs and m.group(2) in vt_addrs:
                        found.append((f, cls, None))
                        break
        an = self.auto_names
        for f, cls, callee in found:
            base = ident(cls)
            an.setdefault(f, f"{base}__scalar_deleting_dtor")
            if callee and len(callee_users[callee]) == 1:
                an.setdefault(callee, f"{base}__dtor")

    def assign_names(self):
        n = self.names
        n.update(self.auto_names)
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
        n.update(self.lib_names)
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
        # a name used for two addresses would give the listing duplicate labels
        seen = {}
        for a, name in sorted(n.items()):
            if name in seen:
                if a in self.user_names and seen[name] in self.user_names:
                    print(f"warning: config/symbols.txt names both {seen[name]:08X} and {a:08X} "
                          f"{name}; the second becomes {name}_{a:08X}", file=sys.stderr)
                n[a] = f"{name}_{a:08X}"
            else:
                seen[name] = a

    # -- output ----------------------------------------------------------
    def sym(self, v):
        if v is None or v < self.x.base:
            return None  # small constants are never symbolized
        return self.names.get(v)

    HEX = re.compile(r"0x[0-9a-f]+")

    def symbolize(self, op_str, mnemonic=None):
        def rep(m):
            v = int(m.group(), 16)
            s = self.sym(v)
            return s if s else m.group()
        if mnemonic in BITWISE_MNEMONICS:
            # the immediate of and/or/xor/test is a bit mask: keep it as a number
            head, sep, last = op_str.rpartition(", ")
            if sep and "[" not in last:
                return self.HEX.sub(rep, head) + sep + last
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
                text = f"{mn} {self.symbolize(ops, mn)}".rstrip()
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

    def code_end(self, a, limit):
        """End of the function at a: its last decoded instruction (jump
        tables in between included) plus the int3/nop padding after it.
        Data that follows a function up to the next one is not its code."""
        end = a
        i = bisect.bisect_left(self.sorted_insns, a)
        while i < len(self.sorted_insns) and self.sorted_insns[i] < limit:
            v = self.sorted_insns[i]
            end = max(end, v + self.insns[v][0])
            i += 1
        while end < limit and self.x.read(end, 1)[0] in (0xCC, 0x90):
            end += 1
        return end

    def write_tables(self, outdir):
        with open(os.path.join(outdir, "functions.csv"), "w") as f:
            f.write("address,section,size,name,xrefs\n")
            fl = sorted(self.funcs)
            for i, a in enumerate(fl):
                s = self.code_sec(a)
                end = fl[i + 1] if i + 1 < len(fl) and self.code_sec(fl[i + 1]) is s else s.vaddr + s.raw_size
                end = self.code_end(a, end)
                f.write(f"{a:08X},{s.name},{end - a},{self.names[a]},{len(self.xrefs.get(a, ()))}\n")
        with open(os.path.join(outdir, "vtables.csv"), "w") as f:
            f.write("address,class,offset,entries\n")
            for vt in sorted(self.vtables):
                cls, off, ent = self.vtables[vt]
                f.write(f"{vt:08X},{cls},{off},{len(ent)}\n")
        with open(os.path.join(outdir, "symbols.txt"), "w") as f:
            for a in sorted(self.names):
                f.write(f"{a:08X} {self.names[a]}\n")
        with open(os.path.join(outdir, "classes.txt"), "w") as f:
            for cls in sorted(self.hierarchy):
                bases = self.hierarchy[cls]
                f.write(cls + (" : " + ", ".join(bases) if bases else "") + "\n")
        with open(os.path.join(outdir, "class_sizes.csv"), "w") as f:
            f.write("class,size,ctor\n")
            for ctor, label, size in sorted(self.profiled_ctors, key=lambda t: t[1]):
                f.write(f"{label},{size:#x},{self.names.get(ctor, hex(ctor))}\n")
        with open(os.path.join(outdir, "lua_bindings.csv"), "w") as f:
            f.write("table,library,function,address,symbol,kind\n")
            for tbl in sorted(self.lua_libs):
                lib, entries = self.lua_libs[tbl]
                for nm, fa in entries:
                    f.write(f"{tbl:08X},{lib},{nm},{fa:08X},{self.names[fa]},function\n")
            for tbl in sorted(self.lua_classes):
                cls, methods = self.lua_classes[tbl]
                for nm, fa in methods:
                    f.write(f"{tbl:08X},{cls},{nm},{fa:08X},{self.names[fa]},method\n")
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
    ap.add_argument("--lib-symbols", default=os.path.join(os.path.dirname(__file__), "..", "build", "xdk_symbols.txt"),
                    help="generated XDK library names (tools/xdksig.py)")
    ap.add_argument("--sections", help="comma separated list of sections to write")
    a = ap.parse_args()
    x = xbelib.parse(a.xbe)
    d = Disassembler(x, a.symbols, a.lib_symbols)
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
