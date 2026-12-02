#!/usr/bin/env python3
"""Make a copy of default.xbe that honours the game's developer switches.

On a normal disc boot the game never reads Debug.xml (LoadDebugXml returns
early when IsCDHost() is true) and uses built-in defaults instead.  This
tool writes a patched copy (your baserom is never modified) and updates the
section digests.  See docs/DEBUG.md for what each switch does.

Usage:
    python3 tools/patch_debug.py baserom/default.xbe -o build/default_debug.xbe
    python3 tools/patch_debug.py baserom/default.xbe --devkit -o ...   # experimental

Patches
  read-debug-xml  (always)  LoadDebugXml: drop the "skip on disc boots" jump,
                            so Debug.xml next to the XBE is read.
  devkit          (--devkit) ParseHostCommandLine: default host type devkit
                            instead of cd.  Also enables debug panels and the
                            "Nipple" network debug server, which may expect a
                            PC tool to connect.  Untested; use only if the
                            first patch is not enough.

Note: the RSA header signature is not (and cannot be) updated.  The original
is already signed with development keys, so it only runs on setups that
skip that check anyway (emulators, modified consoles).
"""
import argparse
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import xbe as xbelib  # noqa: E402

EXPECTED_SHA1 = "c361f295cfaf924a733a1fa09dbd9deaab8040d3"

# (name, virtual address, original bytes, patched bytes, description)
PATCHES = {
    "read-debug-xml": (0x0004DA87, bytes.fromhex("756d"), bytes.fromhex("9090"),
                       "LoadDebugXml: always read Debug.xml (jne -> nop nop)"),
    "devkit": (0x00125B0C, bytes.fromhex("00000000"), bytes.fromhex("ffffffff"),
               "ParseHostCommandLine: default g_HostType = -1 (devkit) instead of 0 (cd)"),
}


def section_digest(size, data):
    # verified against all 12 sections of the original: SHA1(le32 size || data)
    return hashlib.sha1(struct.pack("<I", size) + data).digest()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("xbe")
    ap.add_argument("-o", "--out", default="build/default_debug.xbe")
    ap.add_argument("--devkit", action="store_true", help="also apply the experimental devkit patch")
    a = ap.parse_args()

    data = bytearray(open(a.xbe, "rb").read())
    if hashlib.sha1(data).hexdigest() != EXPECTED_SHA1:
        print("error: this is not the expected default.xbe (SHA-1 mismatch)", file=sys.stderr)
        return 1
    x = xbelib.parse(bytes(data))

    chosen = ["read-debug-xml"] + (["devkit"] if a.devkit else [])
    touched = set()
    for name in chosen:
        va, old, new, desc = PATCHES[name]
        off = x.va_to_off(va)
        if bytes(data[off:off + len(old)]) != old:
            print(f"error: unexpected bytes at {va:08X} for {name}", file=sys.stderr)
            return 1
        data[off:off + len(new)] = new
        touched.add(x.section_for(va).name)
        print(f"patched {name:<15} {va:08X}  {desc}")

    # refresh the SHA-1 digest of every touched section header
    sect_hdr = x.u32(0x120) - x.base
    for i, s in enumerate(x.sections):
        if s.name not in touched:
            continue
        dig = section_digest(s.raw_size, bytes(data[s.raw_addr:s.raw_addr + s.raw_size]))
        data[sect_hdr + i * 56 + 36:sect_hdr + i * 56 + 56] = dig
        print(f"updated digest  {s.name}")

    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    open(a.out, "wb").write(data)
    print(f"wrote {a.out}  (sha1 {hashlib.sha1(data).hexdigest()})")
    print("Put it next to your Debug.xml in the game folder; see docs/DEBUG.md.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
