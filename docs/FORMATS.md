# File formats

## Disc layout (`ddk/`)

| File | What |
|---|---|
| `default.xbe` | The executable (see below) |
| `Game.xml` | Platform render/input settings (PC values; Xbox/PS2 sections empty) |
| `Debug.xml` | Boot-time debug switches (see [UNUSED.md](UNUSED.md#5-debug-and-development-features)) |
| `archive.bin` / `archive.imp` | Shared archive: setup XML, characters, vehicles, weapons, front end, HUD, fonts, shaders, generic world models, skydomes |
| `nrhino.bin` / `nrhino.imp` | "Nintendo Rhino" world |
| `srhino.bin` / `srhino.imp` | "Sony Rhino" world |
| `Sound/Characters/Character.xwb`, `Sound/Environments/Env.xwb`, `Sound/Vehicles/Vehicle.xwb` | XACT wave banks |
| `Sound/Music/*.wma` | Streamed music (WMA v8, 128 kbps) |
| `Sound/dsstdfx.bin` | Standard DirectSound DSP effects image from the XDK |

## XBE (`default.xbe`)

`python3 tools/xbe.py baserom/default.xbe`

| Section | VAddr | Size | Contents |
|---|---|---|---|
| `.text` | 00011000 | 0x21C464 | Game, engine, Lua 5.0 and C runtime |
| `D3D` | 0022D480 | 0x20504 | XDK Direct3D 8 |
| `D3DX` | 00251480 | 0x504C | XDK D3DX |
| `XGRPH` | 002564E0 | 0x235C4 | XDK XGraphics |
| `DSOUND` | 0027A720 | 0x260FC | XDK DirectSound |
| `WMADEC` | 002A0AA0 | 0x1B2D4 | XDK WMA decoder |
| `XNET` | 002BBD80 | 0x11980 | XDK networking |
| `XPP` | 002CD700 | 0x65E4 | XDK peripheral (controller) port |
| `.rdata` | 002D3D00 | 0x45C6C | Constants, strings, vtables, RTTI; **kernel thunk table at the start** |
| `.data` | 00319980 | 0x1380C | Initialised globals (+0xD774 bss) |
| `DOLBY` | 0033A900 | 0x716C | Dolby Digital encoder DSP image |
| `.XTLID` | 00341A80 | 0x11A8 | XDK library function table (see below) |

Entry point: `0x00209677` (`_mainXapiStartup`). The image is signed with dev
keys, and the entry point is XOR'd with the debug key `0x94859D4B`.

### `.XTLID`: which SDK functions were linked

The linker leaves a table of the SDK functions and globals that ended up in
the image. It is not loaded at run time, but it identifies library code
without signatures.

| Offset | Size | Field |
|---|---|---|
| 0 | 4 | 0 |
| 4 | 4 | XDK build number: `0x161B` = 5659 |
| 8 | 8 × 564 | Entries: `u32 id`, `u32 address` |

`id >> 16` is the library and `id & 0xFFFF` is the function's index within
that library. The index counts every function the SDK header declares,
including ones this game did not link, so the gaps between entries matter.

| Library | Entries | Header | Index order |
|---|---|---|---|
| 1 | 67 | `xbox.h` (XAPI) | Declaration order |
| 2 | 94 | `winbase.h` (XAPI) | Declaration order |
| 4 | 72 | `winsockx.h` (Winsock, XNet) | Declaration order |
| 8 | 64 | `d3d8.h` | Alphabetical by class, then method; inherited `D3DResource` methods get an index in each class |
| 9 | 69 | `d3dx8math.h` | Alphabetical (`D3DXColor…`, `D3DXMatrix…`, `D3DXPlane…`, `D3DXQuaternion…`, `D3DXVec2/3/4…`), inline functions included |
| 0xB | 173 | `dsound.h` (DirectSound, WMA, XFile/XWave) | Alphabetical |
| 0xD | 25 | `xgraphics.h` | Alphabetical |

Functions that signatures had already named act as anchors. A gap between two
anchors that holds exactly as many declared functions as it has indices names
everything in it; each such name was then checked against the body (argument
count, callees). About 180 names in `config/symbols.txt` come from this table
and carry an `XTLID lib:index` comment. It also showed one wrong signature
match: the function at `0x0020F2E6` labelled `XNetStartup` is `Sleep`.

### Engine namespaces (from RTTI)
These are the codenames of Climax's engine modules. The number is how many
classes with vtables each namespace has.

`Plancake` 99 · `Wittgenstein` 35 (AI behaviours) · `Quark` 34 (particles) ·
`MetallicaFX` 32 · `Net` 27 · `Crayon` 20 (lighting) · `Store` 19 · `Smash` 18 ·
`B1Model` 18 · `Tooter` 17 (audio?) · `Terrain` 17 · `Oats` 15 (serialisation) ·
`Gabe` 15 · `Savage` 14 (geometry) · `Wahoo` 10 (streamed terrain objects) ·
`TweakVar` 10 · `Pingu` 10 (`.pingu` models) · `Odeon` 10 · `Lego` 10 ·
`Dyne1` 8 (physics) · `Coffee` 8 · `NServer` 6 · `LumberJack` 6 (profiling) ·
`Bass` 6 (resource manager) · `Core` 4 · `Boom` 4 · `Bantam` 3 · `NIP` 3 ·
`OddJob` 2 (job system) · `NFile` 2

Source paths embedded in assert strings look like `../Metallica\<dir>/<file>.cpp`
and `../libs/Lua/Lua5Core\<file>.cpp`.

## Archive index (`*.bin`)

`python3 tools/archive.py list ddk/archive.bin`

The index is a serialised object tree:

```
u32 header                  0x00020040
object := F0 0D AB CD  u32 type_hash  field*  object*  DE AD DC BA
field  := u32 field_hash  value
```

| Type hash | Object |
|---|---|
| `4939A99A` | root (field `version` f32 = 1.0) |
| `883F44F4` | archive (fields `imp_name`, `flag`) |
| `3B763986` | directory (`name`, `path`) |
| `D35266D1` | file (`name`, `offset`, `size`, `compression`) |

| Field hash | Name | Encoding |
|---|---|---|
| `48E65B4B` | version | f32 |
| `3A8274CC` | imp file name | u16 len + chars |
| `B3CD22BE` | flag ("false") | u16 len + chars |
| `01EE2EC7` | name | u16 len + chars |
| `5499DBCE` | path | u16 len + chars |
| `A1593019` | offset in `.imp` | u64 |
| `2BEAB2CB` | stored size | u64 |
| `111D987D` | compression (`lzss` / `none`; the reader's table also knows `zlib` and `lzhuf`) | u16 len + chars |

Once the root object closes, the rest of the file is uninitialised sector
slack: random leftover memory, which the parser ignores.

## Archive data (`*.imp`)

Starts with `iMp0 FF FF FF FF`. Each file is stored at its `offset`:

- `none`: raw bytes.
- `lzss`: a 12-byte header `{u32 checksum?, u32 method = 1, u32 uncompressed_size}`
  followed by standard LZSS: 4 KiB ring buffer zero-filled, first write
  position 0xFEE, flag byte read LSB first (1 = literal), and a 2-byte match
  `offset = b0 | (b1 & 0xF0) << 4`, `length = (b1 & 0x0F) + 3`.

## Textures (`.bog`, "BOG 1.01")

| Offset | Type | Meaning |
|---|---|---|
| `0x00` | char[12] | `BOG 1.01` + spaces |
| `0x0C` | u32 | `0x100` (flags?) |
| `0x10` | u32 | width |
| `0x14` | u32 | height |
| `0x18` | u32 | 1 |
| `0x1C` | u32 | 1 |
| `0x20` | u32 | size of the DDS that follows |
| `0x28` | — | a complete DDS file (`DDS ` magic, standard header, data) |

All 1,349 textures in the three archives are DXT1 (1,138) or DXT5 (211), none
are cube maps. DXT data is not swizzled on the Xbox, so the embedded DDS is
usable directly: `python3 tools/assets.py textures extracted/ out/ --png`.

## Models (`.pingu`, "PINGU 1.03")

Static models, handled by the `Pingu` namespace (`cPinguData`,
`cPinguResourceManager`, opaque/alpha renderables). The layout below parses
**all 691 model files exactly to their last byte**, and every vertex lies
inside the bounding box stored in its file.

```
0x00  char[12]   "PINGU 1.03"
0x0C  u32        texture count  T
0x10  u32        0
0x14  u32        mesh count     M
0x18  f32        bounding-sphere radius
0x1C  f32[3]     bounding-box minimum
0x28  f32[3]     bounding-box maximum
0x34  T x 140    texture entries: char[128] name (no extension) + 3 u32 (usually 1, 1, x)
      M x mesh:
        +0x00 u32[11] header: [0] render flags, [1] base texture (-1 = none),
                      [2], [3] overlay texture layers (-1 = none),
                      [5] strip count S, [6] vertex count V, [7..10] 0xFFFFFFFF
        +0x2C u32[S]  vertices per strip
        then  V x 84  vertices: position f32[3], normal f32[3], UV f32[2],
                      16 bytes 0, 20 bytes 0xFF, f32[4] NaN (unused slots)
```

Geometry is a set of **triangle strips** (alternating winding); simple props
use 4-vertex strips, i.e. one quad each. The loader's debug messages (compiled
out, strings left behind) list what a model holds: textures, texture
animations, meshes, radius.

`python3 tools/assets.py models extracted/ out/` writes `.obj` + `.mtl`
(textures referenced as `<name>.png`, so run `textures --png` into the same
folder first).

**Textures per mesh.** In all 692 files the base and overlay words together
reference every texture of the file, and only those. The overlay layers are
blend masks (`newalpha4`-`8`), dirt, cracks, rust and tyre overlays drawn on
top of the base texture; OBJ export uses the base only. Render flags seen:
`0` opaque, `2` alpha-tested cut-out (fences, wire, hair), `4` unlit (skies),
`6` unlit with alpha (muzzle flashes), `8` the debug `Missing` placeholder,
plus `0x40` and `0x800` bits not identified yet.
Still unknown: header word 4 and the unused vertex slots.

## Large landscape pieces (`.row`, "WAHOO 1.03")

The `Wahoo` namespace (`cWahooData`, `cWahooManager`, the "Wahoos" profiler
scope) draws big static scenery: town blocks, bridges, the deathmatch arena,
water, pylon wires. They are placed by `Instances/Wahoos.xml` and loaded by
`Wahoo_LoadModelFiles` next to a `.kdt` of the same name (collision). The
layout below comes from the loader (`cWahooData` ctor and `Init`, which
walks the file with the same sizes) and parses **all 21 `.row` files
exactly to their last byte**.

```
0x00  char[12]   "WAHOO 1.03"
0x0C  u32        ARGB colour (close to the model's main colour)
0x10  u32        texture count T
0x14  u32        second texture list count (0 in every file)
0x18  u32        0x24-byte record count (0 in every file)
0x1C  u32        node count N
0x20  T x 140    texture entries as in .pingu: char[128] name + 3 u32 (1, 1, 0)
      N x node (pre-order binary tree):
        +0x00 u32      mesh count M (0 = inner node, followed by its two children)
        +0x04 u32      0x4C-byte record count (0 in every file)
        +0x08 f32      bounding-sphere radius
        +0x0C f32[3]   bounding-sphere centre
        +0x18 f32[3]   bounding-box minimum
        +0x24 f32[3]   bounding-box maximum
        +0x30 u32      uninitialised (leftover memory)
        M x mesh:
          +0x00 u32[10] [0] render flags (0, or 2 = alpha-tested), [1] base
                        texture, [2], [3] overlay layers (-1 = none),
                        [4] strip count S, [5] vertex count V, [6..9] -1
          +0x28 u32[S]  vertices per strip
          then  V x 52  vertices: position f32[3], normal f32[3], UV f32[2],
                        overlay UV f32[2], u32[2] 0, ARGB colour
```

The nodes form a bounding-volume hierarchy: every inner node's box holds
both children's boxes (all 6,242 nodes checked), the leaves (with meshes)
are one more than the inner nodes in every file, and every vertex lies
inside its leaf's sphere. Strips are consecutive and wound like `.pingu`
(48,919 of 48,921 triangles face the way their vertex normals point). The
overlay UVs are non-zero, and the vertex alpha differs from `FF`, only on
meshes with an overlay layer, so the alpha is the overlay's blend weight.

`python3 tools/assets.py models extracted/ out/` also exports these
(`<name>_row.obj`).

## Skinnable models (`.rom`, "ROM 1.32")

Used for characters and animals (skinned), skydomes and many props. The
layout below parses **all 187 `.rom` files exactly to their last byte**;
every vertex lies inside the stored bounding box, and in all 27 skinned
meshes every vertex's bone weights sum to 1.

```
0x00  char[12]   "ROM 1.32"
0x0C  u32        texture count T
0x20  u32        mesh count M
0x24  u32, u32   -1, -1
0x2C  f32        -1.0
0x30  f32[3]     bounding-box minimum
0x3C  f32[3]     bounding-box maximum
0x48  T x 140     texture records: char[128] name, u8[4] usually 00 00 01 01
                 (last byte 0 for sky textures), u32 (4 for the muzzle-flash
                 textures, else 0), u32 -1
      M x mesh:
        +0x00 u32[7]  header: [0] render flags (as PINGU), [1] 1 = skinned,
                      [2] base texture, [3], [4] overlay layers (-1 = none)
        +0x1C u32     strip count S
        +0x20 u32     vertex count V
        +0x24 u32     1
        +0x28 S x (u32 length, u32 first vertex)
        then  V x 112 vertices:
                +0  position f32[3]    +12 normal f32[3]   +24 tangent f32[3]
                +36 UV f32[2]          +64 bone index i32[4] (-1 = none)
                +80 bone weight f32[4] (NaN when unused)
        then  bone batches until their strip counts add up to S:
                i32[18] bone palette, u32 bones used, u32 strips, u32 vertices
        then  S x u32 strip indices
```

As with PINGU, the texture words of all meshes together cover every texture
of the file in all 187 models.

Names repeat across folders: `Worlds/SkyDomes/rhino.rom` is a sky dome,
not the rhino character in `Characters/newCharacters/rhino/`.

Static props have a single batch with an empty palette (all -1, 0 used).
Skinned models split each mesh into batches of at most 18 bones, the limit
of one draw call. `tools/assets.py models` exports `.rom` geometry in the
rest pose as `<name>_rom.obj` (OBJ has no skinning; bones and weights are
parsed but not yet written).

## Skeletons (`.skel` + `.bas`)

`Setup/Characters.xml` maps each character to a model and a skeleton
(`ModelName`, `Skeleton`); all human characters share `Male` (31 bones).

- **`.skel`** is text: `skel_version 1.01`, `bones N`, `groups G`, one
  `parent <child>, <parent>` line per bone, then named `bonegroup` masks
  listing bones (used to animate body parts separately). The older
  `skel_version 1.00` (only `ATVbloke.skel`) lists left/right `mirror` bone
  pairs instead of parents.
- **`.bas`** ("BAS 1.03"): u32 bone count at `0x0C`, then one 288-byte
  record per bone from `0x10`: the bone name at `+0` (the rest of that area
  is uninitialised exporter memory) and the **rest-pose translation relative
  to the parent** at `+256` (f32[3]). Rotations are zero in every rest pose
  seen; `+280` holds a constant 0.507 whose meaning is unknown.

Checked against the skinned models: vertices fully weighted to a bone lie 3-5
times closer to that bone's joint than to a random joint (human rig: median
0.15 vs 0.82), so vertex bone indices are skeleton indices, not palette slots.

`python3 tools/assets.py characters extracted/ out/ --textures <png dir>`
writes one skinned glTF 2.0 file (`.glb`) per character: mesh (one primitive
and material per base texture, with alpha mode MASK or BLEND when the texture
has 1-bit or graded alpha), joint hierarchy with rest pose and inverse bind
matrices, per-vertex joints and weights, embedded textures. All 17 characters with a model on the disc pass a
structural check (accessor sizes, index/joint ranges, weights summing to 1).

## Animations (`.bac`, "BAC 2.05")

Keyframed skeletal clips. The layout below parses **all 227 clips exactly to
their last byte**, all frame times increase, and the first frame's bone
translations equal the skeleton's rest offsets (`.bas`) for the clips of
every animal and for `newAnims` on `Male`.

```
0x00  char[12]  "BAC 2.05", NUL, then 3 padding bytes (FF FF FF, or leftover
                memory in one clip per folder)
0x0C  u32       bones B
0x10  u32       bones in the exporter's scene (>= B)
0x14  u32       frames F
0x18  u32       translation index bits (8 or 16)
0x1C  u32       rotation index bits (8 or 16)
0x20  u32       scale index bits (0 = no scale track, else 8)
0x24  u32       translation key count
0x28  u32       rotation key count
0x2C  u32       scale key count
0x30  u32[2]    0
0x38  u16[B]    bone -> scene bone index, padded with 0xFFFF to 4 bytes
                (absent in GogglesAnims and TestAnims, the older clips)
      f32[F-1]  time from each frame to the next (1/30 s usually, 1/100 s in
                GogglesAnims, longer when a pose is held); then u32 0
      keys      translation f32[3] x count, rotation f32[4] (x, y, z, w)
                x count, scale f32[3] x count
      indices   per track, F x B key indices (frame-major: frame*B + bone),
                each table padded to 4 bytes except the last
```

Keys are stored once and shared: a bone that does not move points every frame
at the same key, which is how 30 fps clips stay small. Rotations are local to
the parent bone and unit length.

`python3 tools/assets.py characters extracted/ out/ --textures <png dir> --anims`
adds every clip whose folder and bone count match a character's skeleton to
its `.glb` as a glTF animation (linear translation/rotation/scale channels
per joint): 158 clips for each human (`newAnims`), 4-6 for each animal and
Diddy Kong. A structural check passes for all 1,919 exported animations
(increasing times, unit quaternions, a channel set per joint).

## Wave banks (`.xwb`, XACT "WBND" version 3)

The Xbox XDK's XACT wave bank layout, version 3:

```
0x00  "WBND", u32 version 3
0x08  4 x (u32 offset, u32 length): bank data, entry metadata, (unused),
      wave data
bank data:  u32 flags, u32 entry count, char[16] bank name,
            u32 metadata entry size (24), u32 0x40, u32 alignment (4), u32 0
metadata:   per entry u32 flags/duration (0 here), u32 format,
            u32 offset into wave data, u32 length, u32 loop start, u32 loop length
format:     bits 0-1 codec (0 PCM, 1 Xbox ADPCM, 2 WMA), 2-4 channels,
            5-22 sample rate, 23-30 block align, 31 16-bit
```

There is no name table. The names come from `Setup/Samplebanks.xml`, the
list the banks were built from: one element per wave, in bank order, with
the requested compression and looping. The game reads the same file at
startup (`LoadSampleBanksXml`) and `Setup/SoundDatabase.xml` refers to waves
by those names (`Sample="Mustang"`, or `FirstSample` + `NumSamples` for a
run of consecutive waves). Entry counts match the list in all three banks.

Although the list asks for ADPCM, every entry is stored as **16-bit PCM**
(mono 44.1/22.05/16 kHz; the wind is 22.05 kHz stereo). `tools/assets.py`
still decodes Xbox ADPCM (IMA ADPCM in 36-byte blocks of 65 samples per
channel) in case other builds use it.

`python3 tools/assets.py audio extracted/archive out/sound` writes
`<bank>/<index>_<name>.wav`.

The music (`Sound/Music/*.wma`) is ordinary WMA (the `wmav2` codec) that any player handles.

## Worlds (`Worlds/<Name>/`)

A world folder holds `settings.xml` (sky, fog, draw distance, pool sizes),
the descriptor `<Name>.heat`, the terrain (`Fields/`, `Textures/`,
`materials/`), object placement (`Instances/`, plus per-mission copies in
`Mission1/Instances/`), AI/spline data (`.aid`, `.spl`) and scripts.

### `.heat`: world descriptor (XML)
Written by the terrain editor; the game reads it in `LoadWorldTerrainSettings`.
`DocInfo` gives the map extent (`mMapMin/MaxX/ZUnits`), `WorldInfo/Settings`
the field size (`SplitFieldSize` = 256) and `Fields` one entry per field:
the editor's source names (`Geometry=".\Fields\srhino0505.ter"`,
`BaseColourMap=".\ColourMaps\srhino0505.tga"`), up to four detail textures
and a `<Position>` (world x, z of the field's corner).

| World | Fields | Extent (x, z) |
|---|---|---|
| SRhino | 16 x 16 | 0..4096, -256..3840 |
| NRhino | 4 x 4 | 0..1024, 0..1024 |

Field `<world>AABB` lies at x = AA x 256, z = MinZ + (N - 1 - BB) x 256.
Neighbouring fields share their border heights (the mean difference is under 2 cm).

### Terrain fields (`Fields/*.tqt` + `*.tdt`)
Each field is a quadtree whose nodes all carry an 11 x 11 vertex grid: the
leaves are full detail, internal nodes are the coarser LODs.

```
.tqt  u32 0x00010800, u32 node count N
      N x 24 bytes: u16 children[4] (0 = leaf; quadrants x-major:
                    (0,0) (1,0) (0,1) (1,1)), f32 LOD error,
                    f32 centre height, f32 bounding radius, u32 index
.tdt  N x 2436 bytes, one per node:
      u32 0, f32 scale, f32 base, f32 morph scale
      11 x 11 vertices, rows along z, columns along x; the outer ring is a
      skirt copy of the 9 x 9 grid inside it. 20 bytes each:
        u16 height, i16 morph delta, i16[4] (0 or +-32767; unknown),
        u32 colour, u32 colour (detail-texture blend weights, R/G channels)
```

Height = base + scale x (height + morph scale x delta). The delta is non-zero
only on odd grid points, whose stored height is exactly the interpolation of
their neighbours (the parent LOD's surface), so the game can morph between
LODs. With the delta, leaf edges match to 0.011 m at worst (without it,
0.58 m), and vegetation instances sit on the surface (median 4 cm off in
SRhino). The 9 x 9 grid spans the node, so a 16-unit leaf has 2-unit spacing.

### Field textures and surface materials
- `Textures/<field>.bog` (256 x 256, one texel per unit) is the field's colour
  map; `<field>Small.bog` (128 x 128) its distant version; `_light` /
  `_lightSmall` exist for 16 SRhino fields. Texture rows run along z like the
  vertex rows. The detail textures (tarmac, sand, cracked ground, grass) are
  blended on top using the vertex colours.
- `materials/<field>.mat` (8,192 bytes): a 128 x 128 grid of 4-bit surface
  types, one per 2 x 2 units, rows along z. Each value indexes the list in
  `Setup/Materials.xml` (2 Tarmac, 9 Grass, 10 Sand, 12 Sand_Bank, ...);
  these drive tyre dust, skids and sounds. The Tarmac cells line up with the
  grey roads of the colour maps.

`python3 tools/assets.py terrain extracted/ out/` writes every field as an
`.obj` in world coordinates with its colour map, plus a 16-bit heightmap of
each world (`<World>_heightmap.png`, 2 units per pixel, scale in the `.txt`).
With `--objects` the placed models are written too (`<field>_objects.obj`),
and the vegetation as crossed quads (`<field>_veggies.obj`). In the game each
plant is a camera-facing sprite (`VeggieBatch::AddSprite`) 3 x its scale wide
and high, with its bottom edge at the stored position (the batch pivot is
(0, -1)); up to 15 near plants are drawn one by one, sorted by distance, and the
rest are batched and fade out with distance.

### Instances (`Instances/<field>.bin`)
Objects placed on each field. All 544 files (both worlds, base and mission
copies) parse exactly:

```
u32[7]  counts: static, dynamic, vegetation groups, vegetation total,
        "112-byte" objects, mission groups, mission items
(static + dynamic) x 108 bytes: u32 model (index into Instances/models.xml
        StaticModels / DynamicModels), f32 position[3], f32 rotation[9]
        (row-vector form: world = local x R + position), f32[9] (a second
        matrix, usually the same rotation), f32 tint RGBA, u32 0
count[4] x 112 bytes: same as above with one more u32
vegetation groups: u32 patch index (always 0), u32 n, then n x (f32 position[3], f32 scale)
mission groups x 8 bytes, then mission items x 64 bytes (only in
        Mission1/Instances/)
```

Vegetation: `Instances/veggies.xml` lists the plant sprites (`VeggiePatchN`:
`Type="0"`, a texture, a tint). Each entry in a `.bin` is a position (on the
ground, to a few centimetres) and a random scale (0.4-1.0 in SRhino, 0.1-0.6
in NRhino). A group's first word is the index of its patch
(`cFieldInstances::LoadVeggies` reads `patches[word]`); it is 0 in every
group, so all vegetation uses `VeggiePatch0` (see
[UNUSED.md](UNUSED.md#vegetation-patches-that-are-never-drawn)). The loader
skips a group when the veggie pool has too few free nodes left.

`models.xml` names collision files (`.\SmallModels\Watertower.clm`); the
visible model is the `.pingu` with the same base name (all but
`ComplexModels\Turbine.clm` resolve). The rotation convention was settled
by fence panels, rail cars and track pieces: with row vectors their long axis
points at the next piece of the same kind (mean |cos| 0.85, against 0.66 for
the transpose and about 0.64 for random). `terrain --objects` places them:
their lowest point ends a median 0.3 m below the ground, i.e. slightly sunk in,
as props usually are.

### Collision
- **`.kdt`** (228 files, all parse exactly): u32 triangle count, then 92
  bytes per triangle: four planes (nx, ny, nz, d): the face plane, then one
  plane per edge, a bounding box padded by about 3 cm, and a u32 material
  (always 2). Then a u32 node count and 48-byte kd-tree nodes (4 x i32
  links, -1 = none; triangle count, first triangle; bounding box).
  Intersecting the face plane with each pair of edge planes gives the
  corners; every rebuilt corner lies inside its triangle's box, and the
  meshes follow the visible models (median 2.5 cm from the nearest visual
  vertex). Collision is simplified: a crate is only its four side walls.
  `python3 tools/assets.py collision extracted/ out/` writes them as OBJ.
- **`.hsc`** ("CSH\0"): convex hulls for movable props and vehicles
  (crates, barrels, bins, signs, fences, and each of the 17 vehicles), loaded by
  `LoadHullFile` / `cVehicleCollisionCache` as a
  `Smash::cCollSkinHullSphere`: a hull plus a "skin" of spheres. All 154
  files (63 distinct names) parse exactly:

  ```
  "CSH\0", u32 version (1), u32 hull count (1 in every file)
  per hull: u32 plane count, planes (nx, ny, nz, d; inside where n.p + d <= 0)
            u32 sphere count, spheres (x, y, z, radius)
  ```

  The normals are unit length. Clipping each plane by all the others gives a
  closed solid for 58 of the 63 hulls (some vehicle hulls carry a few
  planes that touch nothing); five (`Turbine`, `TurbineBase`,
  `TurbineBlades`, `Telegraph_pole`, `Dyn_Fence_Rally_Lrg`) are open, with
  too few planes to enclose a solid. For most props the hull's bounding box is
  within a few centimetres of the visible model's and contains all of its
  vertices; tall props such as `TrafficLights`, `Lamp_Post` and
  `WaterTower_Support` only cover part of the model. The spheres sit inside
  the hull, mostly touching its faces (a crate has twelve 4 cm spheres: one at each
  corner and one halfway up each vertical edge); on vehicles they form a looser contact set.
  `collision` writes each hull and its spheres as `<name>_hull.obj`.
- `models.xml` names `.clm` files; there are none on the disc, the game uses
  the `.kdt`/`.hsc` of the same name.

### Markers and AI tracks
- **`.spl`** (XML): `NodeList` of named `Node`s with `Pos`, `Look`, `Up`.
  The code looks nodes up by name (`PlayerStart`, `NORTH`).
- **`.aid`** ("AID 1.05"): u32 0, u32 1, u32 1, u32 node count, a 24-byte
  track name, 8 more bytes, then 120 bytes per node starting at 0x38
  (32 bytes of zeros, position, direction, up vector, extents, then links
  as indices with -1 = none).

## Sprite atlases (`.bed`) and front-end layouts (`.fex`/`.feb`)

`.bed` describes the sprites in one texture (all 43 parse exactly):

```
u8 1, u8 texture count, texture names (C strings, ".tga" source names;
the texture is the .bog with the same base name)
u16 atlas width, u16 atlas height, u16 entry count
entry: u16 point count n, n x (u32 u, u32 v) in 1/100000 of the texture (`LoadBedFile`
       multiplies by 1e-5),
       C-string name, u16 link (index of another entry, 0xFFFF = none)
```

Sprites are usually 4-point rectangles. Fonts store each character as a
one-point entry named by its character code (`"65"` = A) that links to the
glyph's rectangle. `python3 tools/assets.py sprites extracted/ out/` cuts
every named sprite and glyph into its own PNG (775 in total).
`python3 tools/metasprites.py extracted/ out/` writes the composites: atlas
JSON and annotated sheets, the nine-slice boxes (`<group>_ANCHOR_NW` ...
`_SE` entries, drawn by a layout sprite with `BoxName="<group>"`), and
every layout layer drawn at 640x480.

`.fex` is the front-end layout as XML (layers, objects, rectangles,
focus order), `.fpj` a project listing fonts and `.fex` documents, and
`.feb` the same layout in the engine's binary object format (the
`0x00020040` header and `F0 0D AB CD` / `DE AD DC BA` object markers of the
archive index). Every layer and object ID of each `.fex` is also in its `.feb`.

Layout rectangles (`mRect`, a sprite's `Rct`) are in the parent object's
-1..1 space with y up: a child with X=-1 Y=-1 W=2 H=2 fills its parent. A
layer's root is the screen. `mJustify` is a bit field: bits 0-1 horizontal
(0 left, 1 centre, 2 right), bit 4 vertical centring. The `.fpj` project
lists the fonts a document's `mFont` indexes. Its string file
(`Strings/text_*.txt`) only holds `NONE`, so every `mpStringName` is the
literal text.

## Named points (`.pts`, "POINT 1.00")

Attachment points for a model: every vehicle's `chassis.pts` and the
animated `Turbine`'s two parts (`TurbineBase.pts`, `TurbineBlades.pts`).
All 19 files parse exactly:

```
0x00  char[16]   "POINT 1.00", zero padded
0x10  u32        point count N
0x14  N x 80     char[32] name, f32[3] position, f32[9] 3x3 orientation
```

`Serialise_VehicleChassis` reads `<vehicle>/chassis.pts`, and
`LoadInstanceModelsXml` reads `<name>.pts` for a complex object. A complex
object's parts have `P2O` (pivot to origin) and `P2M` (parent to mount)
points. A Mustang's chassis has 55 points, and they spell out the whole
car-combat vehicle:

- the wheels (`_wheelFL` ...), suspension wishbones (`_wishFL` ...) and the
  steering wheel (`_steer`);
- the detachable panels: doors, bonnet, boot, wings and armour (`_doorFL`,
  `_armourF`, `_armourL2`, ...), each with a `...centre` point;
- door handles inside and out (`doorFLi`, `doorFLo`), seats (`seatFLc`,
  `seatFRc`) and the pedals (`accel`, `brake`), used to place the driver;
- weapon mounts (`weapon0`, `weapon2`, `weapon3`);
- the lights (`HEADLIGHT`, `TAILLIGHT`, `BRAKELIGHT`) and exhausts
  (`smokeL`, `smokeR`).

Vehicle chassis orientations are scaled by 0.01 (3ds Max centimetres); the
Turbine's are plain rotations.

## Older exports nothing loads (`.bum`, `.shm`, `.params`)

- **`.bum`** (`BurningBarrel`, `WaterTower`, `windmill` in
  `Worlds/Generic/Models/`): XML like the complex object's `.xml`, plus
  per part a `DynamicModel` ID and `Pivot2Origin` / `Parent2Mount` 4x3
  matrices. The executable never names the extension; the one placed
  complex object, `Turbine`, has a `.pts` with `P2O`/`P2M` points instead.
- **`.shm`** (21 files in `Vehicles/Generic/`): `ROM 1.29` meshes, an older
  version of the `ROM 1.32` layout, each beside a `.pingu` of the same name
  (wheels for road, sand and snow, sport body kits, `monster`, `hearse`,
  `Raptor`, ...). They have no textures, and nothing loads them.
- **`.params`** (`Vehicles/Generic/Generic.params`): the car physics as text,
  `KEYWORD<tab>values` lines with `//` comments (`MASS`, `GEARRATIOS`,
  `WHEELSTIFFNESS`, ..., and `ATV_BEGIN`/`ATV_END` blocks). The executable
  still has its reader (`Dyne1_ParseParamsText` with `Dyne1_ParseCarParams`
  and `Dyne1_ParseDriveAndWheelParams`, about 10 KB of code), but nothing
  calls it: handling comes from each vehicle's `<name>_handling.xml`.

## Asset extensions seen

| Ext | Guess |
|---|---|
| `.bac` | skeletal animation clip (`BAC 2.05`, decoded above) |
| `.skel` / `.bas` | skeleton / skeleton binding |
| `.pingu` | model (the `Pingu` namespace) |
| `.rom` | render object / mesh |
| `.row` | large landscape piece (`WAHOO 1.03`, decoded above) |
| `.bog` | texture |
| `.bed` | sprite/font atlas descriptor (decoded above) |
| `.ker` | font kerning |
| `.hsc` / `.kdt` / `.clm` | convex hulls / collision mesh with kd-tree (decoded above) / name used in models.xml |
| `.bum` | complex object exported with each part's pivot matrices (XML); not loaded, see below |
| `.pts` | named points (`POINT 1.00`), see below |
| `.shm` | older mesh export (`ROM 1.29`) beside each `Vehicles/Generic` `.pingu`; not loaded |
| `.params` | text car-physics settings (`Vehicles/Generic/Generic.params`); not loaded |
| `.fex` / `.feb` / `.fpj` | front-end layout (XML) / its binary form / front-end project (see above) |
| `.aid` / `.spl` | AI data / splines |
| `.heat` | world descriptor from the terrain editor (decoded above) |
| `.tqt` / `.tdt` / `.mat` | terrain quadtree / node grids / surface materials (decoded above) |
| `.lua` | Lua 5.0 scripts (plain text) |
