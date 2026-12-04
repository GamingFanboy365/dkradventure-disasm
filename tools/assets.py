#!/usr/bin/env python3
"""Convert extracted game assets into standard formats.

Run on files extracted from your own copy of the game (`make extract`);
nothing here contains game data, and the output stays on your machine.

    python3 tools/assets.py textures extracted/ out/textures [--png]

textures   every .bog (BOG 1.01) becomes a .dds; with --png also a .png
           (needs Pillow).  A .bog is a 40-byte header followed by a
           complete DDS file; all textures in this game are DXT1 or DXT5,
           which the Xbox stores unswizzled, so the DDS is usable as is.

models     every .pingu (PINGU 1.03), .rom (ROM 1.32) and .row (WAHOO 1.03,
           large landscape pieces) becomes an .obj + .mtl.  Textures are referenced as <name>.png, so run
           `textures --png` into the same output folder first.  Skinned
           .rom models (characters, animals) are exported in their rest pose;
           bone indices/weights are not written (OBJ has no skinning).

characters every character in Setup/Characters.xml becomes a skinned .glb
           (glTF 2.0: mesh, skeleton with rest pose, joint weights).  Pass
           --textures <dir> (output of `textures --png`) to embed textures and
           --anims to add the character's animation clips (.bac) as glTF
           animations (Animations/<Skeleton>Anims; Male also gets newAnims).

terrain    every world (a folder with a .heat file and Fields/) becomes one
           .obj per terrain field, placed in world coordinates and textured
           with the field's colour map (.png written next to it, needs
           Pillow), plus <World>_heightmap.png (16-bit, 2 units per pixel)
           and <World>_heightmap.txt with its scale.  --objects also writes
           <field>_objects.obj: the static and dynamic models placed on that
           field (Instances/<field>.bin + Instances/models.xml), with their
           textures, and <field>_veggies.obj: the vegetation sprites as
           crossed quads (the game draws them as camera-facing sprites).
           The complex objects are not included.

sprites    every sprite atlas (.bed) is cut into one .png per named sprite
           (fonts: one per character, glyph_<code>.png), taken from the
           atlas texture (.bog of the same name).  Needs Pillow.

collision  every collision mesh (.kdt) becomes an .obj.  The file stores
           each triangle as planes (face + 3 edges); the corners are
           rebuilt by intersecting them.  Every convex hull (.hsc) becomes
           <name>_hull.obj: the hull's faces (one object) and its sphere
           skin as low-poly spheres (one object each).

audio      every XACT wave bank (.xwb, "WBND" version 3) becomes one .wav per
           entry (Xbox ADPCM decoded to 16-bit PCM).  The banks carry no
           names; they are taken from Setup/Samplebanks.xml (the bank build
           list) when it is found under src.

See docs/FORMATS.md for the formats.
"""
import argparse
import os
import math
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

    Each mesh: {'texture': index or None, 'layers': [overlay texture indices],
    'flags': render flags, 'strips': [lengths], 'verts': [(pos, nrm, uv)]}.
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
        tex = struct.unpack_from("<3i", data, o + 4)   # base texture, overlay layers (-1 = none)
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
        meshes.append({"texture": tex[0] if tex[0] >= 0 else None, "layers": [t for t in tex[1:] if t >= 0],
                       "flags": hdr[0], "strips": strips, "verts": verts})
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
    # 140 bytes per texture: char[128] name + 00 00 01 01, u32, u32 -1
    textures = [data[0x48 + 140 * t:0x48 + 140 * t + 128].split(b"\0")[0].decode("latin-1")
                for t in range(ntex)]
    o = 0x48 + 140 * ntex
    meshes = []
    for _ in range(nmesh):
        flags = u(o)
        tex = struct.unpack_from("<3i", data, o + 8)   # base texture, overlay layers (-1 = none)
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
        meshes.append({"texture": tex[0] if tex[0] >= 0 else None, "layers": [t for t in tex[1:] if t >= 0],
                       "flags": flags, "strips": strips, "verts": verts, "bones": bones})
    if o != len(data):
        raise ValueError(f"parse ended at {o:#x}, file is {len(data):#x}")
    return {"radius": None, "bbox": bbox, "textures": textures, "meshes": meshes}


WAHOO_MAGIC = b"WAHOO 1.03"
WAHOO_NODE = 0x34     # u32 meshes, u32 0, f32 radius, f32[3] centre, f32[3] min, f32[3] max, u32 junk
WAHOO_VERTEX = 52     # pos f32[3], normal f32[3], uv f32[2], uv2 f32[2], u32[2] 0, ARGB colour


def parse_row(data):
    """Same result shape as parse_pingu.  A .row is a bounding-volume tree
    stored in pre-order: inner nodes have no meshes and two children, leaves
    have meshes.  The meshes of all leaves are returned in file order."""
    if not data.startswith(WAHOO_MAGIC):
        raise ValueError("not a WAHOO 1.03 file")
    _colour, ntex, ntex2, nextra, nnodes = struct.unpack_from("<5I", data, 0x0C)
    textures = [data[0x20 + TEX_ENTRY * t:0x20 + TEX_ENTRY * t + 128].split(b"\0")[0].decode("latin-1")
                for t in range(ntex)]
    o = 0x20 + TEX_ENTRY * (ntex + ntex2) + 0x24 * nextra
    meshes = []
    bbox = None
    for _ in range(nnodes):
        nmesh, nrec = struct.unpack_from("<2I", data, o)
        if bbox is None:
            bbox = (struct.unpack_from("<3f", data, o + 0x18), struct.unpack_from("<3f", data, o + 0x24))
        o += WAHOO_NODE
        for _m in range(nmesh):
            hdr = struct.unpack_from("<10i", data, o)
            nstrips, nverts = hdr[4], hdr[5]
            o += 0x28
            strips = list(struct.unpack_from(f"<{nstrips}I", data, o))
            o += 4 * nstrips
            verts = []
            for _v in range(nverts):
                verts.append((struct.unpack_from("<3f", data, o), struct.unpack_from("<3f", data, o + 12),
                              struct.unpack_from("<2f", data, o + 24)))
                o += WAHOO_VERTEX
            meshes.append({"texture": hdr[1] if hdr[1] >= 0 else None,
                           "layers": [t for t in hdr[2:4] if t >= 0],
                           "flags": hdr[0], "strips": strips, "verts": verts})
        o += 0x4C * nrec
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
        f.write(f"# {name}: converted by tools/assets.py\nmtllib {mtl_name}\n")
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
            if mesh["texture"] is not None:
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
            if not low.endswith((".pingu", ".rom", ".row")):
                continue
            path = os.path.join(d, fn)
            rel = os.path.relpath(path, src)
            parser = {".pingu": parse_pingu, ".rom": parse_rom, ".row": parse_row}[os.path.splitext(low)[1]]
            try:
                model = parser(open(path, "rb").read())
            except (ValueError, struct.error) as e:
                print(f"skip {rel}: {e}", file=sys.stderr)
                bad += 1
                continue
            if not model["meshes"]:
                continue
            ext = {".pingu": "", ".rom": "_rom", ".row": "_row"}[os.path.splitext(low)[1]]   # Foo.pingu and Foo.rom often coexist
            out = os.path.join(dst, os.path.splitext(rel)[0] + ext + ".obj")
            os.makedirs(os.path.dirname(out), exist_ok=True)
            write_obj(model, out, fn)
            n += 1
    print(f"{n} models written to {dst}" + (f", {bad} skipped" if bad else ""))
    return 0


