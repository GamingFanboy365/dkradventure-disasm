# Engine overview

How the executable is put together, as far as the disassembly shows. Function
names are the ones in `asm/` (see `config/symbols.txt` for the evidence behind
each hand-written name). Namespaces are Climax's own engine modules; see
[FORMATS.md](FORMATS.md#engine-namespaces-from-rtti) for the list.

## Start-up

1. `_mainXapiStartup` (XBE entry) → CRT start-up → static initialisers. About
   200 of them register destructors with `atexit`; 117 register front-end
   classes with `Oats_RegisterDynamicClass` (`Class__RegisterClass`), so that
   `.fex` layouts can create objects by class name (`_DYN_CREATE_`).
2. `ParseHostCommandLine` decides the host type (disc, devkit, test kit,
   ProView); on a disc boot `IsCDHost()` is true and many debug paths are
   skipped (see [DEBUG.md](DEBUG.md)).
3. `cAppBase_Load`: debug config (`LoadDebugXml`), console
   (`cConsole`, `RegisterConsoleCommands`), render manager, app resources.
4. `InitFileSystems`: a `HOST` file system (PC link, devkit) and an `ARCHIVE`
   file system over `archive.bin/.imp`; `OpenArchiveIndex` reads the index
   (`ArchiveIndex_SerialiseDirectory/File`), LZSS-compressed files are
   unpacked on load.
5. Shared setup files are read through the `Oats` serialisers:
   `LoadGameXml`, `LoadSampleBanksXml`, `LoadSoundDatabase`,
   `LoadCharacterAnimationFiles`, `LoadCharacterMovementFile`,
   `LoadVehicleHandling`, `LoadProjectileBlueprints`, `LoadWeaponFx`,
   `LoadEffectsSetup`, `LoadHUD`, ...
6. `Sound_InitDirectSound` (DirectSound, `Sound\dsstdfx.bin`, a streaming
   thread) and `Input_PollGamepads` (XInput) come up with the app.

## State machine

`cGameSM` drives a stack of `cGameState` objects (all have `Enter`, `Exit`,
`Activate`, `Deactivate`, `Update`, `HandleMessage`; `GetName` returns
"Not known" for every state). States seen in RTTI:

- Boot and loading: `cStateFirstScreen`, `cStateDiddySplash`,
  `cStateLoadFrontEnd`/`UnloadFrontEnd`, `cStateLoadEnvironment`/
  `UnloadEnvironment`, `cStateLoadGameWorld`/`UnloadGameWorld`,
  `cStateLoadingScreen`.
- Front end (`cStateLayer` = one `.fex` layer): `cStateFrontEnd`,
  `cStateMainMenu`, `cStateSinglePlayerMain`, `cStateMultiplayerMain`,
  `cStateOptions{Main,Audio,Video,Control,Debug}`, `cStateRaceConfigScreen`,
  `cStateTimeOfDayScreen`, `cStateStartPositionScreen`,
  `cStateGarageScreen`, `cStateChangeVehicleScreen`,
  `cStateWeaponDealerScreen` (the last five are car-game leftovers).
- In game: `cStateEnvironment`, `cStateGameWorld`, `cStateDiddyOverlays`,
  `cStatePauseMenuMain`, `cStatePauseMenuDiddyMain`.

## One frame of `cStateGameWorld::Update`

`LoadGameWorld` runs first while the world is still streaming in. Each frame
is then split into profiler scopes (`Profile_Begin` / `Profile_End`):

| Scope | What runs |
|---|---|
| `UpdateNippleServer` | the "Nipple" network debug server (devkit hosts only) |
| (input, sound) | gamepad polling and the sound/music update |
| `Physics Frame Execute` | the physics loop (`Dyne1` bodies, `Smash` collision: `PhysicsExecuteMoves`, `DetectAllCollisions`, `PhysicsExecuteCollisions`) and the viewports' camera update |
| `Game Update` | object lists, AI (`Wittgenstein` behaviours), missions and triggers, effects managers, the mission/environment loader state |
| `PreRender` | per-object pre-render, lighting sequence |

then the world effect manager, the front end/HUD (`Plancake`), the console
(`cConsole__Update`) and the debug HUD, and finally rendering
(`cGameWorldViewport__Draw`: terrain, `Wahoo` streamed objects, `Pingu` and
`B1Model` meshes, particles, post effects such as bloom).

## Objects

Everything placed in the world is a `Coffee::cInstance` (`GetTypeName`
returns e.g. "ObjectProjectile"); gameplay objects derive from `cObject`:

```
cObject
├── cObjectAgent            the controller: player (Local), AI, network (Remote)
└── cObjectPhysical         has a physics body (GetPosition = slot 0x11)
    ├── cObjectDrivable
    │   ├── cObjectCharacter    humans, animals, Diddy Kong (skinned model, IK)
    │   └── cObjectVehicleBase → cObjectVehicle
    ├── cObjectVehicleComponent, cObjectWheel
    ├── cObjectWeapon → (cTurretWeapon)
    ├── cObjectProjectile → Alpha / Opaque
    └── cObjectInventoryItem
```

An agent *controls* a character or vehicle (`GetControlledObject`); riding is
an agent whose character is attached to an animal character (see
[STRUCTS.md](STRUCTS.md)). `cObject` virtuals named so far: `Init` (0x10),
`GetPosition` (0x11), `GetDebugInfo` (0x17), `GetStatusString` (0x18),
`LoadParameters` (0x1A, vehicles).

Characters are built by `CreateObjectCharacter` → `CreateCharacterComponents`
(body, animation, collision skin, renderer) and `CharacterAnimation_CreateIK`
(IK chains: spine, legs, animal legs, rider, rider legs, arms, weapon).

## Scripting

Lua 5.0 (`../libs/Lua/Lua5Core`) with float numbers. Each world has
`Initialise.lua`, `<World>Script.lua` and per-mission scripts;
`RunEnvironmentScriptInit` calls their `initialise()` and `envMissionInit()`.
Engine functions are registered as libraries (`Game`, `HUD`, `Sound`,
`Camera`, `Mission`, `Debug`, `Viewport`, ...) and objects are exposed
through proxy classes (`cAgentProxy`, `cVehicleProxy`, `cTriggerProxy`) whose
methods (`Lua_Agent_Ride`, ...) call the engine methods named after them
(`cObjectAgent__FreezeControls`, ...). Script errors go through
`Lua_ErrorHandler` ("*** LUA SCRIPT ERROR"). The full API is in
[LUA_API.md](LUA_API.md).

## Worlds

A world (`Worlds/<Name>/`) is loaded by `Environment_LoadPhysicalWorld`:
`LoadWorldSettings` (`settings.xml`), the terrain (`.heat` → fields:
`TerrainField_LoadFiles` for `.tqt`/`.tdt`, `TerrainField_LoadMaterials`,
`TerrainField_LoadCollision`), placed objects, `LoadWahoos`, splines
(`LoadSplineFile`), triggers (`LoadTriggersXml`), cameras
(`LoadCamerasXml`), floaters, env boxes and critters
(`LoadWorldManagers`), the lighting sequence and the character pool. File
formats are in [FORMATS.md](FORMATS.md).
