#!/usr/bin/env python3
"""Minimal XBE (Xbox executable) parser.

Usage:
    python3 tools/xbe.py baserom/default.xbe            # print header info
    python3 tools/xbe.py baserom/default.xbe --json     # machine readable
"""
import json
import struct
import sys
from dataclasses import dataclass, field, asdict

ENTRY_KEY_RETAIL = 0xA8FC57AB
ENTRY_KEY_DEBUG = 0x94859D4B
THUNK_KEY_RETAIL = 0x5B6D40B6
THUNK_KEY_DEBUG = 0xEFB1F152

SECTION_FLAGS = {
    0x01: "WRITABLE",
    0x02: "PRELOAD",
    0x04: "EXECUTABLE",
    0x08: "INSERTED_FILE",
    0x10: "HEAD_PAGE_RO",
    0x20: "TAIL_PAGE_RO",
}


@dataclass
class Section:
    name: str
    flags: int
    vaddr: int
    vsize: int
    raw_addr: int
    raw_size: int
    digest: str

    @property
    def executable(self):
        return bool(self.flags & 0x04)

    @property
    def writable(self):
        return bool(self.flags & 0x01)

    def flag_names(self):
        return [n for b, n in SECTION_FLAGS.items() if self.flags & b]


@dataclass
class Library:
    name: str
    major: int
    minor: int
    build: int
    flags: int

    def __str__(self):
        qfe = self.flags & 0x1FFF
        approved = (self.flags >> 13) & 3
        dbg = (self.flags >> 15) & 1
        return (f"{self.name:<8} {self.major}.{self.minor}.{self.build}"
                f" qfe={qfe} approved={approved} debug={dbg}")


@dataclass
class Xbe:
    data: bytes = field(repr=False)
    base: int = 0
    size_of_headers: int = 0
    size_of_image: int = 0
    timedate: int = 0
    cert_addr: int = 0
    entry: int = 0
    entry_kind: str = ""
    thunk_addr: int = 0
    tls_addr: int = 0
    title_id: int = 0
    title_name: str = ""
    cert_version: int = 0
    region: int = 0
    media: int = 0
    debug_path: str = ""
    debug_file: str = ""
    sections: list = field(default_factory=list)
    libraries: list = field(default_factory=list)
    kernel_imports: list = field(default_factory=list)  # (thunk_va, ordinal)

    # -- address helpers -------------------------------------------------
    def u32(self, off):
        return struct.unpack_from("<I", self.data, off)[0]

    def hdr_off(self, va):
        """Offset of a VA that lives in the (identity mapped) header."""
        return va - self.base

    def va_to_off(self, va):
        if self.base <= va < self.base + self.size_of_headers:
            return va - self.base
        for s in self.sections:
            if s.vaddr <= va < s.vaddr + s.raw_size:
                return s.raw_addr + (va - s.vaddr)
        return None

    def section_for(self, va):
        for s in self.sections:
            if s.vaddr <= va < s.vaddr + max(s.vsize, s.raw_size):
                return s
        return None

    def cstr(self, va):
        off = self.va_to_off(va)
        if off is None:
            return ""
        end = self.data.index(b"\0", off)
        return self.data[off:end].decode("latin-1")

    def read(self, va, n):
        off = self.va_to_off(va)
        return self.data[off:off + n]


