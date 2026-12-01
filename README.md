# Diddy Kong Racing Adventure — disassembly

A disassembly of Climax Group's 2004 Xbox pitch demo for **Diddy Kong Racing
Adventure**, a GameCube Diddy Kong Racing sequel that was never made.

- [docs/GAME.md](docs/GAME.md): what the game was meant to be, and facts
  about the build
- [docs/UNUSED.md](docs/UNUSED.md): unused and leftover content
- [docs/FORMATS.md](docs/FORMATS.md): XBE layout, archive formats, engine
  modules

## Status

| | |
|---|---|
| Target | `default.xbe`, SHA-1 `c361f295cfaf924a733a1fa09dbd9deaab8040d3` |
| Listing round trip | **byte-identical** (every section rebuilt from `asm/` matches) |
| Functions found | ~23,000 (about 744k instructions) |
| Vtables named from RTTI | 948 |
| Kernel imports named | 163 |
| Hand-named symbols | see `config/symbols.txt` |

## Setup

No game data lives in this repository. You need your own copy of the
prototype.

1. Install the Python dependency: `pip install -r requirements.txt`
   (capstone).
2. Copy `ddk/default.xbe` into `baserom/`.
3. Run:

```bash
make            # checks the hash, disassembles into asm/, verifies the round trip
make info       # print XBE header, sections and linked XDK libraries
make extract DDK=/path/to/ddk   # unpack archive/nrhino/srhino into extracted/
```

## Output (`asm/`, generated)

| File | Contents |
|---|---|
| `text.s`, `d3d.s`, ... `xtlid.s` | One listing per XBE section |
| `functions.csv` | Every detected function: address, section, size, name, xref count |
| `vtables.csv` | Vtables recovered through RTTI, with class name and slot count |
| `kernel_imports.csv` | Kernel thunk table → xboxkrnl export names |
| `symbols.txt` | Every name used in the listings |

Each line in a listing has the form:

```
glabel cCameraPropertyBase__vfunc_00
/* 00011230 f6 44 24 04 01                 */  test byte ptr [esp + 4], 1
```

`tools/verify.py` reads the bytes in those comments, rebuilds the executable
from them, and checks its SHA-1. So the listings never silently drop or
duplicate a byte.

## Naming

Names are applied in this priority order:

1. `config/symbols.txt`: hand-written names. **Add your findings here.**
2. xboxkrnl imports: `__imp__KeQueryPerformanceCounter` etc.
3. RTTI: `Namespace__Class__vftable`, `Namespace__Class__vfunc_NN`.
4. Automatic: `func_`, `loc_`, `jtbl_` (switch tables), `str_`, `dat_`.

## Tools

| Script | Purpose |
|---|---|
| `tools/xbe.py` | XBE header/section/library parser |
| `tools/disasm.py` | Recursive-descent disassembler (capstone) with RTTI, jump-table and string handling |
| `tools/verify.py` | Byte-exact round-trip check of the listings |
| `tools/archive.py` | List/extract the `.bin`/`.imp` archives (with LZSS) |
| `tools/xboxkrnl.py` | Kernel export ordinal table (from nxdk, CC0) |

## Next steps

- Name the XDK library functions (D3D, DSOUND, XAPI, LIBCMT) by matching
  them against XDK 5659 signatures.
- Locate the Lua 5.0 core and the bound engine functions (`Game.*`,
  `Player:*`, `Sound.*`); their names are in the string table.
- Follow the level-select code to see whether the missing levels can be
  reached.