# --- animations (.bac, "BAC 2.05") -------------------------------------------
def _bac_has_remap(data, nb, nscene):
    """True when a u16 per-bone table follows the header (strictly increasing
    indices into the exporter's scene, padded with 0xFFFF to 4 bytes)."""
    if 0x38 + 2 * nb > len(data):
        return False
    ids = struct.unpack_from(f"<{nb}H", data, 0x38)
    return all(a < b for a, b in zip(ids, ids[1:])) and ids[-1] < max(nscene, nb) \
        and (nb % 2 == 0 or struct.unpack_from("<H", data, 0x38 + 2 * nb)[0] == 0xFFFF)


def parse_bac(data):
    """Return {'bones', 'times', 'trans', 'rot', 'scale', 'remap'}; the
    tracks are [frame][bone] tuples (rotation quaternions are x, y, z, w).

    Layout:
      0x0C bones B, 0x10 bones in the exporter's scene, 0x14 frames F,
      0x18/0x1C/0x20 translation/rotation/scale index bits (8 or 16; scale 0
      = no scale track), 0x24/0x28/0x2C translation/rotation/scale key counts
      0x38 optional u16[B] bone -> scene index (0xFFFF-padded to 4 bytes)
           f32[F-1] frame intervals, u32 0
           translation keys f32[3], rotation keys f32[4], scale keys f32[3]
           per track: index[F*B] (frame-major), padded to 4 bytes before the next"""
    if not data.startswith(b"BAC 2.05"):
        raise ValueError("not a BAC 2.05 file")
    u = lambda o: struct.unpack_from("<I", data, o)[0]
    nb, nscene, nf, tbits, rbits, sbits, nt, nr, ns = [u(o) for o in range(0x0C, 0x30, 4)]
    if nf == 0 or nb == 0 or any(x not in (8, 16) for x in (tbits, rbits)) or sbits not in (0, 8, 16):
        raise ValueError("unsupported index width or empty clip")
    if not sbits:
        ns = 0
    n = nb * nf
    o = 0x38
    remap = list(range(nb))
    if nscene != nb or _bac_has_remap(data, nb, nscene):
        remap = list(struct.unpack_from(f"<{nb}H", data, o))
        o += (2 * nb + 3) // 4 * 4
    times, t = [0.0], 0.0
    for i in range(nf - 1):
        t += struct.unpack_from("<f", data, o + 4 * i)[0]
        times.append(t)
    o += 4 * (nf - 1) + 4
    keys = []
    for count, size in ((nt, 3), (nr, 4), (ns, 3)):
        keys.append([struct.unpack_from(f"<{size}f", data, o + 4 * size * i) for i in range(count)])
        o += 4 * size * count
    tracks = []
    for bits, k in zip((tbits, rbits, sbits), keys):
        if not bits:
            tracks.append(None)
            continue
        w = bits // 8
        idx = [int.from_bytes(data[o + i * w:o + (i + 1) * w], "little") for i in range(n)]
        o += n * w
        if o % 4 and o < len(data) - 3:
            o += 4 - o % 4          # padding between tables (none after the last)
        if any(x >= len(k) for x in idx):
            raise ValueError("key index out of range")
        tracks.append([[k[idx[f * nb + b]] for b in range(nb)] for f in range(nf)])
    if o != len(data):
        raise ValueError(f"layout not recognised ({len(data) - o:+d} bytes)")
    return {"bones": nb, "times": times, "trans": tracks[0], "rot": tracks[1],
            "scale": tracks[2], "remap": remap}


# --- skeletons and skinned glTF export --------------------------------------
def load_skeleton(skel_path, bas_path):
    """.skel (text: parent links) + .bas (BAS 1.03: 288-byte bone records,
    name at +0, parent-relative translation f32[3] at +256)."""
    parent = {}
    for line in open(skel_path, encoding="latin-1"):
        if line.startswith("parent"):
            c, p = line[6:].split(",")
            parent[int(c)] = int(p)
    data = open(bas_path, "rb").read()
    if not data.startswith(b"BAS 1.03"):
        raise ValueError("not a BAS 1.03 file")
    n = struct.unpack_from("<I", data, 0x0C)[0]
    bones = []
    for i in range(n):
        r = 0x10 + 288 * i
        name = data[r:r + 32].split(b"\0")[0].decode("latin-1") or f"bone{i}"
        bones.append({"name": name, "parent": parent.get(i, -1),
                      "offset": struct.unpack_from("<3f", data, r + 256)})
    for i, b in enumerate(bones):                    # world positions (rest pose)
        p, pos = b["parent"], list(b["offset"])
        while p >= 0:
            pos = [a + c for a, c in zip(pos, bones[p]["offset"])]
            p = bones[p]["parent"]
        b["world"] = tuple(pos)
    return bones


def _pad4(b, fill=b"\0"):
    return b + fill * ((4 - len(b) % 4) % 4)


def _alpha_mode(png):
    """glTF alphaMode for a texture: MASK for 1-bit alpha (DXT1), BLEND for
    graded alpha (DXT5), None when opaque or when Pillow is missing."""
    try:
        import io
        from PIL import Image
    except ImportError:
        return None
    im = Image.open(io.BytesIO(png))
    if "A" not in im.mode:
        return None
    hist = im.getchannel("A").histogram()
    if sum(hist[:255]) == 0:
        return None
    return "MASK" if sum(hist[1:255]) == 0 else "BLEND"


