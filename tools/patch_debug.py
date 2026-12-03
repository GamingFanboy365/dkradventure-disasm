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
  level-select    (--level-select) cStateMainMenu::HandleMessage: Single
                            Player pushes the front end's unused level-select
                            state (cStateSinglePlayerMain, through the same
                            state-machine request the Multiplayer button
                            uses) instead of starting NRhino.  Only NRhino
                            and SRhino exist on the disc; the other levels
                            hang on "Loading" (see docs/UNUSED.md).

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
    # mov ecx,[g_pPlayerProfile]; push 10; call SetEnvironment; mov ecx,esi; call StartGame
    # -> nop nop; mov eax,[g_pFrontEndResources]; push [eax+0Ch] (single-player state);
    #    mov ecx,[esi+4] (cGameSM); push 3 (push state); call cGameSM__QueueRequest
    "level-select": (0x00073FD6, bytes.fromhex("8b0d08d232006a0ae82d97ffff8bcee846e6ffff"),
                     bytes.fromhex("9090a150e33200ff700c8b4e046a03e8b60a0200"),
                     "cStateMainMenu: Single Player opens the hidden level select"),
}


def section_digest(size, data):
    # verified against all 12 sections of the original: SHA1(le32 size || data)
    return hashlib.sha1(struct.pack("<I", size) + data).digest()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("xbe")
    ap.add_argument("-o", "--out", default="build/default_debug.xbe")
    ap.add_argument("--devkit", action="store_true", help="also apply the devkit-host patch")
    ap.add_argument("--level-select", action="store_true",
                    help="also make Single Player open the hidden level select")
    ap.add_argument("--debug-xml", metavar="IN",
                    help="also write a usable copy of the disc's Debug.xml next to the output: "
                         "trailing sector junk removed, TryArchiveFirst=Yes")
    ap.add_argument("--set", action="append", default=[], metavar="KEY=VALUE",
                    help="override a Debug.xml attribute, e.g. --set SkipFrontend=Yes --set Environment=SRhino")
    a = ap.parse_args()

    data = bytearray(open(a.xbe, "rb").read())
    if hashlib.sha1(data).hexdigest() != EXPECTED_SHA1:
        print("error: this is not the expected default.xbe (SHA-1 mismatch)", file=sys.stderr)
        return 1
    x = xbelib.parse(bytes(data))

    chosen = ["read-debug-xml"] + (["devkit"] if a.devkit else []) + \
        (["level-select"] if a.level_select else [])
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
    if a.debug_xml:
        import re
        raw = open(a.debug_xml, "rb").read()
        end = raw.find(b"</Root>")
        if end < 0:
            print("error: no </Root> in Debug.xml", file=sys.stderr)
            return 1
        # the disc copy is padded to 2048 bytes with leftover junk after
        # </Root>, which makes the game's XML parser reject the whole file
        text = raw[:end + 7].decode("latin-1") + "\r\n"
        settings = {"TryArchiveFirst": "Yes"}
        for kv in a.set:
            k, v = kv.split("=", 1)
            settings[k] = v
        for k, v in settings.items():
            text, n = re.subn(rf'\b{k}="[^"]*"', f'{k}="{v}"', text)
            if not n:
                print(f"warning: {k} not found in Debug.xml", file=sys.stderr)
        out_xml = os.path.join(os.path.dirname(os.path.abspath(a.out)), "Debug.xml")
        open(out_xml, "wb").write(text.encode("latin-1"))
        print(f"wrote {out_xml} ({len(raw) - end - 7} junk bytes removed; "
              + ", ".join(f"{k}={v}" for k, v in settings.items()) + ")")
    print("Put both in the game folder (default.xbe + Debug.xml); see docs/DEBUG.md.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
