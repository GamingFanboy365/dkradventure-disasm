#!/usr/bin/env python3
"""Export the game's composite ("meta") sprites from extracted files.

    python3 tools/metasprites.py extracted/ out/metasprites

Writes, under out/:

atlases/<atlas>.json      every entry of every sprite atlas (.bed): name,
                          points in texture pixels, bounding box, link
atlases/<atlas>_sheet.png the atlas texture with every named entry outlined
                          and labelled
boxes/<atlas>_<group>_<W>x<H>.png
                          nine-slice boxes: atlases whose entries are named
                          <group>_ANCHOR_NW/N/NE/W/C/E/SW/S/SE (front-end
                          windows and message boxes) assembled at a few sizes,
                          the way a cDOSprite with BoxName="<group>" draws them
layouts/<document>/<layer>.png
                          every layer of every front-end/HUD layout (.fex)
                          drawn at 640x480: sprites (whole textures, named
                          atlas boxes and nine-slice boxes), text in the
                          layout's font, and referenced layers from other
                          documents (REF_LAYER_*).  A preview: string pulse
                          effects, focus states and list contents are not
                          drawn.
layouts/<document>/<layer>.json
                          the objects that were placed, with pixel rectangles

Reads only the user's own extracted files; needs Pillow.
"""
import io
import json
import os
import re
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import assets  # noqa: E402

SCREEN = (640, 480)
ANCHORS = ["NW", "N", "NE", "W", "C", "E", "SW", "S", "SE"]


def index_files(src):
    by_rel, by_base = {}, {}
    for d, _, fs in os.walk(src):
        for f in fs:
            p = os.path.join(d, f)
            rel = os.path.relpath(p, src).replace("\\", "/").lower()
            by_rel[rel] = p
            by_base.setdefault(f.lower(), p)
    return by_rel, by_base


class Store:
    def __init__(self, src):
        from PIL import Image
        self.Image = Image
        self.src = src
        self.by_rel, self.by_base = index_files(src)
        self.tex_cache, self.bed_cache = {}, {}

    def find(self, path, ext):
        """game path like 'Frontend\\Textures\\Background' -> file"""
        p = path.replace("\\", "/").strip("/").lower()
        if not p.endswith(ext):
            p += ext
        for rel, full in self.by_rel.items():
            if rel.endswith(p):
                return full
        return self.by_base.get(os.path.basename(p))

    def texture(self, path):
        key = path.lower()
        if key not in self.tex_cache:
            f = self.find(path, ".bog")
            img = None
            if f:
                _, _, dds = assets.bog_info(open(f, "rb").read())
                img = self.Image.open(io.BytesIO(dds)).convert("RGBA")
            self.tex_cache[key] = img
        return self.tex_cache[key]

    def atlas(self, path):
        """(image, {name: box}, entries) for a .bed path (without extension)"""
        key = path.lower()
        if key not in self.bed_cache:
            f = self.find(path, ".bed")
            res = None
            if f:
                texs, _size, entries = assets.parse_bed(open(f, "rb").read())
                img = self.texture(os.path.join(os.path.dirname(path), os.path.splitext(texs[0])[0])) if texs else None
                if img is None and texs:
                    img = self.texture(os.path.splitext(texs[0])[0])
                if img is not None:
                    res = (img, boxes_of(entries, img.size), entries)
            self.bed_cache[key] = res
        return self.bed_cache[key]


def entry_box(pts, size):
    W, H = size
    us = [u * W / 100000 for u, _ in pts]
    vs = [v * H / 100000 for _, v in pts]
    return (round(min(us)), round(min(vs)), round(max(us)), round(max(vs)))


def boxes_of(entries, size):
    out = {}
    for name, pts, link in entries:
        rect = pts
        if len(pts) < 3 and link is not None and link < len(entries):
            rect = entries[link][1]
        if name and len(rect) >= 3 and name not in out:
            out[name] = entry_box(rect, size)
    return out