def write_skinned_glb(model, bones, out_path, name, texture_dir=None, clips=()):
    import json
    verts, joints, weights = [], [], []
    groups = {}                       # texture index -> triangle indices
    for mesh in model["meshes"]:
        base = len(verts)
        for (p, n, t), (idx, w) in zip(mesh["verts"], mesh["bones"]):
            verts.append((p, n, t))
            js = [i if 0 <= i < len(bones) else 0 for i in idx]
            ws = [x if (x == x and 0 <= i < len(bones)) else 0.0 for x, i in zip(w, idx)]
            tot = sum(ws) or 1.0
            ws = [x / tot for x in ws] if sum(ws) else [1.0, 0.0, 0.0, 0.0]
            joints.append(js)
            weights.append(ws)
        tri = groups.setdefault(mesh["texture"], [])
        for length, s0 in mesh["strips"]:
            for a, b, c in strip_triangles(s0, length):
                tri += [a + base, b + base, c + base]
    nv = len(verts)
    pos = b"".join(struct.pack("<3f", *v[0]) for v in verts)
    nrm = b"".join(struct.pack("<3f", *v[1]) for v in verts)
    uv = b"".join(struct.pack("<2f", *v[2]) for v in verts)
    jnt = b"".join(struct.pack("<4H", *j) for j in joints)
    wgt = b"".join(struct.pack("<4f", *w) for w in weights)
    ibm = b"".join(struct.pack("<16f", 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0,
                               -b["world"][0], -b["world"][1], -b["world"][2], 1) for b in bones)
    blobs = [pos, nrm, uv, jnt, wgt, ibm]
    tex_order = sorted(groups, key=lambda t: -1 if t is None else t)
    for t in tex_order:
        blobs.append(b"".join(struct.pack("<I", i) for i in groups[t]))
    images = {}                       # texture index -> bufferView of its PNG
    if texture_dir:
        pngs = {}
        for d, _, fs in os.walk(texture_dir):
            for f in fs:
                if f.lower().endswith(".png"):
                    pngs.setdefault(f.lower(), os.path.join(d, f))
        for t in tex_order:
            if t is not None:
                hit = pngs.get(model["textures"][t].lower() + ".png")
                if hit:
                    blobs.append(open(hit, "rb").read())
                    images[t] = len(blobs) - 1
    anim_acc = []          # accessors for animation data, appended after the base ones
    animations = []
    for clip_name, clip in clips:
        if clip["bones"] != len(bones):
            continue
        nf = len(clip["times"])
        tblob = struct.pack(f"<{nf}f", *clip["times"])
        blobs.append(tblob)
        t_acc = {"blob": len(blobs) - 1, "componentType": 5126, "count": nf, "type": "SCALAR",
                 "min": [min(clip["times"])], "max": [max(clip["times"])]}
        anim_acc.append(t_acc)
        samplers, channels = [], []
        for bi in range(len(bones)):
            tr = b"".join(struct.pack("<3f", *clip["trans"][f][bi]) for f in range(nf))
            rq = []
            for f in range(nf):
                q = clip["rot"][f][bi]
                ln = sum(x * x for x in q) ** 0.5 or 1.0
                rq.append(struct.pack("<4f", *(x / ln for x in q)))
            blobs.append(tr)
            anim_acc.append({"blob": len(blobs) - 1, "componentType": 5126, "count": nf, "type": "VEC3"})
            tr_acc = len(anim_acc) - 1
            blobs.append(b"".join(rq))
            anim_acc.append({"blob": len(blobs) - 1, "componentType": 5126, "count": nf, "type": "VEC4"})
            rq_acc = len(anim_acc) - 1
            outs = [("translation", tr_acc), ("rotation", rq_acc)]
            if clip.get("scale"):
                blobs.append(b"".join(struct.pack("<3f", *clip["scale"][f][bi]) for f in range(nf)))
                anim_acc.append({"blob": len(blobs) - 1, "componentType": 5126, "count": nf, "type": "VEC3"})
                outs.append(("scale", len(anim_acc) - 1))
            for path, acc_i in outs:
                samplers.append({"input": None, "output": acc_i, "interpolation": "LINEAR"})
                channels.append({"sampler": len(samplers) - 1, "target": {"node": bi + 1, "path": path}})
        t_index = anim_acc.index(t_acc)
        for smp in samplers:
            smp["input"] = t_index
        animations.append({"name": clip_name, "samplers": samplers, "channels": channels})
    buf, views = b"", []
    for i, blob in enumerate(blobs):
        views.append({"buffer": 0, "byteOffset": len(buf), "byteLength": len(blob)})
        buf = _pad4(buf + blob)
    mins = [min(v[0][k] for v in verts) for k in range(3)]
    maxs = [max(v[0][k] for v in verts) for k in range(3)]
    acc = [
        {"bufferView": 0, "componentType": 5126, "count": nv, "type": "VEC3", "min": mins, "max": maxs},
        {"bufferView": 1, "componentType": 5126, "count": nv, "type": "VEC3"},
        {"bufferView": 2, "componentType": 5126, "count": nv, "type": "VEC2"},
        {"bufferView": 3, "componentType": 5123, "count": nv, "type": "VEC4"},
        {"bufferView": 4, "componentType": 5126, "count": nv, "type": "VEC4"},
        {"bufferView": 5, "componentType": 5126, "count": len(bones), "type": "MAT4"},
    ]
    prims = []
    for k, t in enumerate(tex_order):
        acc.append({"bufferView": 6 + k, "componentType": 5125, "count": len(groups[t]), "type": "SCALAR"})
        prims.append({"attributes": {"POSITION": 0, "NORMAL": 1, "TEXCOORD_0": 2, "JOINTS_0": 3,
                                     "WEIGHTS_0": 4}, "indices": len(acc) - 1, "mode": 4})
    base_acc = len(acc)
    for a in anim_acc:
        a = dict(a)
        a["bufferView"] = a.pop("blob")
        acc.append(a)
    for anim in animations:
        for smp in anim["samplers"]:
            smp["input"] += base_acc
            smp["output"] += base_acc
    nodes = [{"name": name, "mesh": 0, "skin": 0}]
    for i, b in enumerate(bones):
        node = {"name": b["name"], "translation": list(b["offset"])}
        kids = [j + 1 for j, c in enumerate(bones) if c["parent"] == i]
        if kids:
            node["children"] = kids
        nodes.append(node)
    roots = [i + 1 for i, b in enumerate(bones) if b["parent"] < 0]
    gltf = {
        "asset": {"version": "2.0", "generator": "dkradventure-disasm tools/assets.py"},
        "scene": 0, "scenes": [{"nodes": [0] + roots}],
        "nodes": nodes,
        "meshes": [{"name": name, "primitives": prims}],
        "skins": [{"joints": [i + 1 for i in range(len(bones))], "inverseBindMatrices": 5,
                   "skeleton": roots[0] if roots else 1}],
        "accessors": acc, "bufferViews": views, "buffers": [{"byteLength": len(buf)}],
    }
    if animations:
        gltf["animations"] = animations
    if images:
        gltf["images"], gltf["textures"], gltf["materials"] = [], [], []
        for prim, t in zip(prims, tex_order):
            if t not in images:
                continue
            gltf["images"].append({"bufferView": images[t], "mimeType": "image/png"})
            gltf["textures"].append({"source": len(gltf["images"]) - 1})
            gltf["materials"].append({"name": model["textures"][t],
                                      "pbrMetallicRoughness": {"baseColorTexture": {"index": len(gltf["textures"]) - 1},
                                                               "metallicFactor": 0.0}})
            prim["material"] = len(gltf["materials"]) - 1
            mode = _alpha_mode(blobs[images[t]])
            if mode:
                gltf["materials"][-1]["alphaMode"] = mode
    js = _pad4(json.dumps(gltf, separators=(",", ":")).encode(), b" ")
    with open(out_path, "wb") as f:
        f.write(struct.pack("<3I", 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(buf)))
        f.write(struct.pack("<2I", len(js), 0x4E4F534A) + js)
        f.write(struct.pack("<2I", len(buf), 0x004E4942) + buf)
    return nv, sum(len(g) for g in groups.values()) // 3


def clips_for(src, skeleton, nbones):
    """.bac clips that belong to a skeleton (by folder, checked by bone count)."""
    folders = {skeleton.lower() + "anims"}
    if skeleton.lower() == "male":
        folders.add("newanims")
    out = []
    for d, _, fs in os.walk(src):
        if os.path.basename(d).lower() not in folders:
            continue
        for f in sorted(fs):
            if f.lower().endswith(".bac"):
                try:
                    clip = parse_bac(open(os.path.join(d, f), "rb").read())
                except ValueError:
                    continue
                if clip["bones"] == nbones:
                    out.append((os.path.splitext(f)[0], clip))
    return out


