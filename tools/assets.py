#!/usr/bin/env python3
"""Convert extracted game assets into standard formats.

Run on files extracted from your own copy of the game (`make extract`);
nothing here contains game data, and the output stays on your machine.

    python3 tools/assets.py textures extracted/ out/textures [--png]

textures   every .bog (BOG 1.01) becomes a .dds; with --png also a .png
           (needs Pillow).  A .bog is a 40-byte header followed by a
           complete DDS file; all textures in this game are DXT1 or DXT5,
           which the Xbox stores unswizzled, so the DDS is usable as is.

models     every .pingu (PINGU 1.03) and .rom (ROM 1.32) becomes an .obj +
           .mtl.  Textures are referenced as <name>.png, so run
           `textures --png` into the same output folder first.  Skinned
           .rom models (characters, animals) are exported in their rest pose;
           bone indices/weights are not written (OBJ has no skinning).

See docs/FORMATS.md for both formats.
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


PINGU_MAGIC = b"PINGU 1.03"
TEX_ENTRY = 0x8C      # 128-byte name + 3 u32
MESH_HDR = 0x2C
VERTEX = 84           # pos f32[3], normal f32[3], uv f32[2], 44 bytes unused


def parse_pingu(data):
    """Return {'radius', 'bbox', 'textures': [names], 'meshes': [...]}.

    Each mesh: {'texture': index, 'strips': [lengths], 'verts': [(pos, nrm, uv)]}.
    Raises ValueError if the file does not parse exactly to its end."""
    if not data.startswith(PINGU_MAGIC):
        raise ValueError("not a PINGU 1.03 file")
    u = lambda o: struct.unpack_from("<I", data, o)[0]
    radius = struct.unpack_from("<f", data, 0x18)[0]
    bbox = (struct.unpack_from("<3f", data, 0x1C), struct.unpack_from("<3f", data, 0x28))
    if len(data) < 0x34:
        raise ValueError("truncated")
    ntex, nmesh = u(0x0C), u(0x14)
    textures = []
    for t in range(ntex):
        e = 0x34 + TEX_ENTRY * t
        textures.append(data[e:e + 128].split(b"\0")[0].decode("latin-1"))
    o = 0x34 + TEX_ENTRY * ntex
    meshes = []
    for _ in range(nmesh):
        hdr = struct.unpack_from("<11I", data, o)
        nstrips, nverts = hdr[5], hdr[6]
        tex = hdr[1] if hdr[1] < ntex else 0          # moderate confidence
        o += MESH_HDR
        strips = list(struct.unpack_from(f"<{nstrips}I", data, o))
        o += 4 * nstrips
        verts = []
        for _v in range(nverts):
            p = struct.unpack_from("<3f", data, o)
            n = struct.unpack_from("<3f", data, o + 12)
            t = struct.unpack_from("<2f", data, o + 24)
            verts.append((p, n, t))
            o += VERTEX
        meshes.append({"texture": tex, "strips": strips, "verts": verts})
    if o != len(data):
        raise ValueError(f"parse ended at {o:#x}, file is {len(data):#x}")
    return {"radius": radius, "bbox": bbox, "textures": textures, "meshes": meshes}


ROM_MAGIC = b"ROM 1.32"
ROM_VERTEX = 112      # pos f32[3], normal f32[3], tangent f32[3], uv f32[2], ...,
                      # +64 bone index u32[4] (-1 = none), +80 weight f32[4]


def parse_rom(data):
    """Same result shape as parse_pingu; strips are (length, start) pairs and
    each mesh also gets 'bones': [(index[4], weight[4])] per vertex."""
    if not data.startswith(ROM_MAGIC):
        raise ValueError("not a ROM 1.32 file")
    u = lambda o: struct.unpack_from("<I", data, o)[0]
    ntex, nmesh = u(0x0C), u(0x20)
    bbox = (struct.unpack_from("<3f", data, 0x30), struct.unpack_from("<3f", data, 0x3C))
    textures = [data[0x48 + 128 * t:0x48 + 128 * t + 128].split(b"\0")[0].decode("latin-1")
                for t in range(ntex)]
    o = 0x48 + 140 * ntex                 # names, then 12 bytes per texture
    meshes = []
    for _ in range(nmesh):
        nstrips, nverts = u(o + 0x1C), u(o + 0x20)
        o += 0x28
        strips = [struct.unpack_from("<2I", data, o + 8 * i) for i in range(nstrips)]
        o += 8 * nstrips
        verts, bones = [], []
        for _v in range(nverts):
            p = struct.unpack_from("<3f", data, o)
            n = struct.unpack_from("<3f", data, o + 12)
            t = struct.unpack_from("<2f", data, o + 36)
            verts.append((p, n, t))
            bones.append((struct.unpack_from("<4i", data, o + 64), struct.unpack_from("<4f", data, o + 80)))
            o += ROM_VERTEX
        done = 0
        while done < nstrips:              # bone batches: palette[18], used, strips, verts
            pi = u(o + 76)
            if pi == 0 or pi > nstrips - done:
                raise ValueError("bad bone batch")
            o += 84
            done += pi
        o += 4 * nstrips                   # strip index list
        meshes.append({"texture": 0, "strips": strips, "verts": verts, "bones": bones})
    if o != len(data):
        raise ValueError(f"parse ended at {o:#x}, file is {len(data):#x}")
    return {"radius": None, "bbox": bbox, "textures": textures, "meshes": meshes}


def strip_triangles(start, length):
    """Triangle-strip indices -> triangles, alternating winding, no degenerates."""
    tris = []
    for i in range(2, length):
        a, b, c = start + i - 2, start + i - 1, start + i
        if i % 2:
            a, b = b, a
        if a != b and b != c and a != c:
            tris.append((a, b, c))
    return tris


def write_obj(model, obj_path, name):
    mtl_name = os.path.basename(obj_path)[:-4] + ".mtl"
    with open(obj_path[:-4] + ".mtl", "w") as m:
        for t in model["textures"]:
            m.write(f"newmtl {t}\nKd 1 1 1\nmap_Kd {t}.png\n\n")
    with open(obj_path, "w") as f:
        f.write(f"# {name}: converted from PINGU 1.03 by tools/assets.py\nmtllib {mtl_name}\n")
        base = 1
        tri_count = 0
        for mi, mesh in enumerate(model["meshes"]):
            f.write(f"o mesh{mi}\n")
            for p, n, t in mesh["verts"]:
                f.write("v %.6f %.6f %.6f\n" % p)
            for p, n, t in mesh["verts"]:
                f.write("vn %.6f %.6f %.6f\n" % n)
            for p, n, t in mesh["verts"]:
                f.write("vt %.6f %.6f\n" % (t[0], 1.0 - t[1]))
            if model["textures"]:
                f.write(f"usemtl {model['textures'][mesh['texture']]}\n")
            start = 0
            for strip in mesh["strips"]:
                if isinstance(strip, tuple):       # .rom: (length, start)
                    length, s0 = strip
                else:                              # .pingu: consecutive strips
                    length, s0 = strip, start
                    start += length
                for a, b, c in strip_triangles(s0, length):
                    ia, ib, ic = a + base, b + base, c + base
                    f.write(f"f {ia}/{ia}/{ia} {ib}/{ib}/{ib} {ic}/{ic}/{ic}\n")
                    tri_count += 1
            base += len(mesh["verts"])
    return tri_count


def models(src, dst):
    n = bad = 0
    for d, _, files in os.walk(src):
        for fn in files:
            low = fn.lower()
            if not (low.endswith(".pingu") or low.endswith(".rom")):
                continue
            path = os.path.join(d, fn)
            rel = os.path.relpath(path, src)
            parser = parse_pingu if low.endswith(".pingu") else parse_rom
            try:
                model = parser(open(path, "rb").read())
            except (ValueError, struct.error) as e:
                print(f"skip {rel}: {e}", file=sys.stderr)
                bad += 1
                continue
            if not model["meshes"]:
                continue
            ext = "" if low.endswith(".pingu") else "_rom"   # Foo.pingu and Foo.rom often coexist
            out = os.path.join(dst, os.path.splitext(rel)[0] + ext + ".obj")
            os.makedirs(os.path.dirname(out), exist_ok=True)
            write_obj(model, out, fn)
            n += 1
    print(f"{n} models written to {dst}" + (f", {bad} skipped" if bad else ""))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("textures")
    t.add_argument("src")
    t.add_argument("dst")
    t.add_argument("--png", action="store_true")
    m = sub.add_parser("models")
    m.add_argument("src")
    m.add_argument("dst")
    a = ap.parse_args()
    if a.cmd == "textures":
        return textures(a.src, a.dst, a.png)
    if a.cmd == "models":
        return models(a.src, a.dst)
    return 1


if __name__ == "__main__":
    sys.exit(main())
