# Model views

Renders a picture of every converted model (three.js in headless Chromium)
and writes `gallery.html`, so the assets can be browsed without a 3D program.

```bash
cd tools/render && npm install three@0.160.0 playwright && cd ../..
python3 -m http.server 8765 --bind 127.0.0.1 &      # from the repository root
python3 tools/render/jobs.py . out > out/jobs.json   # out/ = output of tools/assets.py
node tools/render/render.js out/jobs.json
python3 tools/render/gallery.py out
```

The output folder must be inside the served folder. Vehicles are drawn with
their body parts in place but without wheels. Character models are skipped.
