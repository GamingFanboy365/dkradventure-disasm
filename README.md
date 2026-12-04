# Diddy Kong Racing Adventure — disassembly

A disassembly of Climax Group's 2004 Xbox pitch demo for **Diddy Kong Racing
Adventure**, a GameCube Diddy Kong Racing sequel that was never made.

- [docs/GAME.md](docs/GAME.md): what the game was meant to be, and facts
  about the build
- [docs/UNUSED.md](docs/UNUSED.md): unused and leftover content
- [docs/LUA_API.md](docs/LUA_API.md): the Lua scripting API, and which
  parts the demo uses
- [docs/FORMATS.md](docs/FORMATS.md): XBE layout, archive formats, engine
  modules
- [docs/DEBUG.md](docs/DEBUG.md): patching the executable to unlock the
  developer switches (`make debug-xbe`)
- [docs/STRUCTS.md](docs/STRUCTS.md): structure layouts recovered so far
  (agents, characters, riding, configs, input codes)
- [docs/ENGINE.md](docs/ENGINE.md): how the engine fits together (start-up,
  state machine, the frame, the object model, scripting, worlds)
- [docs/PLATFORM.md](docs/PLATFORM.md): the Xbox functions the game's own
  code calls (Direct3D, DirectSound, XAPI, Winsock, input), i.e. what a port
  would have to replace

## Progress

<!-- progress:start -->
**Overall completion: 100.00%** `████████████████████`

| Area | Classified | Named | Class known | Completion | Functions named |
|---|---|---|---|---|---|
| Game code (.text) | 100.00% | 100.00% | 0.00% | **100.00%** | 24,104 / 24,104 |
| XDK libraries | 100.00% | 100.00% | 0.00% | **100.00%** | 4,054 / 4,054 |
| **All code** | 100.00% | 100.00% | 0.00% | **100.00%** | 28,158 / 28,158 |
| **Code that runs** (seen in xemu) | — | 100.00% | 0.00% | **100.00%** | 5,641 / 5,641 |

Of the named functions, 7,084 (4.25% of all code) are trivial stubs and accessors with mechanical names that only describe the body (`nullsub_`, `ReturnZero_`, `GetMember10_`, `SetMember4_`, `CtorZero8_`, `JmpTo_`, `Expr_GetM8PlusM4Times4_`, ...). Almost none of them is called from anywhere. 560 of those are only named by category (`SetFields_`, `GetExpr_`, `Wrap_<callee>_`, `UnreachedCode_`, `SehFunclet_`, ...), with the body in the comment.

*Code that runs* = functions observed executing in xemu (`config/coverage.txt`, from `tools/coverage.py`). 
*Classified* = code-section bytes that are either decoded instructions or data the code refers to (padding excluded); the rest is still unknown. *Named* = function bytes with a real name. *Class known* = the class a function belongs to is known (virtual functions from RTTI, other methods from `this` calls), but not what it does. *Completion* = named + ½ class-known, by bytes. Regenerate with `make progress`.
<!-- progress:end -->

| | |
|---|---|
| Target | `default.xbe`, SHA-1 `c361f295cfaf924a733a1fa09dbd9deaab8040d3` |
| Listing round trip | **byte-identical**: every section rebuilt from `asm/` matches |
| Vtables named from RTTI | 948 (class hierarchy in `asm/classes.txt`) |
| Lua bindings recovered | 85 engine functions, 80 object methods (Vehicle/Agent/Trigger), 83 standard-library functions |
| XDK symbols | ~650 (D3D8, DSound, XGraphics, XNet, XAPI), via XbSymbolDatabase |
| Kernel imports named | 163 (all) |

## Setup

No game data lives in this repository. You need your own copy of the
prototype.

1. Install the Python dependency: `pip install -r requirements.txt`
   (capstone).
2. Copy `ddk/default.xbe` into `baserom/`.
3. Run:

```bash
make            # check hash, XDK signatures, disassemble into asm/, verify, progress
make info       # print XBE header, sections and linked XDK libraries
make extract DDK=/path/to/ddk   # unpack archive/nrhino/srhino into extracted/
make luadoc     # regenerate docs/LUA_API.md (uses extracted/ for usage marks)
make platform   # regenerate docs/PLATFORM.md (platform functions the game calls)
make progress   # recompute the progress table in this README
```