def characters(src, dst, texture_dir=None, anims=False):
    import re
    setup = None
    for d, _, fs in os.walk(src):
        for f in fs:
            if f.lower() == "characters.xml" and "setup" in d.lower():
                setup = os.path.join(d, f)
    if not setup:
        print("Setup/Characters.xml not found", file=sys.stderr)
        return 1
    text = open(setup, "rb").read().decode("latin-1")
    pairs = re.findall(r'ModelName\s*=\s*"([^"]+)"[^>]*?Skeleton\s*=\s*"([^"]+)"', text)
    files = {}
    for d, _, fs in os.walk(src):
        in_chars = "characters" in d.lower().replace("\\", "/").split("/")
        for f in fs:
            # names clash across folders (Worlds/SkyDomes/rhino.rom is a sky):
            # files under Characters/ win
            if in_chars or f.lower() not in files:
                files[f.lower()] = os.path.join(d, f)
    os.makedirs(dst, exist_ok=True)
    n = 0
    for model_name, skel_name in pairs:
        rom = files.get(model_name.lower() + ".rom")
        skel = files.get(skel_name.lower() + ".skel")
        bas = files.get(skel_name.lower() + ".bas")
        if not (rom and skel and bas):
            print(f"skip {model_name}: missing " + ", ".join(
                x for x, y in (("model", rom), (".skel", skel), (".bas", bas)) if not y), file=sys.stderr)
            continue
        model = parse_rom(open(rom, "rb").read())
        bones = load_skeleton(skel, bas)
        clips = clips_for(src, skel_name, len(bones)) if anims else []
        nv, nt = write_skinned_glb(model, bones, os.path.join(dst, model_name + ".glb"),
                                   model_name, texture_dir, clips)
        n += 1
    print(f"{n} characters written to {dst}")
    return 0


# --- terrain (.heat world descriptor, .tqt quadtree, .tdt node grids) -------
TDT_NODE = 2436          # 16-byte header + 11 x 11 vertices of 20 bytes
_QUAD_ORDER = ((0, 0), (1, 0), (0, 1), (1, 1))   # child quadrants (x, row)


def load_field(tqt, tdt, size):
    """Return the leaf grids of one field: [(x, row, size, heights[9][9])].

    A .tqt is u32 0x00010800, u32 node count, then 24-byte nodes:
    u16 children[4] (0 = leaf), f32 LOD error, f32 centre height,
    f32 bounding radius, u32 index.  The .tdt holds one 2,436-byte grid
    per node (internal nodes are the coarser LODs): u32 0, f32 scale,
    f32 base, f32 morph scale, then 11 x 11 vertices (a 9 x 9 grid with a
    one-vertex skirt): u16 height, i16 morph delta, 4 x i16, 2 x u32
    colour (detail-texture blend).  Height = base + scale * (height +
    morph scale * delta); the delta is non-zero only on odd grid points,
    whose stored height is the parent LOD's interpolation."""
    count = struct.unpack_from("<I", tqt, 4)[0]
    if len(tqt) < 8 + 24 * count or len(tdt) != TDT_NODE * count:
        raise ValueError("field files do not match")
    children = [struct.unpack_from("<4H", tqt, 8 + 24 * i) for i in range(count)]
    leaves = []
    stack = [(0, 0.0, 0.0, float(size))]
    while stack:
        i, x, y, s = stack.pop()
        if children[i] == (0, 0, 0, 0):
            o = TDT_NODE * i
            scale, base, morph = struct.unpack_from("<3f", tdt, o + 4)
            grid = []
            for r in range(1, 10):
                row = []
                for c in range(1, 10):
                    h, d = struct.unpack_from("<Hh", tdt, o + 16 + 20 * (r * 11 + c))
                    row.append(base + scale * (h + morph * d))
                grid.append(row)
            leaves.append((x, y, s, grid))
            continue
        for ch, (dx, dy) in zip(children[i], _QUAD_ORDER):
            stack.append((ch, x + dx * s / 2, y + dy * s / 2, s / 2))
    return leaves


def parse_heat(path):
    import xml.etree.ElementTree as ET
    raw = open(path, "rb").read()
    root = ET.fromstring(raw[:raw.rfind(b"</Root>") + 7])
    info = root.find(".//DocInfo")
    settings = root.find(".//WorldInfo/Settings")
    size = float(settings.get("SplitFieldSize", "256")) if settings is not None else 256.0
    fields = []
    for f in root.find(".//Fields"):
        geo = f.get("Geometry", "").replace("\\", "/")
        pos = f.find("Position")
        fields.append({
            "name": os.path.splitext(os.path.basename(geo))[0].lower(),
            "x": float(pos.get("X")), "z": float(pos.get("Z")),
            "colour": os.path.splitext(os.path.basename(f.get("BaseColourMap", "").replace("\\", "/")))[0],
            "detail": [f.get(f"DetailTexture{k}") for k in range(1, 5) if f.get(f"DetailTexture{k}")],
        })
    extent = {k: float(info.get(k)) for k in ("mMapMinXUnits", "mMapMaxXUnits", "mMapMinZUnits", "mMapMaxZUnits")}
    return size, extent, fields


def read_instances(path):
    """Parse Instances/<field>.bin: {'static': [...], 'dynamic': [...],
    'veg': [(type, x, y, z, w)]}; placed objects are (model index,
    position, 3x3 rotation in row-vector form: world = local * R + pos)."""
    b = open(path, "rb").read()
    c = struct.unpack_from("<7I", b, 0)
    o = 28
    out = {"static": [], "dynamic": [], "veg": []}
    for i in range(c[0] + c[1]):
        r = struct.unpack_from("<I3f9f", b, o)
        out["static" if i < c[0] else "dynamic"].append((r[0], r[1:4], r[4:13]))
        o += 108
    o += 112 * c[4]
    for _ in range(c[2]):
        kind, n = struct.unpack_from("<2I", b, o)
        o += 8
        for _ in range(n):
            out["veg"].append((kind,) + struct.unpack_from("<4f", b, o))
            o += 16
    o += 8 * c[5] + 64 * c[6]
    if o != len(b):
        raise ValueError(f"{path}: instance layout not recognised")
    return out


def _world_objects(wdir, src):
    """(static names, dynamic names, {basename: .pingu path}) for a world."""
    import re
    xml = os.path.join(wdir, "Instances", "models.xml")
    if not os.path.exists(xml):
        return None
    t = open(xml, "rb").read().decode("latin-1")
    def section(tag):
        a, b = t.find(f"<{tag}>"), t.find(f"</{tag}>")
        body = t[a:b] if a >= 0 else ""
        return {int(i): os.path.splitext(os.path.basename(f.replace("\\", "/")))[0].lower()
                for i, f in re.findall(r'<Model(\d+) Filename="([^"]+)"', body)}
    pingus = {}
    for d, _, fs in os.walk(src):
        for f in fs:
            if f.lower().endswith(".pingu"):
                pingus.setdefault(f.lower()[:-6], os.path.join(d, f))
    return section("StaticModels"), section("DynamicModels"), pingus


