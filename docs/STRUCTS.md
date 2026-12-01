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

## Game setup (`g_pGameSetup`)

| Offset | Type | Meaning | Evidence |
|---|---|---|---|
| `+0x434` .. `+0x438` | | copied together with the environment in race-config copies | `func_000BCD..`, `func_000D12..` |
| `+0x43C` | int | environment ID (see the table in UNUSED.md) | `cGameSetup_SetEnvironment` |
| `+0x440` | `const char*` | environment display name | `cGameSetup_SetEnvironment` |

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