# --- atlases ------------------------------------------------------------------
def export_atlases(st, dst):
    from PIL import ImageDraw
    n = 0
    for rel, f in sorted(st.by_rel.items()):
        if not rel.endswith(".bed"):
            continue
        texs, size, entries = assets.parse_bed(open(f, "rb").read())
        base = rel[:-4].replace("/", "_")
        img = st.texture(os.path.join(os.path.dirname(rel), os.path.splitext(texs[0])[0])) if texs else None
        if img is None and texs:
            img = st.texture(os.path.splitext(texs[0])[0])
        W, H = img.size if img is not None else size
        meta = {"file": rel, "textures": texs, "atlas_size": list(size), "texture_size": [W, H], "entries": []}
        for i, (name, pts, link) in enumerate(entries):
            e = {"index": i, "name": name,
                 "points": [[round(u * W / 100000, 2), round(v * H / 100000, 2)] for u, v in pts],
                 "link": link}
            if len(pts) >= 3:
                e["box"] = list(entry_box(pts, (W, H)))
            if name.isdigit() and len(pts) < 3:
                e["character"] = chr(int(name))
            meta["entries"].append(e)
        os.makedirs(os.path.join(dst, "atlases"), exist_ok=True)
        json.dump(meta, open(os.path.join(dst, "atlases", base + ".json"), "w"), indent=1)
        if img is not None:
            sc = max(1, 512 // max(W, H))
            sheet = img.resize((W * sc, H * sc), st.Image.NEAREST)
            bg = st.Image.new("RGBA", sheet.size, (40, 40, 48, 255))
            bg.alpha_composite(sheet)
            d = ImageDraw.Draw(bg)
            for name, box in boxes_of(entries, (W, H)).items():
                b = [box[0] * sc, box[1] * sc, box[2] * sc - 1, box[3] * sc - 1]
                d.rectangle(b, outline=(255, 64, 64, 255))
                label = chr(int(name)) if name.isdigit() else name
                d.text((b[0] + 2, b[1] + 1), label, fill=(255, 255, 0, 255))
            bg.save(os.path.join(dst, "atlases", base + "_sheet.png"))
        n += 1
    return n


# --- nine-slice boxes -----------------------------------------------------------
def nine_slice(st, img, boxes, group, w, h):
    parts = {a: boxes.get(f"{group}_ANCHOR_{a}") for a in ANCHORS}
    if not all(parts[a] for a in ("NW", "NE", "SW", "SE")):
        return None
    out = st.Image.new("RGBA", (w, h), (0, 0, 0, 0))

    def piece(a):
        b = parts.get(a)
        return img.crop(b) if b else None
    nw, ne, sw, se = (piece(a) for a in ("NW", "NE", "SW", "SE"))
    lw, th = nw.size
    rw, bh = se.size
    mw, mh = max(1, w - lw - rw), max(1, h - th - bh)
    for a, (x, y, pw, ph) in {"NW": (0, 0, lw, th), "N": (lw, 0, mw, th), "NE": (w - rw, 0, rw, th),
                              "W": (0, th, lw, mh), "C": (lw, th, mw, mh), "E": (w - rw, th, rw, mh),
                              "SW": (0, h - bh, lw, bh), "S": (lw, h - bh, mw, bh),
                              "SE": (w - rw, h - bh, rw, bh)}.items():
        p = piece(a)
        if p is None or pw <= 0 or ph <= 0:
            continue
        out.alpha_composite(p.resize((pw, ph), st.Image.BILINEAR), (x, y))
    return out


def box_groups(boxes):
    return sorted({m.group(1) for n in boxes for m in [re.match(r"(.+)_ANCHOR_(NW|N|NE|W|C|E|SW|S|SE)$", n)] if m})


def export_boxes(st, dst):
    n = 0
    for rel in sorted(st.by_rel):
        if not rel.endswith(".bed"):
            continue
        at = st.atlas(rel[:-4])
        if not at:
            continue
        img, boxes, _ = at
        for g in box_groups(boxes):
            for w, h in ((128, 64), (256, 128), (320, 240)):
                b = nine_slice(st, img, boxes, g, w, h)
                if b is None:
                    continue
                os.makedirs(os.path.join(dst, "boxes"), exist_ok=True)
                b.save(os.path.join(dst, "boxes", f"{rel[:-4].replace('/', '_')}_{g}_{w}x{h}.png"))
                n += 1
    return n


# --- layouts --------------------------------------------------------------------
ROOT = (-1.0, -1.0, 2.0, 2.0)


def local(el, parent):
    """an mRect/Rct is in its parent's -1..1 space; return it in screen -1..1 space"""
    if el is None:
        return parent
    X, Y, W, H = (float(el.get(k, 0)) for k in ("X", "Y", "W", "H"))
    px, py, pw, ph = parent
    return (px + (X + 1) / 2 * pw, py + (Y + 1) / 2 * ph, W / 2 * pw, H / 2 * ph)


def rect_px(r):
    X, Y, W, H = r
    sw, sh = SCREEN
    x0 = (X + 1) / 2 * sw
    y0 = (1 - (Y + H)) / 2 * sh          # layout space is -1..1 with y up
    return [round(x0), round(y0), round(W / 2 * sw), round(H / 2 * sh)]


def colour(el, name):
    c = el.find(name)
    if c is None:
        return (255, 255, 255, 255)
    return tuple(int(round(float(c.get(k, 1)) * 255)) for k in "RGBA")


def tint(img, rgba, alpha=1.0):
    r, g, b, a = rgba
    if (r, g, b, a) == (255, 255, 255, 255) and alpha >= 1:
        return img
    from PIL import Image, ImageChops
    px = img.split()
    ch = [ImageChops.multiply(px[i], Image.new("L", img.size, v)) if v != 255 else px[i]
          for i, v in enumerate((r, g, b))]
    al = px[3].point(lambda v: int(v * a / 255 * alpha))
    return Image.merge("RGBA", ch + [al])


class Layouts:
    def __init__(self, st):
        self.st = st
        self.docs = {}          # rel path (lower, '/') -> root element
        self.fonts = {}         # doc rel -> [font paths]
        for rel, f in st.by_rel.items():
            if rel.endswith(".fex"):
                try:
                    self.docs[rel] = ET.fromstring(open(f, "rb").read().decode("latin-1"))
                except ET.ParseError as e:
                    print(f"{rel}: {e}", file=sys.stderr)
            elif rel.endswith(".fpj"):
                txt = open(f, "rb").read().decode("latin-1")
                fonts = [m.group(2) for m in sorted(re.finditer(r'<Font(\d+) mFontName="([^"]+)"', txt),
                                                    key=lambda m: int(m.group(1)))]
                for d in re.findall(r'mPath="([^"]+)"', txt):
                    self.fonts[d.replace("\\", "/").lower()] = fonts

    def doc_key(self, path):
        p = path.replace("\\", "/").lower()
        for k in self.docs:
            if k.endswith(p):
                return k
        return None

    def layers(self, key):
        ml = self.docs[key].find("mLayers")
        return list(ml) if ml is not None else []

    def font(self, key, idx):
        fonts = None
        for d, fl in self.fonts.items():
            if key.endswith(d):
                fonts = fl
        if not fonts or idx >= len(fonts):
            return None
        return self.st.atlas(fonts[idx])

    def draw_text(self, canvas, key, el, placed, rect):
        text = el.get("mpStringName", "")
        if not text or text == "NONE":
            return
        fnt = self.font(key, int(el.get("mFont", 0)))
        x, y, w, h = rect_px(rect)
        placed.append({"id": el.get("mID"), "type": "string", "text": text, "rect": [x, y, w, h]})
        if not fnt:
            return
        img, boxes, _ = fnt
        lh = max((b[3] - b[1] for b in boxes.values()), default=0)
        if not lh:
            return
        # the font's own pixel size at 640x480, shrunk to fit the box height
        scale = min(1.0, h / lh) * float(el.get("mScale", 1))
        space = max(1, round(lh * 0.35 * scale))
        gap = 0

        def width(word):
            return sum((round((boxes[str(ord(c))][2] - boxes[str(ord(c))][0]) * scale) + gap)
                       if str(ord(c)) in boxes else space for c in word)
        lines, cur = [], ""
        for word in text.split(" "):
            cand = (cur + " " + word) if cur else word
            if cur and width(cand) > w * 1.3:
                lines.append(cur)
                cur = word
            else:
                cur = cand
        lines.append(cur)
        gh = round(lh * scale)
        j = int(el.get("mJustify", 0))
        total = gh * len(lines)
        cy = y + (h - total) // 2 if j & 0x10 else y
        col = colour(el, "mColour1")
        alpha = float(el.get("mAlpha", 1))
        for line in lines:
            tw = width(line)
            hx = j & 3
            cx = x if hx == 0 else (x + (w - tw) // 2 if hx == 1 else x + w - tw)
            for ch in line:
                b = boxes.get(str(ord(ch)))
                if not b:
                    cx += space
                    continue
                gw = max(1, round((b[2] - b[0]) * scale))
                g = img.crop(b).resize((gw, max(1, round((b[3] - b[1]) * scale))), self.st.Image.BILINEAR)
                canvas.alpha_composite(tint(g, col, alpha), (int(cx), int(cy + gh - g.size[1])))
                cx += gw + gap
            cy += gh

    def draw_sprite(self, canvas, el, placed, rect):
        spr = el.find("mpDSSprite")
        r = spr.find("Rct") if spr is not None else None
        x, y, w, h = rect_px(local(r, rect))
        tex, boxname = el.get("TexName", ""), el.get("BoxName", "")
        placed.append({"id": el.get("mID"), "type": "sprite", "texture": tex, "box": boxname, "rect": [x, y, w, h]})
        if w <= 0 or h <= 0 or not tex:
            return
        piece = None
        at = self.st.atlas(tex) if boxname else None
        if at and boxname in box_groups(at[1]):
            piece = nine_slice(self.st, at[0], at[1], boxname, w, h)
        elif at and boxname in at[1]:
            piece = at[0].crop(at[1][boxname]).resize((w, h), self.st.Image.BILINEAR)
        else:
            img = self.st.texture(tex)
            if img is None:
                return
            if spr is not None:
                U0, U1, V0, V1 = (float(spr.get(k, d)) for k, d in (("U0", 0), ("U1", 1), ("V0", 1), ("V1", 0)))
                W, H = img.size
                # V runs bottom-up in the layout (V0 = 1 at the bottom edge)
                box = (round(min(U0, U1) * W), round((1 - max(V0, V1)) * H),
                       round(max(U0, U1) * W), round((1 - min(V0, V1)) * H))
                if box[2] > box[0] and box[3] > box[1]:
                    img = img.crop(box)
            piece = img.resize((w, h), self.st.Image.BILINEAR)
        if piece is None:
            return
        col = colour(spr, "mColourTL") if spr is not None else (255, 255, 255, 255)
        canvas.alpha_composite(tint(piece, col, float(el.get("mAlpha", 1))), (x, y))

    def draw(self, canvas, key, el, placed, parent=ROOT, depth=0):
        if depth > 8 or el.get("mVisible", "1") == "0":
            return
        rect = local(el.find("mRect"), parent)
        lid = el.find("mLayerID")
        if lid is not None:
            k2 = self.doc_key(lid.get("mDocument", ""))
            if k2:
                for layer in self.layers(k2):
                    if layer.get("mID") == lid.get("mLayer"):
                        self.draw(canvas, k2, layer, placed, rect, depth + 1)
        if el.get("TexName") is not None:
            self.draw_sprite(canvas, el, placed, rect)
        elif el.get("mpStringName") is not None:
            self.draw_text(canvas, key, el, placed, rect)
        cl = el.find("mChildList")
        kids = cl.find("Children") if cl is not None else None
        if kids is not None:
            for k in sorted(kids, key=lambda c: -float(c.get("mZedOffset", 0) or 0)):
                self.draw(canvas, key, k, placed, rect, depth + 1)

    def export(self, dst):
        n = 0
        for key in sorted(self.docs):
            name = os.path.splitext(os.path.basename(key))[0]
            for layer in self.layers(key):
                canvas = self.st.Image.new("RGBA", SCREEN, (0, 0, 0, 255))
                placed = []
                self.draw(canvas, key, layer, placed)
                out = os.path.join(dst, "layouts", name)
                os.makedirs(out, exist_ok=True)
                lid = re.sub(r"[^\w-]", "_", layer.get("mID") or layer.tag)
                canvas.save(os.path.join(out, lid + ".png"))
                json.dump(placed, open(os.path.join(out, lid + ".json"), "w"), indent=1)
                n += 1
        return n


def main():
    if len(sys.argv) != 3:
        print(__doc__)
        return 1
    try:
        st = Store(sys.argv[1])
    except ImportError:
        print("needs Pillow", file=sys.stderr)
        return 1
    dst = sys.argv[2]
    a = export_atlases(st, dst)
    b = export_boxes(st, dst)
    c = Layouts(st).export(dst)
    print(f"{a} atlases, {b} nine-slice boxes, {c} layout layers written to {dst}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