def _write_objects(path, placed, world, pingus, cache, out_dir, Image):
    """Write placed .pingu models as one OBJ; textures become PNGs in out_dir."""
    import io
    lines = [f"# placed objects (tools/assets.py)\nmtllib objects.mtl\n"]
    base = 1
    for name, pos, R in placed:
        if name not in cache:
            p = pingus.get(name)
            cache[name] = parse_pingu(open(p, "rb").read()) if p else None
        m = cache[name]
        if not m:
            continue
        lines.append(f"o {name}\n")
        for mesh in m["meshes"]:
            for (x, y, z), _n, (u, v) in mesh["verts"]:
                wx = x * R[0] + y * R[3] + z * R[6] + pos[0]
                wy = x * R[1] + y * R[4] + z * R[7] + pos[1]
                wz = x * R[2] + y * R[5] + z * R[8] + pos[2]
                lines.append("v %.3f %.3f %.3f\nvt %.5f %.5f\n" % (wx, wy, wz, u, 1.0 - v))
            if mesh["texture"] is not None:
                world["materials"].add(m["textures"][mesh["texture"]])
                lines.append(f"usemtl {m['textures'][mesh['texture']]}\n")
            start = 0
            for length in mesh["strips"]:
                for a, b, c in strip_triangles(start, length):
                    lines.append(f"f {a + base}/{a + base} {b + base}/{b + base} {c + base}/{c + base}\n")
                start += length
            base += len(mesh["verts"])
    with open(path, "w") as f:
        f.writelines(lines)


def _veggie_patches(wdir):
    """Sprite texture of each VeggiePatchN in the world's Instances/veggies.xml."""
    import re
    xml = os.path.join(wdir, "Instances", "veggies.xml")
    if not os.path.exists(xml):
        return {}
    t = open(xml, "rb").read().decode("latin-1")
    return {int(i): f for i, f in re.findall(r'<VeggiePatch(\d+)[^>]*Filename="([^"]+)"', t)}


def _write_veggies(path, veg, patches, world):
    """Vegetation as two crossed upright quads per plant.  The game draws each
    one as a camera-facing sprite (VeggieBatch::AddSprite): 3 x scale wide and
    high, with its bottom edge at the stored position."""
    lines = ["# vegetation sprites as crossed quads (tools/assets.py)\nmtllib objects.mtl\n",
             "vt 0 0\nvt 1 0\nvt 1 1\nvt 0 1\n"]
    base = 1
    current = None
    for patch, x, y, z, scale in veg:
        tex = patches.get(patch)
        if not tex:
            continue
        if tex != current:
            world["materials"].add(tex)
            world["alpha"].add(tex)
            lines.append(f"usemtl {tex}\n")
            current = tex
        s = 3.0 * scale
        h = s / 2
        for dx, dz in ((h, 0.0), (0.0, h)):
            lines.append("v %.3f %.3f %.3f\nv %.3f %.3f %.3f\nv %.3f %.3f %.3f\nv %.3f %.3f %.3f\n" % (
                x - dx, y, z - dz, x + dx, y, z + dz, x + dx, y + s, z + dz, x - dx, y + s, z - dz))
            lines.append(f"f {base}/1 {base + 1}/2 {base + 2}/3 {base + 3}/4\n")
            base += 4
    with open(path, "w") as f:
        f.writelines(lines)


def terrain(src, dst, objects=False):
    worlds = []
    for d, _, fs in os.walk(src):
        for f in fs:
            if f.lower().endswith(".heat") and os.path.isdir(os.path.join(d, "Fields")):
                worlds.append((d, os.path.join(d, f)))
    try:
        import io
        from PIL import Image
    except ImportError:
        Image = None
    total = 0
    for wdir, heat in sorted(worlds):
        wname = os.path.basename(wdir)
        size, ext, fields = parse_heat(heat)
        out = os.path.join(dst, wname)
        os.makedirs(out, exist_ok=True)
        files = {f.lower(): f for f in os.listdir(os.path.join(wdir, "Fields"))}
        tex_dir = os.path.join(wdir, "Textures")
        texs = {f.lower(): f for f in os.listdir(tex_dir)} if os.path.isdir(tex_dir) else {}
        cell = 2.0
        gw = int((ext["mMapMaxXUnits"] - ext["mMapMinXUnits"]) / cell) + 1
        gd = int((ext["mMapMaxZUnits"] - ext["mMapMinZUnits"]) / cell) + 1
        hmap = [[None] * gw for _ in range(gd)]
        objinfo = _world_objects(wdir, src) if objects else None
        world_state = {"materials": set(), "alpha": set()}
        patches = _veggie_patches(wdir) if objects else {}
        model_cache = {}
        for fd in fields:
            tq, td = files.get(fd["name"] + ".tqt"), files.get(fd["name"] + ".tdt")
            if not (tq and td):
                continue
            leaves = load_field(open(os.path.join(wdir, "Fields", tq), "rb").read(),
                                open(os.path.join(wdir, "Fields", td), "rb").read(), size)
            mtl = fd["name"]
            with open(os.path.join(out, mtl + ".mtl"), "w") as m:
                m.write(f"newmtl {mtl}\nKd 1 1 1\nmap_Kd {mtl}.png\n")
            bog = texs.get(fd["colour"].lower() + ".bog") or texs.get(fd["name"] + ".bog")
            if bog and Image:
                _, _, dds = bog_info(open(os.path.join(tex_dir, bog), "rb").read())
                Image.open(io.BytesIO(dds)).save(os.path.join(out, mtl + ".png"))
            with open(os.path.join(out, mtl + ".obj"), "w") as f:
                f.write(f"# {wname} terrain field {fd['name']} (tools/assets.py)\nmtllib {mtl}.mtl\nusemtl {mtl}\n")
                base = 1
                for x0, y0, s, grid in leaves:
                    step = s / 8
                    for r in range(9):
                        for c in range(9):
                            lx, ly = x0 + c * step, y0 + r * step
                            f.write("v %.3f %.4f %.3f\nvt %.6f %.6f\n" % (
                                fd["x"] + lx, grid[r][c], fd["z"] + ly, lx / size, 1.0 - ly / size))
                    for r in range(8):
                        for c in range(8):
                            a = base + r * 9 + c
                            b, cc, d = a + 1, a + 9, a + 10
                            f.write(f"f {a}/{a} {cc}/{cc} {b}/{b}\nf {b}/{b} {cc}/{cc} {d}/{d}\n")
                    base += 81
                    # heightmap: bilinear resample of this leaf onto the 2-unit grid
                    n = int(s / cell)
                    for j in range(n + 1):
                        t = j * 8 / n
                        r0 = min(int(t), 7)
                        fr = t - r0
                        gz = int(round((fd["z"] + y0 - ext["mMapMinZUnits"]) / cell)) + j
                        for i in range(n + 1):
                            u = i * 8 / n
                            c0 = min(int(u), 7)
                            fc = u - c0
                            h = (grid[r0][c0] * (1 - fc) + grid[r0][c0 + 1] * fc) * (1 - fr) + \
                                (grid[r0 + 1][c0] * (1 - fc) + grid[r0 + 1][c0 + 1] * fc) * fr
                            gx = int(round((fd["x"] + x0 - ext["mMapMinXUnits"]) / cell)) + i
                            if 0 <= gz < gd and 0 <= gx < gw:
                                hmap[gz][gx] = h
            if objects and objinfo:
                ipath = os.path.join(wdir, "Instances", fd["name"] + ".bin")
                if os.path.exists(ipath):
                    inst = read_instances(ipath)
                    placed = [(objinfo[0].get(i), p, R) for i, p, R in inst["static"]] + \
                             [(objinfo[1].get(i), p, R) for i, p, R in inst["dynamic"]]
                    placed = [x for x in placed if x[0]]
                    if placed:
                        _write_objects(os.path.join(out, fd["name"] + "_objects.obj"), placed,
                                       world_state, objinfo[2], model_cache, out, Image)
                    if inst["veg"] and patches:
                        _write_veggies(os.path.join(out, fd["name"] + "_veggies.obj"), inst["veg"],
                                       patches, world_state)
            total += 1
        if objects and objinfo and world_state["materials"]:
            texfiles = {}
            for d, _, fs in os.walk(src):
                for f in fs:
                    if f.lower().endswith(".bog"):
                        texfiles.setdefault(f.lower()[:-4], os.path.join(d, f))
            with open(os.path.join(out, "objects.mtl"), "w") as m:
                for t in sorted(world_state["materials"]):
                    m.write(f"newmtl {t}\nKd 1 1 1\nmap_Kd tex_{t}.png\n")
                    m.write(f"map_d tex_{t}.png\n\n" if t in world_state["alpha"] else "\n")
                    p = texfiles.get(t.lower())
                    if p and Image:
                        _, _, dds = bog_info(open(p, "rb").read())
                        Image.open(io.BytesIO(dds)).save(os.path.join(out, f"tex_{t}.png"))
        vals = [h for row in hmap for h in row if h is not None]
        if vals and Image:
            lo, hi = min(vals), max(vals)
            k = 65535 / ((hi - lo) or 1)
            img = Image.new("I;16", (gw, gd))
            img.putdata([int(((h if h is not None else lo) - lo) * k) for row in hmap for h in row])
            img.save(os.path.join(dst, wname + "_heightmap.png"))
            with open(os.path.join(dst, wname + "_heightmap.txt"), "w") as t:
                t.write(f"{wname} heightmap: {gw} x {gd} pixels, {cell} units per pixel\n"
                        f"pixel (0, 0) = world x {ext['mMapMinXUnits']}, z {ext['mMapMinZUnits']} "
                        f"(x grows right, z grows down)\n"
                        f"height = {lo:.4f} + value * {(hi - lo) / 65535:.8f}\n")
    print(f"{total} terrain fields written to {dst}")
    return 0


