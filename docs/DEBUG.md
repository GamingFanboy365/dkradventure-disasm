# Developer mode

The demo still contains Climax's developer switches, but a normal disc boot
never reads them (see [UNUSED.md](UNUSED.md#how-the-boot-settings-are-chosen-resolved)).
`tools/patch_debug.py` makes a copy of the executable that does.

> **Status: untested in-game.** Everything below comes from reading the
> code. Treat the effects as expectations until someone runs it.

## Making the patched executable

```bash
make debug-xbe        # -> build/default_debug.xbe
```

Copy it into the game folder in place of `default.xbe` (keep a backup of
the original), next to the existing `Debug.xml`. It runs where the original
runs: the executable is signed with development keys, so that's an emulator
such as xemu, or a modified console.

| Patch | What it changes |
|---|---|
| `read-debug-xml` (always) | `LoadDebugXml` no longer skips on disc boots, so `Debug.xml` is applied |
| `devkit` (`make debug-xbe DEVKIT=1`) | the game believes it is on a development kit; this also enables debug panels and the "Nipple" network debug server, which may wait for a PC tool to connect. *Experimental.* |

The tool refuses to run on anything but the known `default.xbe` (SHA-1
check), checks the original bytes at each patch site, and recomputes the
section digests (SHA-1 of the section size followed by its data).

## Editing `Debug.xml`

The copy of `Debug.xml` on the disc is a developer's personal setup and will
probably **not** work as-is with the patched executable:

| Setting on the disc | Problem | Change it to |
|---|---|---|
| `TryArchiveFirst="No"` | looks for loose files first; the disc only has the `.bin`/`.imp` archives | `Yes` |
| `SkipFrontend="Yes"` + `Environment="Desert"` | boots straight into the desert level, whose archive is not on the disc | `SkipFrontend="No"`, or keep `Yes` and set `Environment="NRhino"` or `"SRhino"` |

`Environment` takes the display names from the environment table:
`TestLevel`, `Vehicle`, `Character`, `SanFran`, `Desert`, `Colorado`,
`Louisiana`, `Washington`, `NewYork`, `Rhino`, `SRhino`, `NRhino`, `ATVX`,
`MadMax`. Only `NRhino` and `SRhino` have data on the disc.

### Switches worth trying

| Switch | Effect (from the code) |
|---|---|
| `SalesPitch="No"` | shows the **developer** level select (Nevada, Colorado, San Fransico, Test Level) instead of the sales-pitch one. None of those levels exist on the disc, so this is for looking at, not playing. |
| `SkipFrontend` | skip the menus and load `Environment` directly |
| `EnableTweakVars` and the `Tweak*` group switches | the live tweak-variable system (cameras, effects, lighting, sound, animation, wheels, projectiles) |
| `<HUD>` attributes | on-screen debug output: `DrawFPS`, `DrawDebugPanels`, `DrawProfiler`, `TerrainStats`, `DrawSafeArea`, `DrawWorldTime`, `DrawLuaInfo`, `DrawProxyPoolUtilisation`, `VehicleParamGraphs` |
| `<Lines>` attributes | debug line drawing per system: agents, characters, vehicles, splines, triggers, cameras, ... |
| `<Buttons>` | debug button bindings on controller 2 (`PickupVehicle`, `HitVehicle`, `ExplodeVehicle`) |
| `LoadThreaded` | background loading; one error message says it must be `No` for some debug features |

## How this helps the disassembly

- `DrawLuaInfo`, `DrawProfiler` and the debug panels show which systems are
  active while playing, which narrows down what code does what.
- Combined with an emulator's debugger (xemu has a GDB stub), a short play
  session can produce an execution trace: the list of functions that actually
  run during boot, the menus and a race. That separates live code from the
  car-combat leftovers and gives each function context. xemu needs firmware
  files dumped from a real console, which this repository can't provide.

## Running it in xemu

What xemu needs, and where each piece comes from:

| File | Source |
|---|---|
| MCPX boot ROM (512 bytes, `mcpx_1.0.bin`) | dumped from your own console |
| Flash ROM / BIOS (e.g. `xbox-5713.bin`, 256 KB or 1 MB) | dumped from your own console |
| Hard-drive image | the copyright-free blank image published by the xemu project (`xemu-hdd-image`) |
| Disc image | `python3 tools/make_xiso.py /path/to/ddk build/dkra.iso`; for the developer build, replace `default.xbe` in a copy of the folder with `build/default_debug.xbe` first |

xemu checks the boot ROM's size and refuses to start without it; the BIOS's
second-stage loader is encrypted with a key that only the boot ROM holds.

`tools/make_xiso.py` writes a standard XDVDFS image (volume descriptor at
sector 32, one directory table per folder, sector-aligned files); its output
has been read back and compared file by file against the source folder.
