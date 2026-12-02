#!/usr/bin/env python3
"""Convert extracted game assets into standard formats.

Run on files extracted from your own copy of the game (`make extract`);
nothing here contains game data, and the output stays on your machine.

    python3 tools/assets.py textures extracted/ out/textures [--png]

textures   every .bog (BOG 1.01) becomes a .dds; with --png also a .png
           (needs Pillow).  A .bog is a 40-byte header followed by a
           complete DDS file; all textures in this game are DXT1 or DXT5,
           which the Xbox stores unswizzled, so the DDS is usable as is.

Models (.pingu / .rom) are not converted yet; see docs/FORMATS.md for what is
known about them so far.
"""
import argparse
import os
import struct
import sys

BOG_MAGIC = b"BOG 1.01"


def bog_info(data):
    """Return (width, height, dds_bytes) for a .bog file."""
    if not data.startswith(BOG_MAGIC):
        raise ValueError("not a BOG 1.01 file")
    width, height = struct.unpack_from("<II", data, 0x10)
    i = data.find(b"DDS ")
    if i < 0:
        raise ValueError("no embedded DDS")
    return width, height, data[i:]


def textures(src, dst, png):
    if png:
        try:
            from PIL import Image
        except ImportError:
            print("--png needs Pillow (pip install pillow)", file=sys.stderr)
            return 1
    n = bad = 0
    for d, _, files in os.walk(src):
        for f in files:
            if not f.lower().endswith(".bog"):
                continue
            path = os.path.join(d, f)
            rel = os.path.relpath(path, src)
            try:
                w, h, dds = bog_info(open(path, "rb").read())
            except ValueError as e:
                print(f"skip {rel}: {e}", file=sys.stderr)
                bad += 1
                continue
            out = os.path.join(dst, os.path.splitext(rel)[0] + ".dds")
            os.makedirs(os.path.dirname(out), exist_ok=True)
            open(out, "wb").write(dds)
            if png:
                try:
                    Image.open(out).save(out[:-4] + ".png")
                except Exception as e:  # noqa: BLE001
                    print(f"png failed for {rel}: {e}", file=sys.stderr)
                    bad += 1
            n += 1
    print(f"{n} textures written to {dst}" + (f", {bad} problems" if bad else ""))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("textures")
    t.add_argument("src")
    t.add_argument("dst")
    t.add_argument("--png", action="store_true")
    a = ap.parse_args()
    if a.cmd == "textures":
        return textures(a.src, a.dst, a.png)
    return 1


if __name__ == "__main__":
    sys.exit(main())
