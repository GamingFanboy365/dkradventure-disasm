# Developer mode

> **Verified in xemu:** with `--devkit` and a cleaned `Debug.xml` set to
> `SkipFrontend="Yes"` and `Environment="SRhino"`, the game skips the menus
> and boots straight into the **SRhino** world (otherwise unreachable), with
> an FPS counter, a radar minimap and the player's world position on screen.

The demo still contains Climax's developer switches, but a normal disc boot
never reads them (see [UNUSED.md](UNUSED.md#how-the-boot-settings-are-chosen-resolved)).
`tools/patch_debug.py` makes a copy of the executable that does.

> Individual switches beyond those above have not all been tried yet; their
> descriptions come from reading the code.

## Making the patched executable

```bash
python3 tools/patch_debug.py baserom/default.xbe --devkit \
    --debug-xml /path/to/ddk/Debug.xml \
    --set SkipFrontend=Yes --set Environment=SRhino \
    -o build/devkit/default.xbe          # also writes build/devkit/Debug.xml
```

`make debug-xbe DEVKIT=1 DDK=/path/to/ddk` does the same with the default
settings (add `DEBUGSET="--set SkipFrontend=Yes --set Environment=SRhino"`).

**The `Debug.xml` on the disc must be cleaned.** It is padded to 2,048 bytes
with junk after `</Root>`, and the game's XML reader then rejects the whole
file, silently falling back to the defaults. `--debug-xml` writes a copy that
ends at `</Root>` and sets `TryArchiveFirst="Yes"`.

Copy it into the game folder in place of `default.xbe` (keep a backup of
the original), next to the existing `Debug.xml`. It runs where the original
runs: the executable is signed with development keys, so that's an emulator
such as xemu, or a modified console.

| Patch | What it changes |
|---|---|
| `read-debug-xml` (always) | `LoadDebugXml` no longer skips on disc boots, so `Debug.xml` is applied |
| `devkit` (`make debug-xbe DEVKIT=1`) | the game believes it is on a development kit; this also enables debug panels and the "Nipple" network debug server, which may wait for a PC tool to connect. *Experimental.* |
| `level-select` (`--level-select`) | the main menu's Single Player button opens the hidden level select (`cStateSinglePlayerMain`) instead of starting NRhino. **Verified in xemu**: with the disc's own files it shows *Rhino, Nintendo, Sony, ATVX, Mad Max*, and *Sony* loads SRhino from the menu; with `SalesPitch="No"` it shows *Nevada, Colorado, San Fransico, Test Level* instead. Levels whose archive is not on the disc hang on "Loading". |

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
| `SalesPitch="No"` | shows the **developer** level select (Nevada, Colorado, San Fransico, Test Level) instead of the sales-pitch one. None of those levels exist on the disc, so this is for looking at, not playing. It also turns on the car-combat HUD (weapons, vehicle health and armour) and loads a different set of vehicle models (see [UNUSED.md](UNUSED.md#vehicles-archiveimpvehicles)). |
| `SkipFrontend` | skip the menus and load `Environment` directly |
| `EnableTweakVars` and the `Tweak*` group switches | the live tweak-variable system (cameras, effects, lighting, sound, animation, wheels, projectiles) |
| `<HUD>` attributes | on-screen debug output: `DrawFPS`, `DrawDebugPanels`, `DrawProfiler`, `TerrainStats`, `DrawSafeArea`, `DrawWorldTime`, `DrawLuaInfo`, `DrawProxyPoolUtilisation`, `VehicleParamGraphs` |
| `<Lines>` attributes | debug line drawing per system: agents, characters, vehicles, splines, triggers, cameras, ... |
| `<Buttons>` | six debug hotkeys, each bound to one of 26 actions (see [Debug hotkeys](#debug-hotkeys)) |
| `LoadThreaded` | background loading; one error message says it must be `No` for some debug features |

### Debug hotkeys

`<Buttons>` has six slots, named after the controller input and the PC
function key they stand for: `Pad1LStick_F1`, `Pad1RStick_F2` (clicking the
sticks on controller 1), `Pad2LStick_F3`, `Pad2RStick_F4`, `Pad2Select_F5`
and `Pad2Start_F6` (controller 2). Each takes an action name from the table
at `0x31B6C8` (`g_DebugActionNames`); `cDebugConfig__CheckAction` tests the
bound input. Most actions are handled in the per-frame world update
(`LoadGameWorld`):

| Action | Handler |
|---|---|
| `ReloadVehicleBPs` | `cVehicleManager__LoadBlueprints`, then the wheel bones again |
| `LoosenAllComponents` | `cObjectVehicle__LoosenAllComponents` |
| `RepairArmourCycle` | `cObjectVehicle__SetArmourLevel` |
| `Screenshot` | `SaveScreenshot` (in `cStateGameWorld::Update`) |
| `DumpProfile`, `ResetProfile`, `ToggleProfile` | `Profiler_DumpToFile`, `Profiler_Reset` |
| `DumpMemoryLog` | writes the memory log; opens the console with "You must set LoadThreaded to No in Debug.xml" if loading is threaded |
| `DumpHeapBlocks` | the allocator's block dump |
| `CharacterSloMo` | in the character's update |
| `ReloadCameras` | in the camera manager |
| `ReloadWeapons`, `ReloadMaterials` | `LoadWeapons`, `cMaterialDatabase__Reload` |
| `CycleTerrainMap` | in the terrain-stats debug HUD |
| `CharacterMovement`, `CharacterAnimation`, `CharacterSubAnimation` | reload the character setup files |
| `SaveVehicleHandling`, `SaveSmokeStacks`, `SaveEffects` | write the tuned values back out |
| `ExplodeVehicle`, `HitVehicle`, `PickUpVehicle` | damage or pick up a vehicle; `PickUpVehicle` also switches to the `Free_World` camera |
| `FailMission`, `CompleteMission` | end the current mission |
| `DumpObjectManager` | `cObjectLists__Dump` |

The reload and save actions only make sense with a PC host (`IsCDHost()`
false), where the files can change while the game runs.

### Live vehicle tuning

When the game is **not** booted from disc (`IsCDHost()` false: devkit or PC
host), every vehicle re-checks its handling parameters every 100 frames in
`cObjectVehicle::Update`: it sums the 3,504-byte parameter block and, if the
sum changed since the last check, prints `Loading parameters...` and
re-applies the handling (`cObjectVehicle__ApplyHandling`). Together with the
tweak-variable system this let the designers tune handling while driving.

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

## Tested in xemu

With xemu 0.8.139, the MCPX 1.0 boot ROM, a **debug** 4627 BIOS, 128 MiB and
a disc image from `tools/make_xiso.py`, the **unmodified** game boots: the
Climax main menu (Single Player / Multiplayer / Options / Exit Game), then
the in-game title screen and Diddy riding the rhino through the desert, with
the Climax and Diddy Kong Racing logos overlaid (`cStateDiddyOverlays`).
This matches the disc-boot behaviour worked out from the code (front end
shown, `Debug.xml` ignored).

xemu notes for this setup: bind the keyboard to controller port 1
(`[input.bindings] port1_driver = 'usb-xbox-gamepad'`, `port1 = 'keyboard'`);
`A` is the A button and Return is Start. Pass the BIOS with `-bios <file>`
on the command line; `-s` starts the GDB stub on port 1234.

## Retail patch (`tools/make_retail.py`)

The executable is encoded and signed for development kits: its entry point
and kernel-import table address are XOR-encoded with the debug keys, so a
retail kernel would decode them into garbage addresses.
`make_retail.py` re-encodes both with the retail keys (optionally together
with the read-`Debug.xml` patch) and writes a `.bps` patch of about 100
bytes, which can be shared without any game data. The game imports no
debug-only kernel functions.

It cannot re-sign the file, so it still needs a kernel that skips the
signature check (a modified console or BIOS). **Status: unverified.** With
a stock retail 4627 BIOS in xemu the kernel halts before starting the game
(`cli; hlt` at `0x800151EE`), as expected for an unsigned executable on a
stock kernel. Confirming the patch needs a signature-patched BIOS.

## Coverage: which code actually runs

```bash
xemu ... -bios <debug BIOS> -d in_asm -D inasm.log   # play for a while
python3 tools/coverage.py inasm.log                  # -> config/coverage.txt
make progress                                        # adds the "Code that runs" row
```

QEMU's `in_asm` log records every block of guest code the first time it is
translated, without pausing the CPU, so it gives complete coverage of what
ran at practically full speed. `tools/coverage.py` maps the blocks onto
`asm/functions.csv`; several logs can be merged.

Approaches that did **not** work, so nobody retries them:

- one-shot breakpoints on every function through the GDB stub: QEMU checks
  each translated instruction against the whole breakpoint list and flushes
  its translation cache on every change, so ~29,000 breakpoints make the game
  crawl (one function hit per ~50 s);
- sampling EIP and the stack by pausing the CPU several times a second:
  the pauses disturb the guest's timing and the game stalls in the kernel.

First session (boot, main menu, Single Player, title screen, about a minute
of riding the rhino): **5,115 of 28,863 functions executed**, 4,367 of them
in the game's own code. A second session went through the options screens and
the pause menu. A third ran the developer build straight into SRhino with
every `Debug.xml` overlay, debug-line and tweak switch set to `Yes` (profiler,
terrain stats, Lua info, safe area, ...), plus the pause menu: the merged
`config/coverage.txt` now lists **5,643 functions** (counted against the
current function list; earlier counts included function starts that were
really constants such as `0x20000` landing inside other instructions).

xemu rewrites `xemu.toml` when it exits; keep a known-good copy and restore
it before each launch, or settings such as `mem_limit = '128'` (needed by the
debug BIOS) can silently disappear.
