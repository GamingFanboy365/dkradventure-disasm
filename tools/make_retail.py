#!/usr/bin/env python3
"""Convert default.xbe so a retail kernel can start it, and write a .bps patch.

The prototype is built and signed for development kits.  A retail kernel
decodes the XBE entry point and kernel-thunk address with the *retail* XOR
keys, so with the debug-encoded values it jumps to garbage.  This tool
re-encodes both with the retail keys.  The game imports no debug-only kernel
functions (DbgPrint and HalInitiateShutdown exist in retail kernels too).

It cannot re-sign the executable (nobody outside Microsoft has the retail
key), so the result still needs a console or BIOS that skips the signature
check: a modded console, or an emulator.

Usage:
    python3 tools/make_retail.py baserom/default.xbe \\
        -o build/default_retail.xbe --bps build/dkra_retail.bps [--debug-xml]

--debug-xml also applies the read-Debug.xml patch from tools/patch_debug.py.

The .bps contains only the changed bytes and CRC32s of source and target, so
it can be shared without distributing any game data.
"""
import argparse
import hashlib
import os
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import xbe as xbelib  # noqa: E402
import patch_debug  # noqa: E402

ENTRY_DEBUG, ENTRY_RETAIL = xbelib.ENTRY_KEY_DEBUG, xbelib.ENTRY_KEY_RETAIL
THUNK_DEBUG, THUNK_RETAIL = xbelib.THUNK_KEY_DEBUG, xbelib.THUNK_KEY_RETAIL


# --- BPS (beat) patch format ---------------------------------------------------
def _varint(n):
    out = bytearray()
    while True:
        x = n & 0x7F
        n >>= 7
        if n == 0:
            out.append(0x80 | x)
            return bytes(out)
        out.append(x)
        n -= 1


def make_bps(src, dst, meta=b""):
    out = bytearray(b"BPS1")
    out += _varint(len(src)) + _varint(len(dst)) + _varint(len(meta)) + meta
    i = 0
    n = len(dst)
    while i < n:
        if i < len(src) and src[i] == dst[i]:          # SourceRead run
            j = i
            while j < n and j < len(src) and src[j] == dst[j]:
                j += 1
            out += _varint(((j - i) - 1) << 2 | 0)
        else:                                          # TargetRead run
            j = i
            while j < n and not (j < len(src) and src[j] == dst[j]):
                j += 1
            out += _varint(((j - i) - 1) << 2 | 1) + dst[i:j]
        i = j
    out += struct.pack("<II", zlib.crc32(src), zlib.crc32(dst))
    out += struct.pack("<I", zlib.crc32(bytes(out)))
    return bytes(out)


def apply_bps(src, patch):
    """Minimal applier, used to self-check the patch we just wrote."""
    assert patch[:4] == b"BPS1"
    pos = 4

    def rd():
        nonlocal pos
        data, shift = 0, 1
        while True:
            x = patch[pos]
            pos += 1
            data += (x & 0x7F) * shift
            if x & 0x80:
                return data
            shift <<= 7
            data += shift
    ssize, tsize, msize = rd(), rd(), rd()
    pos += msize
    out = bytearray()
    end = len(patch) - 12
    src_rel = tgt_rel = 0
    while pos < end:
        d = rd()
        cmd, length = d & 3, (d >> 2) + 1
        if cmd == 0:
            out += src[len(out):len(out) + length]
        elif cmd == 1:
            out += patch[pos:pos + length]
            pos += length
        elif cmd == 2:
            o = rd()
            src_rel += (-1 if o & 1 else 1) * (o >> 1)
            out += src[src_rel:src_rel + length]
            src_rel += length
        else:
            o = rd()
            tgt_rel += (-1 if o & 1 else 1) * (o >> 1)
            for _ in range(length):
                out.append(out[tgt_rel])
                tgt_rel += 1
    scrc, tcrc, pcrc = struct.unpack("<III", patch[-12:])
    assert len(out) == tsize and zlib.crc32(src) == scrc and zlib.crc32(out) == tcrc
    assert zlib.crc32(patch[:-4]) == pcrc
    return bytes(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("xbe")
    ap.add_argument("-o", "--out", default="build/default_retail.xbe")
    ap.add_argument("--bps", default="build/dkra_retail.bps")
    ap.add_argument("--debug-xml", action="store_true", help="also read Debug.xml on disc boots")
    a = ap.parse_args()

    src = open(a.xbe, "rb").read()
    if hashlib.sha1(src).hexdigest() != patch_debug.EXPECTED_SHA1:
        print("error: this is not the expected default.xbe (SHA-1 mismatch)", file=sys.stderr)
        return 1
    data = bytearray(src)
    x = xbelib.parse(src)
    if x.entry_kind != "debug":
        print("error: entry point is not debug-encoded", file=sys.stderr)
        return 1

    struct.pack_into("<I", data, 0x128, x.entry ^ ENTRY_RETAIL)
    struct.pack_into("<I", data, 0x158, x.thunk_addr ^ THUNK_RETAIL)
    print(f"entry point  {x.entry:08X}: re-encoded with the retail key")
    print(f"kernel thunk {x.thunk_addr:08X}: re-encoded with the retail key")

    if a.debug_xml:
        va, old, new, desc = patch_debug.PATCHES["read-debug-xml"]
        off = x.va_to_off(va)
        assert bytes(data[off:off + len(old)]) == old
        data[off:off + len(new)] = new
        s = x.section_for(va)
        i = x.sections.index(s)
        hdr = x.u32(0x120) - x.base + i * 56 + 36
        data[hdr:hdr + 20] = patch_debug.section_digest(s.raw_size, bytes(data[s.raw_addr:s.raw_addr + s.raw_size]))
        print(f"applied read-debug-xml ({desc})")

    y = xbelib.parse(bytes(data))
    assert y.entry == x.entry and y.entry_kind == "retail" and y.thunk_addr == x.thunk_addr

    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    open(a.out, "wb").write(data)
    patch = make_bps(src, bytes(data), b"DKR Adventure prototype: retail-key entry/thunk")
    assert apply_bps(src, patch) == bytes(data)
    os.makedirs(os.path.dirname(os.path.abspath(a.bps)), exist_ok=True)
    open(a.bps, "wb").write(patch)
    print(f"wrote {a.out} (sha1 {hashlib.sha1(data).hexdigest()})")
    print(f"wrote {a.bps} ({len(patch)} bytes; self-test passed)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