def parse(path_or_bytes):
    data = path_or_bytes if isinstance(path_or_bytes, (bytes, bytearray)) \
        else open(path_or_bytes, "rb").read()
    if data[:4] != b"XBEH":
        raise ValueError("not an XBE file")
    x = Xbe(data=bytes(data))
    u = x.u32
    x.base = u(0x104)
    x.size_of_headers = u(0x108)
    x.size_of_image = u(0x10C)
    x.timedate = u(0x114)
    x.cert_addr = u(0x118)
    nsect = u(0x11C)
    sect_hdr = u(0x120)
    x.tls_addr = u(0x12C)

    # entry point / kernel thunk are XOR-obfuscated with retail or debug key
    enc_entry = u(0x128)
    enc_thunk = u(0x158)
    for kind, ek, tk in (("retail", ENTRY_KEY_RETAIL, THUNK_KEY_RETAIL),
                         ("debug", ENTRY_KEY_DEBUG, THUNK_KEY_DEBUG)):
        e = enc_entry ^ ek
        if x.base <= e < x.base + x.size_of_image:
            x.entry, x.entry_kind = e, kind
            x.thunk_addr = enc_thunk ^ tk
            break

    for i in range(nsect):
        o = x.hdr_off(sect_hdr) + i * 56
        flags, vaddr, vsize, raw, rsize, name_va = struct.unpack_from("<6I", data, o)
        digest = data[o + 36:o + 56].hex()
        no = x.hdr_off(name_va)
        name = data[no:data.index(b"\0", no)].decode("latin-1")
        x.sections.append(Section(name, flags, vaddr, vsize, raw, rsize, digest))

    nlib = u(0x160)
    lib_va = u(0x164)
    for i in range(nlib):
        o = x.hdr_off(lib_va) + i * 16
        name = data[o:o + 8].rstrip(b"\0").decode("latin-1")
        major, minor, build, flags = struct.unpack_from("<4H", data, o + 8)
        x.libraries.append(Library(name, major, minor, build, flags))

    co = x.hdr_off(x.cert_addr)
    x.title_id = u(co + 0x08)
    x.title_name = data[co + 0x0C:co + 0x0C + 0x50].decode("utf-16-le").split("\0")[0]
    x.media = u(co + 0x9C)
    x.region = u(co + 0xA0)
    x.cert_version = u(co + 0xAC)

    if u(0x14C):
        x.debug_path = x.cstr(u(0x14C))
    if u(0x150):
        x.debug_file = x.cstr(u(0x150))

    if x.thunk_addr:
        va = x.thunk_addr
        while True:
            v = struct.unpack("<I", x.read(va, 4))[0]
            if v == 0:
                break
            x.kernel_imports.append((va, v & 0x7FFFFFFF))
            va += 4
    return x


def main():
    from xboxkrnl import EXPORTS
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    x = parse(sys.argv[1])
    if "--json" in sys.argv:
        d = {
            "base": x.base, "entry": x.entry, "entry_kind": x.entry_kind,
            "thunk": x.thunk_addr, "title_id": x.title_id, "title": x.title_name,
            "sections": [dict(asdict(s), flags_str=s.flag_names()) for s in x.sections],
            "libraries": [asdict(l) for l in x.libraries],
            "kernel_imports": [{"thunk": t, "ordinal": o, "name": EXPORTS.get(o, f"ord_{o}")}
                               for t, o in x.kernel_imports],
        }
        json.dump(d, sys.stdout, indent=2)
        print()
        return 0
    import datetime
    ts = datetime.datetime.fromtimestamp(x.timedate, datetime.timezone.utc)
    print(f"Title:        {x.title_name!r} (id {x.title_id:08X}, cert version {x.cert_version})")
    print(f"Built:        {ts:%Y-%m-%d %H:%M:%S} UTC")
    print(f"Debug path:   {x.debug_path}")
    print(f"Base:         {x.base:08X}  image size {x.size_of_image:#x}")
    print(f"Entry:        {x.entry:08X}  ({x.entry_kind} key)")
    print(f"Kernel thunk: {x.thunk_addr:08X}  ({len(x.kernel_imports)} imports)")
    print(f"Region:       {x.region:#x}  media {x.media:#x}")
    print()
    print(f"{'Section':<10} {'VAddr':>8} {'VSize':>8} {'RawOff':>8} {'RawSize':>8}  Flags")
    for s in x.sections:
        print(f"{s.name:<10} {s.vaddr:08X} {s.vsize:08X} {s.raw_addr:08X} {s.raw_size:08X}  "
              + "|".join(s.flag_names()))
    print()
    print("Linked XDK libraries:")
    for l in x.libraries:
        print("  " + str(l))
    return 0


if __name__ == "__main__":
    sys.exit(main())
