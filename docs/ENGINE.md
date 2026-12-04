# Engine overview

How the executable is put together, as far as the disassembly shows. Function
names are the ones in `asm/` (see `config/symbols.txt` for the evidence behind
each hand-written name). Namespaces are Climax's own engine modules; see
[FORMATS.md](FORMATS.md#engine-namespaces-from-rtti) for the list.

## Start-up

1. `mainCRTStartup` (the XBE entry point) → static initialisers. About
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
   `LoadVehicleHandling`, `LoadProjectileDatabase`, `LoadWeaponFx`,
   `LoadEffectsSetup`, `LoadHUD`, ...
6. `Sound_InitDirectSound` (DirectSound, `Sound\dsstdfx.bin`, a streaming
   thread) and `Input_PollGamepads` (XInput) come up with the app.
7. The whole app runs on a Bass main thread (`cAppBase_Run`): after
   `cAppBase_Load`, `cAppBase_MainLoop` measures the frame time (clamped
   to 1/120–0.1 s), runs `NetUpdate`, then the state machine and app
   updates, until the state stack is empty. `cAppBase_Shutdown` (console log,
   freeing the subsystems) did not run in any of the recorded xemu
   sessions.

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

## One frame

In developer mode the on-screen profiler (`Debug.xml`: `DrawProfiler="Yes"`)
shows every timed scope of a frame, with CPU bars and a GPU row. The scopes
(`Profile_Begin` / `Profile_End`) nest like this:

```
Scene                                   cGameWorldViewport__Draw
  Terrain, Wahoos, Shadows              GameWorldViewport_RenderScene
    Projectable, ProjTarget             Odeon_RenderProjections (shadow casters / receivers)
  World Effects Early
  LandscapeObjectRender
    Vegetables                          Landscape_RenderVegetables
    Static Instances, Dynamic Instances Landscape_RenderInstances
  World Effects Late, World Effects Post
  HUD
UpdateNippleServer                      network debug server (devkit hosts)
Physics Frame Execute                   PhysicsFrameExecute (g_pObjectLists)
  DetectAllCollisions                   PrepareCollisions on each object, then pair tests
  PhysicsExecuteCollisions              ExecuteCollisions, ApplyForces, ResolveContacts
  PhysicsExecuteMoves                   ExecuteMove (cBody::Integrate), PostMove
Game Update                             object lists, AI, missions, effects
PreRender
Vehicles
```

With `EnableTweakVars="Yes"` the environment settings are live-editable
(`RegisterEnvironmentTweaks`): *Fullscreen Filters* (Bloom: thresholds,
scale, blur level; **Bleach Bypass**: per-channel adjust, contrast,
brightness), shadow switches for characters and vehicles, mip-map LOD bias,
landscape LOD distances, `WireframeLandscape`, `SkyDome`, *Time* (update
rate), *Wind* (direction, gustiness, speed range) and the `ChavManager` car
scene (see [UNUSED.md](UNUSED.md)).

`cStateGameWorld::Update` runs `LoadGameWorld` first while the world is
still streaming, then the update scopes above; in xemu the CPU column showed
the scene at roughly three times the frame budget, mostly in shadows and
world effects. Gamepad polling, the sound update, the console and the debug
HUD run between the scopes.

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
[STRUCTS.md](STRUCTS.md)). `cObject` virtuals named so far: `Activate`
(0x0D), `Deactivate` (0x0E) and `Destroy` (0x0F), which set the object state
at `+0x14` (2 active, 0 inactive, 1 destroyed; only active objects take part
in collisions) and switch collision on or off (a vehicle passes them on to
its components), `Init` (0x10, which activates the object),
`GetPosition` (0x11), `HandleMessage` (0x16; message `0x5000000` switches collision on or off), `GetDebugInfo` (0x17), `GetStatusString` (0x18),
`Update` (0x1A, once per frame from `cObjectLists__UpdateAll`), `PreRender`
(0x1B, the "PreRender" scope), `Render` (0x1C: a
frustum test, then the draw; the vehicle's is the "Vehicles" profiler scope)
and `DrawDebug` (0x1D: debug sphere and debug panel).

Characters are built by `CreateObjectCharacter` → `CreateCharacterComponents`
(body, animation, collision skin, renderer) and `CharacterAnimation_CreateIK`
(IK chains: spine, legs, animal legs, rider, rider legs, arms, weapon).

## AI parts

An agent's brain (`Wittgenstein::cBrain`) is built from parts that
`Wittgenstein::cMaker` creates from a numeric type id. The id range selects
the factory:

| Ids | Factory | Types in this build |
|---|---|---|
| 0-9999 | `cMaker::CreateAction` | 2 `UseVehicleDoor`, 3 `FollowerStuckCheck`, 4 `UseVehiclePrimary`, 5 `VehicleUpsideDownCheck` |
| 10000-19999 | `cMaker::CreateBehaviour` | 0 `Idle`, 1 `SimpleVehicle`, 2 `SimpleTail`, 3 `VehicleEvade`, 4 `VehicleRace`, 5 `CharacterRace`, 6 `VehicleRam`, 7 `NavigateToPoint`, 8 `NVidiaChase` |
| 20000-29999 | none | Nothing is created for this range |
| 30000-39999 | `cMaker::CreatePathFinder` | 2 `Follower`, 4 `TargetBased`, 5 `NVidiaFollower` |

The behaviour numbers are the values of the script enum used by
`Agent:SetBehaviour`. Ids 1 and 4 run the same constructor, so
`SimpleVehicle` and `VehicleRace` are one class here. Action ids 0 and 1 and
path-finder ids 0, 1 and 3 are accepted by the switch but create nothing.
Requests can also be queued and are then built on the job thread by
`cMakerJob::Run`.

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