# --- sprite atlases (.bed) ------------------------------------------------------
def parse_bed(data):
    """Return (texture names, (width, height), entries).  An entry is
    (name, points [(u, v) in 1/65536 of the texture], link): link is the index
    of another entry or None.  Fonts name a one-point entry after the
    character code and link it to the glyph's four-point rectangle."""
    ntex = data[1]
    o = 2
    texs = []
    for _ in range(ntex):
        e = data.index(b"\0", o)
        texs.append(data[o:e].decode("latin-1"))
        o = e + 1
    w, h, n = struct.unpack_from("<3H", data, o)
    o += 6
    entries = []
    for _ in range(n):
        k = struct.unpack_from("<H", data, o)[0]
        o += 2
        pts = [struct.unpack_from("<2I", data, o + 8 * i) for i in range(k)]
        o += 8 * k
        e = data.index(b"\0", o)
        name = data[o:e].decode("latin-1")
        o = e + 1
        link = struct.unpack_from("<H", data, o)[0]
        o += 2
        entries.append((name, pts, None if link == 0xFFFF else link))
    if o != len(data):
        raise ValueError("bed layout not recognised")
    return texs, (w, h), entries


def sprites(src, dst):
    try:
        import io
        from PIL import Image
    except ImportError:
        print("sprites needs Pillow", file=sys.stderr)
        return 1
    bogs = {}
    for d, _, fs in os.walk(src):
        for f in fs:
            if f.lower().endswith(".bog"):
                bogs.setdefault(f.lower()[:-4], os.path.join(d, f))
    n = 0
    for d, _, fs in os.walk(src):
        for f in sorted(fs):
            if not f.lower().endswith(".bed"):
                continue
            texs, _size, entries = parse_bed(open(os.path.join(d, f), "rb").read())
            bog = bogs.get(os.path.splitext(texs[0])[0].lower()) if texs else None
            if not bog:
                print(f"{f}: texture {texs} not found", file=sys.stderr)
                continue
            _, _, dds = bog_info(open(bog, "rb").read())
            atlas = Image.open(io.BytesIO(dds)).convert("RGBA")
            W, H = atlas.size
            out = os.path.join(dst, os.path.relpath(d, src), f[:-4])
            os.makedirs(out, exist_ok=True)
            used = set()
            for name, pts, link in entries:
                if not name:
                    continue
                rect = pts
                if len(pts) < 3 and link is not None and link < len(entries):
                    rect = entries[link][1]        # font glyph -> its rectangle
                if len(rect) < 3:
                    continue
                us = [u * W / 65536 for u, _ in rect]
                vs = [v * H / 65536 for _, v in rect]
                box = (int(min(us)), int(min(vs)), int(round(max(us))), int(round(max(vs))))
                if box[2] <= box[0] or box[3] <= box[1]:
                    continue
                label = f"glyph_{name}" if name.isdigit() and len(pts) < 3 else name
                label = "".join(c if c.isalnum() or c in "-_." else "_" for c in label)
                if label in used:
                    continue
                used.add(label)
                atlas.crop(box).save(os.path.join(out, label + ".png"))
                n += 1
    print(f"{n} sprites written to {dst}")
    return 0


# --- collision meshes (.kdt) --------------------------------------------------
def parse_kdt(data):
    """Return (triangles, nodes).  Triangle: (planes[4] as (nx, ny, nz, d)
    with the face plane first, bbox (min, max), material); node: (4 x i32,
    triangle count, first triangle, bbox min[3], bbox max[3])."""
    n = struct.unpack_from("<I", data, 0)[0]
    o = 4
    tris = []
    for _ in range(n):
        r = struct.unpack_from("<22fI", data, o)
        tris.append(([r[0:4], r[4:8], r[8:12], r[12:16]], (r[16:19], r[19:22]), r[22]))
        o += 92
    m = struct.unpack_from("<I", data, o)[0]
    o += 4
    nodes = [struct.unpack_from("<4i2I6f", data, o + 48 * i) for i in range(m)]
    o += 48 * m
    if o != len(data):
        raise ValueError("kdt layout not recognised")
    return tris, nodes


def _solve3(rows, rhs):
    (a, b, c), (d, e, f), (g, h, i) = rows
    det = a * (e * i - f * h) - b * (d * i - f * g) + c * (d * h - e * g)
    if abs(det) < 1e-12:
        return None
    x = (rhs[0] * (e * i - f * h) - b * (rhs[1] * i - f * rhs[2]) + c * (rhs[1] * h - e * rhs[2])) / det
    y = (a * (rhs[1] * i - f * rhs[2]) - rhs[0] * (d * i - f * g) + c * (d * rhs[2] - rhs[1] * g)) / det
    z = (a * (e * rhs[2] - rhs[1] * h) - b * (d * rhs[2] - rhs[1] * g) + rhs[0] * (d * h - e * g)) / det
    return x, y, z


def kdt_triangle(planes):
    """Corners of a .kdt triangle: the face plane meets each pair of edge planes."""
    face = planes[0]
    out = []
    for a, b in ((1, 2), (2, 3), (3, 1)):
        p = _solve3([face[:3], planes[a][:3], planes[b][:3]], [-face[3], -planes[a][3], -planes[b][3]])
        if p is None:
            return None
        out.append(p)
    return out