`make` clones [XbSymbolDatabase](https://github.com/Cxbx-Reloaded/XbSymbolDatabase)
into `build/` the first time, to name XDK library functions. By default its
signature files are only read as data. `make xdk-cli` also builds and runs
the project's own scanner, which adds SDK globals and functions it finds
through cross-references; `make xdk` then merges both. Without network
access, skip all of this with `make NOXDK=1`.

`.claude/settings.json` allows Claude Code to run exactly those cmake/scanner
commands without a permission prompt.

## Output (`asm/`, generated)

| File | Contents |
|---|---|
| `text.s`, `d3d.s`, ... `xtlid.s` | One listing per XBE section |
| `functions.csv` | Every detected function: address, section, size, name, xref count |
| `vtables.csv` | Vtables recovered through RTTI, with class name and slot count |
| `classes.txt` | RTTI class hierarchy (`Class : bases...`) |
| `class_sizes.csv` | `sizeof` of subsystem classes, from memory-profiler scopes |
| `lua_bindings.csv` | Every Lua C function: library, name, handler |
| `kernel_imports.csv` | Kernel thunk table → xboxkrnl export names |
| `symbols.txt` | Every name used in the listings |

Each line in a listing has the form:

```
glabel cCameraPropertyBase__scalar_deleting_dtor
/* 00011230 f6 44 24 04 01                 */  test byte ptr [esp + 4], 1
```

`tools/verify.py` reads the bytes in those comments, rebuilds the executable
from them, and checks its SHA-1. So the listings never silently drop or
duplicate a byte.

## Naming

Tables and strings that sit inside code sections (the D3D, DirectSound,
XGraphics and WMA data at the ends of their sections) are listed in
`config/data_ranges.txt`; the disassembler keeps them as data, and a
function's size ends at its last instruction, so they do not count as code.

Names are applied in this priority order:

1. `config/symbols.txt`: hand-written names. **Add your findings here.**
   A line ends in `func` to force a function start, or `label` to stop the
   disassembler from treating an address as one (a jump-table case inside
   a larger function).
2. `build/xdk_symbols.txt`: XDK library functions matched by signature.
3. Analysis passes: Lua bindings (`Lua_Game_SetGameTime`,
   `Lua_Agent_Ride`, `lua_string_format`, `LuaRegister_*`, `LuaDispatch_*`,
   `LuaClass_*__thunk`), RTTI destructors
   (`Class__scalar_deleting_dtor`, `Class__dtor`), constructors (store the
   vtable into `this` and return it: `Class__ctor`), destructors found the
   same way (reset the vtable, own class first, return nothing) and factories (vtable
   stored into a fresh `operator_new` block: `Class__new`), constructors
   named by the memory-profiler label they are allocated under, and the
   static initialisers that register classes for dynamic creation
   (`Class__RegisterClass`, with the factory as `Class__Create`).
4. xboxkrnl imports: `__imp__KeQueryPerformanceCounter` etc.
5. Non-virtual methods: a function called with `ecx` = the caller's own
   `this` (kept in a register, `mov ecx, esi; call F`) and that reads `ecx`
   before writing it is a method of the caller's class (or of the most-derived
   base shared by all callers): `Class__method_ADDR`. Class known, method not.
6. RTTI: `Namespace__Class__vftable`, `Namespace__Class__vfunc_NN`. A virtual
   function is named after the most-base class that introduced it, and
   method names spread along vtable slots: name one implementation in
   `config/symbols.txt` (e.g. `0x... cObject__Update`) and every override in
   that slot family becomes `Owner__Update`.
7. Automatic: `func_`, `loc_`, `jtbl_` (switch tables), `str_`, `dat_`.

## Tools

| Script | Purpose |
|---|---|
| `tools/xbe.py` | XBE header/section/library parser |
| `tools/disasm.py` | Recursive-descent disassembler (capstone) with RTTI, Lua, jump-table and string handling |
| `tools/verify.py` | Byte-exact round-trip check of the listings |
| `tools/xdksig.py` | XDK library signature matcher (reads XbSymbolDatabase as data) |
| `tools/make_xiso.py` | Builds an Xbox disc image from the game folder, for xemu |
| `tools/assets.py` | Converts extracted assets: textures (`.bog`) to DDS/PNG, models (`.pingu`, `.rom`) to OBJ, characters to skinned, animated glTF (`.bac` clips), wave banks (`.xwb`) to WAV, terrain to OBJ + heightmaps, collision meshes and convex hulls to OBJ, sprite atlases to PNGs |
| `tools/metasprites.py` | Composite sprites: every atlas as JSON plus an annotated sheet, nine-slice window boxes, and every front-end/HUD layout layer (`.fex`) drawn at 640x480 from its sprites and font text |
| `tools/render/` | Pictures of every converted model, vehicle and world (three.js in headless Chromium) and a `gallery.html` to browse them; see its README |
| `tools/coverage.py` | Turns xemu `-d in_asm` logs into `config/coverage.txt` (which functions ran) |
| `tools/make_retail.py` | Re-encodes the entry point/import table for retail kernels and writes a shareable `.bps` patch (unverified; needs a signature-skipping BIOS) |
| `tools/patch_debug.py` | Makes a developer-mode copy of the executable (reads `Debug.xml` on disc boots; `--level-select` restores the hidden level select) |
| `tools/progress.py` | Progress metrics; updates the table above |
| `tools/naming/` | Mechanical names for tiny unreferenced bodies: `smallbodies.py` collects them, `accessors2.py` names exact shapes, then whole expressions via `symeval.py` (a small symbolic evaluator), then a category; `unknown.py` labels the leftover unknown bytes in code sections as unreached code, data or pointer tables |
| `tools/luadoc.py` | Generates `docs/LUA_API.md` |
| `tools/api_surface.py` | Generates `docs/PLATFORM.md` from the disassembly |
| `tools/archive.py` | List/extract the `.bin`/`.imp` archives (with LZSS) as raw files; `tools/assets.py` converts them |
| `tools/xboxkrnl.py` | Kernel export ordinal table (from nxdk, CC0) |

## Next steps

Every function now has a name and every code-section byte is classified, but
"100%" means *named*, not *understood*. What is worth doing next:

- Replace mechanical names with purpose names. About 7,100 functions are named
  only by their body shape (`GetMember10_`, `Expr_...`, and 560 only by
  category: `SetFields_`, `Wrap_<callee>_`, `UnreachedCode_`, ...). Almost
  none is called from anywhere, so this is low priority except where a caller
  or vtable slot turns up.
- Confirm the guesses: about 5,150 comments in `config/symbols.txt` end in
  `(probable)`, where the name comes from behaviour or call context rather
  than a string, RTTI or signature.
- Unreached code and unreferenced data inside code sections are labelled
  `UnreachedCode_`, `CodeSecData_` and `CodeSecTable_` (from
  `tools/naming/unknown.py`); most are leftovers after no-return calls,
  dead thunks and library tables, and some may be worth a look.
- Structures: `docs/STRUCTS.md` covers the main gameplay classes; most
  other classes are only known through their field accesses in the
  function comments of `config/symbols.txt`.
