# Known structure layouts

Offsets recovered from the disassembly. Only fields with direct evidence are
listed; each one cites the function that shows it. Sizes are unknown unless
stated.

## Script proxies (`cAgentProxy`, `cVehicleProxy`, `cTriggerProxy`)

What a Lua script holds when it has `Player`, an agent or a vehicle.

| Offset | Type | Meaning | Evidence |
|---|---|---|---|
| `+0x68` | `cObjectAgent*` | the agent (controller) behind this proxy | `Lua_Agent_Ride`, `Lua_Agent_SwapCharacter` |
| `+0x6C` | `cObjectCharacter*` | the character body | `Lua_Agent_Ride` |

## `cObject` (base of everything in the world)

| Offset | Type | Meaning | Evidence |
|---|---|---|---|
| `+0x00` | vtable | | |
| `+0x48` | `cObjectAgent*` | the agent controlling this object | `cObjectAgent__SetControlledObject` |

Virtual slots `0B`/`0C` are `GetControlledObject` (const and non-const).
Every object class returns `this`; `cObjectAgent` returns `+0x140`.

## `cObjectAgent` (player, AI and network controllers)

Subclasses: `cObjectAgentLocal`, `cObjectAgentRemote`, `cObjectAgentAI`.

| Offset | Type | Meaning | Evidence |
|---|---|---|---|
| `+0x13C` | pointer | returned by virtual slots `07`/`08`; meaning not yet known | `cObjectAgent__ctor` clears it |
| `+0x140` | `cObject*` | the object this agent controls | `cObjectAgent__SetControlledObject` |
| `+0x168` | `cObjectAgent*` | (on an animal's agent) the agent riding it | `Lua_Agent_Ride` |
| `+0x174` | int | set to 1 when the animal gets a rider | `Lua_Agent_Ride` |

## `cObjectCharacter` (bodies: Diddy, rhino, bison, ...)

Derives from `cObjectDrivable`, which is why animals can be ridden.

| Offset | Type | Meaning | Evidence |
|---|---|---|---|
| `+0x230` | `cObjectCharacter*` | (on a mount) its rider | `Lua_Agent_Ride` |
| `+0x234` | `cObjectCharacter*` | (on a rider) its mount | `Lua_Agent_Ride` |

## `cGameWorldViewport`

| Offset | Type | Meaning | Evidence |
|---|---|---|---|
| `+0xF4` | `cObjectAgent*` | agent the viewport follows | `cGameWorldViewport__SetAgent` |
| `+0xF8` | pointer | camera / camera manager, re-targeted on change | `cGameWorldViewport__SetAgent` |

`Agent:SwapCharacter` swaps two proxies' bodies, re-links both agents with
`SetControlledObject`, then calls `SetAgent` on every game viewport so the
camera follows the new body.

## `cGameState` (game and front-end state machine)

30 states derive from `cGameState`; menu screens also derive from
`cStateLayer`, which owns one front-end UI layer.

| Slot | Method | Evidence |
|---|---|---|
| `00` | scalar deleting destructor | |
| `01` | returns `"Not known"` (debug name?), never overridden | |
| `02` | `Enter` | `cStateLoadGameWorld` loads the level here; layers look up their UI layer |
| `03` | `Exit` | every override frees memory |
| `04` | `Activate` | layers show their UI layer *(moderate confidence)* |
| `05` | `Deactivate` | layers hide their UI layer *(moderate confidence)* |
| `06` | `Update` | `cStateGameWorld`'s per-frame physics and network update |
| `07` | `HandleMessage` | menu states switch on the message type and button IDs |

| `cStateLayer` offset | Meaning |
|---|---|
| `+0x0C` | the UI layer, looked up in `Enter` |
| `+0x10` | layer name (`cString`) |

## Player profile (`g_pPlayerProfile`)

| Offset | Type | Meaning | Evidence |
|---|---|---|---|
| `+0x434` .. `+0x438` | | copied together with the environment in race-config copies | `func_000BCD..`, `func_000D12..` |
| `+0x43C` | int | environment ID (see the table in UNUSED.md) | `cPlayerProfile__SetEnvironment` |
| `+0x440` | `const char*` | environment display name | `cPlayerProfile__SetEnvironment` |

## Debug configuration (`g_pDebugConfig`, 0x64 bytes)

Filled from `Debug.xml` only on non-disc boots (`LoadDebugXml`).
Defaults come from `cDebugConfig_ctor`.

| Offset | Type | Key | Default |
|---|---|---|---|
| `+0x00` | bool | `TryArchiveFirst` | 1 |
| `+0x01` | bool | `EnableTweakVars` | 0 |
| `+0x0A` | bool | `SkipFrontend` | 0 |
| `+0x0E` | bool | `SalesPitch` | 1 |
| `+0x38` | int | `Environment` (environment ID) | 4 (Desert) |
| `+0x3C` | `cString` | `TweakableVehicle` | |
| `+0x48`.. `+0x4B` | bool | `TweakLighting`, `TweakCameras`, `TweakSound`, `TweakAnimation` | 0 |

## `cString` (engine string, 12 bytes)

| Offset | Type | Meaning |
|---|---|---|
| `+0x00` | `char*` | characters |
| `+0x04` | int | length, or -1 if not measured yet |
| `+0x08` | flags | bit 0: owns the buffer (freed by `cString__dtor`) |

## Resource pools (`cResourcePool_*`, 0x34 bytes)

`CreateVehicleResourcePools` and `CreateWeaponObjectList` make one pool per
object type. The class is a template, so every type has its own copy of each
method.

| Global | Label | Element | Size |
|---|---|---|---|
| `g_pVehiclePool` | `ObjVehicles` | `cObjectVehicle` | 0x768 |
| `g_pWheelPool` | `ObjWheels` | `cObjectWheel` | 0x4E0 (36 slots) |
| `g_pTurretPool` | `Turrets` | `cTurretWeapon` | 0x614 |
| `g_pObjectCompPool` | `ObjComps` | `cObjectVehicleComponent` | 0x578 (110 slots) |
| `g_pRenderCompPool` | `RenComps` | render component | 0x1B8 (36 slots) |
| (in `cWeaponManager`) | | `cObjectWeapon` | 0x570 |

| Offset | Field |
|---|---|
| 0x00 | Capacity |
| 0x04 | Element array |
| 0x08 | One "used" byte per slot |
| 0x0C | Reserve: `Allocate` fails once the free count is not above this |
| 0x10 | Free count |
| 0x14 | Index of the slot handed out last |
| 0x18 | Cursor of the per-frame purge (cycles 0..3) |
| 0x1C | Init callback, run on allocation |
| 0x20 | Release callback |
| 0x24 | Age callback: returns how long the element has been out of use |
| 0x2C | Label |
| 0x30 | Low-water mark of the free count |

Elements are never freed explicitly. `PurgeStale` runs every frame for
weapons, wheels and components and, when the pool is nearly full, releases
slots whose age is past a limit that shrinks as the pool fills.
`EnsureFree(count, maxAge)` does the same on demand before a vehicle spawns.

## Class sizes

Subsystem objects are created inside memory-profiler scopes (`cMemProfiler__Push("cFoo")`,
`operator_new(size)`, constructor, `cMemProfiler__Pop`), which gives `sizeof` for each.
The full list, including non-class labels, is generated as `asm/class_sizes.csv`.

| Class | Size | Constructor |
|---|---|---|
| `Decal::cDecalManager` | 0x14 | `Decal__cDecalManager__ctor` |
| `Lego::cComplexObjectManager` | 0xc | `Lego__cComplexObjectManager__ctor` |
| `MetallicaFX::cCritterManager` | 0x30 | `MetallicaFX__cCritterManager__ctor` |
| `MetallicaFX::cSkidmarkManager` | 0x28 | `MetallicaFX__cSkidmarkManager__ctor` |
| `MetallicaFX::cSmokeStackViewManager` | 0x7884 | `MetallicaFX__cSmokeStackViewManager__ctor` |
| `MetallicaFX::cTrailManager` | 0x54 | `MetallicaFX__cTrailManager__ctor` |
| `Pingu::cPinguRenderer` | 0xb4 | `Pingu__cPinguRenderer__ctor` |
| `Wahoo::cWahooRenderer` | 0xdc | `Wahoo__cWahooRenderer__ctor` |
| `Wittgenstein::cDrivableAreas` | 0x4 | `Wittgenstein__cDrivableAreas__ctor` |
| `Wittgenstein::cMaker` | 0x58 | `Wittgenstein__cMaker__ctor` |
| `Wittgenstein::cTrackNet` | 0x14 | `Wittgenstein__cTrackNet__ctor` |
| `cAppResources` | 0x30 | `cAppResources__ctor` |
| `cCameraNodeManager` | 0x8 | `cCameraNodeManager__ctor` |
| `cCharacterAnimation` | 0x28 | `cCharacterAnimation__ctor` |
| `cCharacterCollSkin` | 0x214 | `cCharacterCollSkin__ctor` |
| `cCharacterDatabase` | 0x788 | `cCharacterDatabase__ctor` |
| `cChavManager` | 0x44 | `cChavManager__ctor` |
| `cDeviceManager` | 0x1b0 | `cDeviceManager__ctor` |
| `cEnvironment` | 0xd8 | `cEnvironment__ctor` |
| `cEnvironmentDatabase` | 0x58 | `cEnvironmentDatabase__ctor` |
| `cFloaterManager` | 0x44 | `cFloaterManager__ctor` |
| `cFontManager` | 0x10 | `cFontManager__ctor` |
| `cFontRenderer` | 0x7c | `cFontRenderer__ctor` |
| `cGameWorldResources` | 0xc | `InitEnvironmentArchive` |
| `cLandscape` | 0x98 | `cLandscape__ctor` |
| `cLightingSequencer` | 0x288 | `cLightingSequencer__ctor` |
| `cMessageHandler` | 0x1 | `cMessageHandler__ctor` |
| `cMissionManager` | 0x70 | `cMissionManager__ctor` |
| `cMissionResources` | 0x10c | `cMissionResources__ctor` |
| `cMouseTrap` | 0x98 | `cMouseTrap__ctor` |
| `cNetInterface` | 0x28 | `cNetInterface__ctor` |
| `cPhysicsLoop` | 0x20 | `cPhysicsLoop__ctor` |
| `cPointsOfInterest` | 0x18 | `cPointsOfInterest__ctor` |
| `cRenderCharacter` | 0x14 | `cRenderCharacter__ctor` |
| `cSky` | 0x28 | `cSky__ctor` |
| `cSkyDome` | 0xa0 | `cSkyDome__ctor` |
| `cSmokeStackConfig` | 0x278 | `cSmokeStackConfig__ctor` |
| `cSpriteRenderer` | 0x60 | `Goblin__cSpriteRenderer__ctor` |
| `cTerrainRenderer` | 0xa8 | `cTerrainRenderer__ctor` |
| `cTriggerManager` | 0x14 | `cTriggerManager__ctor` |
| `cVeggieRenderer` | 0x54 | `cVeggieRenderer__ctor` |
| `cVehicleManager` | 0x7c | `cVehicleManager__ctor` |
| `cWahooManager` | 0x24 | `cWahooManager__ctor` |
| `cWindManager` | 0x30 | `cWindManager__ctor` |
| `cWorldEffectManager` | 0x54 | `cWorldEffectManager__ctor` |
| `cWorldMarkerManager` | 0x28c | `cWorldMarkerManager__ctor` |

## Input codes

Bindings (for example the debug free camera's, returned by
`GetFreeCameraBindings`) are 32-bit codes:

| Code | Meaning |
|---|---|
| `0x40000000 \| 1 << (16 + n)` | analogue button *n* of `XINPUT_GAMEPAD.bAnalogButtons`: 0 A, 1 B, 2 X, 3 Y, 4 Black, 5 White, 6 left trigger, 7 right trigger |
| `0x80000000 \| bits` | digital buttons, `XINPUT_GAMEPAD.wButtons` bits (`0x04` d-pad left, `0x20` Back, ...) |
| `0x80000400`, `0x80000800` | digital codes above the eight XInput button bits; engine-defined (still unknown) |

`Input_PollGamepads` reads every port with `XInputGetState` (opening and
closing devices as `XGetDeviceChanges` reports them), and
`Input_ApplyStickDeadzone` applies a radial dead zone to each thumbstick.