def collision(src, dst):
    n = 0
    for d, _, fs in os.walk(src):
        for f in sorted(fs):
            if f.lower().endswith(".hsc"):
                rel = os.path.relpath(d, src)
                os.makedirs(os.path.join(dst, rel), exist_ok=True)
                hulls = parse_hsc(open(os.path.join(d, f), "rb").read())
                write_hsc_obj(hulls, os.path.join(dst, rel, f[:-4] + "_hull.obj"), f)
                n += 1
                continue
            if not f.lower().endswith(".kdt"):
                continue
            tris, _nodes = parse_kdt(open(os.path.join(d, f), "rb").read())
            rel = os.path.relpath(d, src)
            os.makedirs(os.path.join(dst, rel), exist_ok=True)
            with open(os.path.join(dst, rel, f[:-4] + "_collision.obj"), "w") as o:
                o.write(f"# collision mesh from {f} (tools/assets.py)\n")
                k = 1
                for planes, _box, _mat in tris:
                    corners = kdt_triangle(planes)
                    if not corners:
                        continue
                    for v in corners:
                        o.write("v %.4f %.4f %.4f\n" % v)
                    o.write(f"f {k} {k + 1} {k + 2}\n")
                    k += 3
            n += 1
    print(f"{n} collision meshes written to {dst}")
    return 0


# --- convex hulls with sphere skins (.hsc, "CSH\0") ---------------------------
def parse_hsc(data):
    """Return a list of (planes, spheres) for each hull of a .hsc file.

    Layout: "CSH\0", u32 version (1), u32 hull count (1 in every file), then
    per hull u32 plane count, planes (nx, ny, nz, d; inside where n.p + d <= 0),
    u32 sphere count and spheres (x, y, z, radius).  The engine loads it as a
    Smash::cCollSkinHullSphere: a convex hull plus a "skin" of spheres."""
    if data[:4] != b"CSH\0":
        raise ValueError("not a .hsc file")
    _ver, nh = struct.unpack_from("<2I", data, 4)
    o = 12
    hulls = []
    for _ in range(nh):
        n = struct.unpack_from("<I", data, o)[0]
        planes = [struct.unpack_from("<4f", data, o + 4 + 16 * i) for i in range(n)]
        o += 4 + 16 * n
        m = struct.unpack_from("<I", data, o)[0]
        spheres = [struct.unpack_from("<4f", data, o + 4 + 16 * i) for i in range(m)]
        o += 4 + 16 * m
        hulls.append((planes, spheres))
    if o != len(data):
        raise ValueError("hsc layout not recognised")
    return hulls


