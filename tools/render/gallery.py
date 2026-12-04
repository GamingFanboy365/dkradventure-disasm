# gallery.py ZIPROOT: writes ZIPROOT/gallery.html linking every rendered view and composite image
import os, sys, html, glob, re
Z = sys.argv[1]
def imgs(pattern):
    return sorted(glob.glob(os.path.join(Z, pattern), recursive=True))
sections = [
    ("Vehicles, assembled (body parts in place; wheels not attached)", imgs("models/archive/Vehicles/*/*_assembled_*.jpg")),
    ("Vehicle parts", [p for p in imgs("models/archive/Vehicles/**/*_view.jpg")]),
    ("Weapons", imgs("models/archive/Weapons/*_view.jpg")),
    ("Pick-up items", imgs("models/archive/Items/**/*_view.jpg")),
    ("World objects: shared (Worlds/Generic)", imgs("models/archive/Worlds/Generic/**/*_view.jpg")),
    ("World objects: SRhino", imgs("models/srhino/Worlds/SRhino/**/*_view.jpg")),
    ("World objects: NRhino", imgs("models/nrhino/Worlds/NRhino/**/*_view.jpg")),
    ("Sky domes", imgs("models/archive/Worlds/SkyDomes/*_view.jpg")),
    ("Placeholder models (Init)", imgs("models/archive/Init/*_view.jpg")),
    ("Worlds: overviews", imgs("terrain/*/*_overview_*.jpg")),
    ("Worlds: SRhino terrain fields with placed objects and plants", imgs("terrain/SRhino/*_view.jpg")),
    ("Worlds: NRhino terrain fields with placed objects and plants", imgs("terrain/NRhino/*_view.jpg")),
    ("Front-end and HUD screens (layout composites)", imgs("metasprites/archive/layouts/**/*.png")),
    ("Nine-slice boxes", imgs("metasprites/archive/boxes/*.png")),
    ("Sprite atlases (annotated)", imgs("metasprites/*/atlases/*_sheet.png")),
    ("Collision meshes and hulls", imgs("collision/**/*_view.jpg")),
]
out = ['<!doctype html><html><head><meta charset="utf-8"><title>DKR Adventure assets</title>',
       '<style>body{font-family:system-ui,sans-serif;background:#1c1d21;color:#ddd;margin:16px}'
       'h2{margin-top:32px;border-bottom:1px solid #444;padding-bottom:4px}'
       'nav a{color:#9cf;margin-right:12px;line-height:1.8}'
       '.g{display:flex;flex-wrap:wrap;gap:10px}.c{width:240px;font-size:12px;word-break:break-all}'
       '.c img{width:240px;height:180px;object-fit:contain;background:#000;border-radius:4px}'
       'a{color:#9cf}</style></head><body><h1>Diddy Kong Racing Adventure: asset views</h1>',
       '<p>Click a picture for full size. The files themselves are next to each picture in the folders.</p><nav>']
for i, (t, l) in enumerate(sections):
    if l:
        out.append(f'<a href="#s{i}">{html.escape(t.split(":")[0] if len(t) > 40 else t)} ({len(l)})</a>')
out.append('</nav>')
n = 0
for i, (t, l) in enumerate(sections):
    if not l:
        continue
    out.append(f'<h2 id="s{i}">{html.escape(t)} ({len(l)})</h2><div class="g">')
    for p in l:
        r = os.path.relpath(p, Z).replace(os.sep, "/")
        label = re.sub(r"_view\.jpg$", "", r.split("/", 2)[-1])
        out.append(f'<div class="c"><a href="{html.escape(r)}"><img loading="lazy" src="{html.escape(r)}"></a><br>{html.escape(label)}</div>')
        n += 1
    out.append('</div>')
out.append('</body></html>')
open(os.path.join(Z, "gallery.html"), "w").write("\n".join(out))
print(n, "images in gallery.html")