def hull_faces(planes, size=1000.0):
    """One polygon per plane of the convex solid the planes bound: a large
    square on the plane clipped by every other plane.  Vertices are listed
    counter-clockwise seen from outside; empty when a plane does not touch
    the solid (redundant) and open-ended when the planes do not enclose it."""
    faces = []
    for i, (a, b, c, d) in enumerate(planes):
        o = (-a * d, -b * d, -c * d)  # point on the plane
        ref = (1.0, 0.0, 0.0) if abs(a) < 0.9 else (0.0, 1.0, 0.0)
        u = (b * ref[2] - c * ref[1], c * ref[0] - a * ref[2], a * ref[1] - b * ref[0])
        ln = math.sqrt(sum(x * x for x in u))
        u = tuple(x / ln for x in u)
        w = (b * u[2] - c * u[1], c * u[0] - a * u[2], a * u[1] - b * u[0])
        poly = [tuple(o[q] + size * (su * u[q] + sw * w[q]) for q in range(3))
                for su, sw in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        for j, (pa, pb, pc, pd) in enumerate(planes):
            if j == i or not poly:
                continue
            dist = [pa * v[0] + pb * v[1] + pc * v[2] + pd for v in poly]
            out = []
            for k in range(len(poly)):
                v0, v1, d0, d1 = poly[k], poly[(k + 1) % len(poly)], dist[k], dist[(k + 1) % len(poly)]
                if d0 <= 0:
                    out.append(v0)
                if (d0 < 0) != (d1 < 0) and d0 != d1:
                    f = d0 / (d0 - d1)
                    out.append(tuple(v0[q] + f * (v1[q] - v0[q]) for q in range(3)))
            poly = out
        if len(poly) >= 3:
            faces.append(poly)
    return faces


def _write_sphere(o, k, centre, r, rings=6, segs=8):
    """Low-poly UV sphere; returns the next vertex index."""
    x0, y0, z0 = centre
    o.write("v %.4f %.4f %.4f\n" % (x0, y0 + r, z0))
    for i in range(1, rings):
        th = math.pi * i / rings
        for j in range(segs):
            ph = 2 * math.pi * j / segs
            o.write("v %.4f %.4f %.4f\n" % (x0 + r * math.sin(th) * math.cos(ph), y0 + r * math.cos(th),
                                          z0 + r * math.sin(th) * math.sin(ph)))
    o.write("v %.4f %.4f %.4f\n" % (x0, y0 - r, z0))
    top, bot = k, k + 1 + (rings - 1) * segs
    ring = lambda i, j: k + 1 + (i - 1) * segs + j % segs
    for j in range(segs):
        o.write(f"f {top} {ring(1, j + 1)} {ring(1, j)}\n")
        for i in range(1, rings - 1):
            o.write(f"f {ring(i, j)} {ring(i, j + 1)} {ring(i + 1, j + 1)} {ring(i + 1, j)}\n")
        o.write(f"f {bot} {ring(rings - 1, j)} {ring(rings - 1, j + 1)}\n")
    return bot + 1


def write_hsc_obj(hulls, path, name):
    with open(path, "w") as o:
        o.write(f"# convex hull and sphere skin from {name} (tools/assets.py)\n")
        k = 1
        for h, (planes, spheres) in enumerate(hulls):
            o.write(f"o hull{h}\n")
            faces = hull_faces(planes)
            if spheres and any(abs(c) > 500 for f in faces for v in f for c in v):
                # the planes leave the solid open: close it at the sphere skin's bounds
                o.write("# open hull, closed at the bounds of its spheres\n")
                lo = [min(s[q] - s[3] for s in spheres) for q in range(3)]
                hi = [max(s[q] + s[3] for s in spheres) for q in range(3)]
                box = [tuple(float(q == ax) * sg for q in range(3)) + (-hi[ax] if sg > 0 else lo[ax],)
                       for ax in range(3) for sg in (1, -1)]
                faces = hull_faces(list(planes) + box)
            for f in faces:
                for v in f:
                    o.write("v %.4f %.4f %.4f\n" % v)
                o.write("f " + " ".join(str(k + i) for i in range(len(f))) + "\n")
                k += len(f)
            for s, (x, y, z, r) in enumerate(spheres):
                o.write(f"o hull{h}_sphere{s}\n")
                k = _write_sphere(o, k, (x, y, z), r)


# --- XACT wave banks (.xwb, "WBND" v3) and Xbox ADPCM -----------------------
_IMA_STEPS = [
    7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 19, 21, 23, 25, 28, 31, 34, 37, 41, 45,
    50, 55, 60, 66, 73, 80, 88, 97, 107, 118, 130, 143, 157, 173, 190, 209, 230,
    253, 279, 307, 337, 371, 408, 449, 494, 544, 598, 658, 724, 796, 876, 963,
    1060, 1166, 1282, 1411, 1552, 1707, 1878, 2066, 2272, 2499, 2749, 3024, 3327,
    3660, 4026, 4428, 4871, 5358, 5894, 6484, 7132, 7845, 8630, 9493, 10442,
    11487, 12635, 13899, 15289, 16818, 18500, 20350, 22385, 24623, 27086, 29794,
    32767]
_IMA_INDEX = [-1, -1, -1, -1, 2, 4, 6, 8]


def parse_xwb(data):
    """Return (bank name, [entry dict]) for an Xbox XACT wave bank."""
    if data[:4] != b"WBND":
        raise ValueError("not a wave bank")
    ver = struct.unpack_from("<I", data, 4)[0]
    if ver != 3:
        raise ValueError(f"wave bank version {ver} not supported")
    regions = [struct.unpack_from("<2I", data, 8 + 8 * i) for i in range(4)]
    bank_off = regions[0][0]
    _flags, count = struct.unpack_from("<2I", data, bank_off)
    name = data[bank_off + 8:bank_off + 24].split(b"\0")[0].decode("latin-1")
    meta_size = struct.unpack_from("<I", data, bank_off + 24)[0]
    meta_off, wave_off = regions[1][0], regions[3][0]
    entries = []
    for i in range(count):
        flags, fmt, off, length, loop_start, loop_len = struct.unpack_from("<6I", data, meta_off + i * meta_size)
        entries.append({
            "flags": flags,
            "codec": ("pcm", "xbox_adpcm", "wma")[fmt & 3] if fmt & 3 < 3 else "?",
            "channels": (fmt >> 2) & 7,
            "rate": (fmt >> 5) & 0x3FFFF,
            "bits": 16 if fmt >> 31 else 8,
            "data": data[wave_off + off:wave_off + off + length],
            "loop": (loop_start, loop_len),
        })
    return name, entries


def decode_xbox_adpcm(data, channels):
    """Xbox ADPCM (IMA ADPCM, 36-byte blocks per channel = 65 samples)."""
    block = 36 * channels
    out = []
    for b0 in range(0, len(data) - block + 1, block):
        preds, idxs, chans = [], [], []
        for c in range(channels):
            p, i = struct.unpack_from("<hB", data, b0 + 4 * c)
            preds.append(p)
            idxs.append(min(i, 88))
            chans.append([p])
        body = b0 + 4 * channels
        for chunk in range(8):                        # 8 x 4 bytes per channel
            for c in range(channels):
                o = body + (chunk * channels + c) * 4
                for byte in data[o:o + 4]:
                    for nib in (byte & 15, byte >> 4):
                        step = _IMA_STEPS[idxs[c]]
                        diff = step >> 3
                        if nib & 1:
                            diff += step >> 2
                        if nib & 2:
                            diff += step >> 1
                        if nib & 4:
                            diff += step
                        p = preds[c] - diff if nib & 8 else preds[c] + diff
                        preds[c] = max(-32768, min(32767, p))
                        idxs[c] = max(0, min(88, idxs[c] + _IMA_INDEX[nib & 7]))
                        chans[c].append(preds[c])
        for k in range(65):
            for c in range(channels):
                out.append(chans[c][k])
    return struct.pack(f"<{len(out)}h", *out)


def write_wav(path, pcm, channels, rate, bits=16):
    align = channels * bits // 8
    with open(path, "wb") as f:
        f.write(b"RIFF" + struct.pack("<I", 36 + len(pcm)) + b"WAVEfmt ")
        f.write(struct.pack("<IHHIIHH", 16, 1, channels, rate, rate * align, align, bits))
        f.write(b"data" + struct.pack("<I", len(pcm)) + pcm)


def bank_names(src):
    """{bank name: [(entry name, looping)]} from Setup/Samplebanks.xml."""
    import xml.etree.ElementTree as ET
    for d, _, fs in os.walk(src):
        for f in fs:
            if f.lower() == "samplebanks.xml":
                raw = open(os.path.join(d, f), "rb").read()
                root = ET.fromstring(raw[:raw.rfind(b"</Root>") + 7])
                return {bank.tag: [(e.tag, e.get("looping") == "Yes") for e in bank] for bank in root}
    return {}


def audio(src, dst):
    names = bank_names(src)
    n = 0
    seen = set()
    for d, _, fs in os.walk(src):
        for f in sorted(fs):
            if not f.lower().endswith(".xwb"):
                continue
            data = open(os.path.join(d, f), "rb").read()
            bank, entries = parse_xwb(data)
            if bank in seen:              # the archive and the disc hold the same banks
                continue
            seen.add(bank)
            listed = names.get(bank, [])
            if listed and len(listed) != len(entries):
                print(f"{bank}: {len(entries)} entries but Samplebanks.xml lists {len(listed)}; "
                      "names not used", file=sys.stderr)
                listed = []
            out = os.path.join(dst, bank)
            os.makedirs(out, exist_ok=True)
            used = {}
            for i, e in enumerate(entries):
                label = listed[i][0] if listed else f"{i:03d}"
                used[label] = used.get(label, 0) + 1
                if used[label] > 1:
                    label += f"_{used[label]}"
                if e["codec"] == "xbox_adpcm":
                    pcm = decode_xbox_adpcm(e["data"], e["channels"])
                elif e["codec"] == "pcm":
                    pcm = e["data"]
                else:
                    print(f"{bank}/{label}: {e['codec']} not supported", file=sys.stderr)
                    continue
                bits = 16 if e["codec"] == "xbox_adpcm" else e["bits"]
                write_wav(os.path.join(out, f"{i:03d}_{label}.wav"), pcm, e["channels"], e["rate"], bits)
                n += 1
    print(f"{n} sounds written to {dst}")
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
    c = sub.add_parser("characters")
    c.add_argument("src")
    c.add_argument("dst")
    c.add_argument("--textures", help="folder written by `textures --png`")
    c.add_argument("--anims", action="store_true", help="add animation clips")
    tr = sub.add_parser("terrain")
    tr.add_argument("src")
    tr.add_argument("dst")
    tr.add_argument("--objects", action="store_true", help="also export the placed models")
    sp = sub.add_parser("sprites")
    sp.add_argument("src")
    sp.add_argument("dst")
    k = sub.add_parser("collision")
    k.add_argument("src")
    k.add_argument("dst")
    w = sub.add_parser("audio")
    w.add_argument("src")
    w.add_argument("dst")
    a = ap.parse_args()
    if a.cmd == "terrain":
        return terrain(a.src, a.dst, a.objects)
    if a.cmd == "sprites":
        return sprites(a.src, a.dst)
    if a.cmd == "collision":
        return collision(a.src, a.dst)
    if a.cmd == "audio":
        return audio(a.src, a.dst)
    if a.cmd == "textures":
        return textures(a.src, a.dst, a.png)
    if a.cmd == "models":
        return models(a.src, a.dst)
    if a.cmd == "characters":
        return characters(a.src, a.dst, a.textures, a.anims)
    return 1


if __name__ == "__main__":
    sys.exit(main())
