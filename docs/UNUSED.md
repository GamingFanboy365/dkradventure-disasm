# Unused and leftover content

This demo is unusual. It was built quickly on top of the engine and data of
another Climax project, so most of what's on the disc has nothing to do with
Diddy Kong. Below is everything found so far that the demo never uses, or only
uses through debug options.

"Unused" here means no reference was found in the demo's Lua scripts, world
XML, or the XBE's string table. Entries marked *(unverified)* are still
suspected; tracing the code paths in the disassembly should settle them.

Use `tools/archive.py` to look at any of these files yourself (see
[FORMATS.md](FORMATS.md)).

---

## 1. Leftovers from a vehicular-combat game ("Damage Inc.")

The engine is codenamed **Metallica**, and the archive is full of assets for
a car-combat game. Several names point to it: the music files
`damageincintro.wma`, `dinc.wma` and `dinc_int.wma` ("Damage Inc."); the fonts
`DamageMed` and `DamageSmall`; the `MetallicaFX` effect classes; and the
characters below. The most likely explanation is that this is the cancelled
Metallica-licensed vehicular combat game Climax was working on at the same
time, and that the Diddy demo was built inside its codebase.

### Vehicles (`archive.imp:/Vehicles/`)
All have complete models, damage stages and setup data. None can be driven in
the demo:

`Armtruck`, `ATVXT`, `Beetle`, `Buggy`, `BuggyXT`, `Compact`, `DirtBikeXT`,
`Hearse`, `Humvee`, `HumveeXT`, `Monster` (monster truck), `Mustang`,
`Pickup`, `Ricer`, `Rig` (semi truck), `SUV`, `Van`, plus `Debris` and
`Generic` part sets.

These are not just files on the disc: running the demo in xemu shows
`LoadVehicleModels` and `ParseVehicleList` executing during level load, so
the car-combat vehicles are loaded into memory even though nothing in the
demo ever uses them (see [DEBUG.md](DEBUG.md#coverage-which-code-actually-runs)).
Which models `LoadVehicleModels` loads depends on the `SalesPitch` switch
(on by default) and the level:

| Setting | Models loaded |
|---|---|
| `SalesPitch` on, SRhino ("Sony") | `Mustang` |
| `SalesPitch` on, any other level | `HumveeXT`, `DirtBikeXT`, `BuggyXT`, `ATVXT` |
| `SalesPitch` off | `Mustang`, `Beetle`, `Ricer`, `Monster`, `Rig`, `Buggy`, `Hearse` |

The other vehicles on the disc (`Armtruck`, `Compact`, `Humvee`, `Pickup`,
`SUV`, `Van`) are never loaded by this function.

`VehicleLists.xml` gives each vehicle armour levels (0–4) and per-level
swappable body parts (doors, wings, bonnet, ...) that get knocked off as it
takes damage. `HaloBlueprints.xml` and `MuzzleFlash.xml` set up headlight
halos and vehicle-mounted guns.

The vehicle `Type` in `VehicleLists.xml` comes from a 13-entry table
(`g_cEnumTable_0031FA18`): `Bike`, `Trike`, `Quad`, `Car`, `Truck`, `Rig`,
`Trailer`, `Hovercraft`, `Airboat`, `Tank`, `ArmCar`, `Halftrack`, `Flier`.
Only some of these have models on the disc; hovercraft, airboat, tank,
half-track and flier are names only.

The code still special-cases individual car-game vehicles by name
(`VehicleIs_*`, 0x44900–0x44E00): the driving IK and the driving animation
state check for `Monster`, `DirtBikeXT`, `ATVXT` and `BuggyXT` (a separate
check for `Rig` exists as well), and the camera moves
differently behind a `Van` or `Pickup`. Checks for `Mustang` and `HumveeXT`
also exist but nothing calls them.
One more check sits in the vehicle's per-frame bone posing
(`cObjectVehicle__RotateWheelBone`): for the **`BuggyXT`** the two rear
wheels (2 and 3) are turned about the X axis, with the angle negated,
instead of about Z like every other wheel, a fix for that one model's
bone orientation.
The scripted character-animation state also names a car: one of its
handlers (`cCharacterAnimStateScripted` slot 9) looks up the **`Mustang`**'s
driving IK setup by name (`IKManager_FindVehicleSetup("Mustang")`) and applies
it, without checking which vehicle the character is in.

### Weapons (`archive.imp:/Weapons/`)
50 weapon models (`.pingu`) plus blueprint and FX XML, all unused:

- Hand weapons: AK-47, AUG, Desert Eagle, generic handgun, MP5, Uzi, sawn-off,
  shotgun, M60, grenade, molotov, C4, flamethrower, rocket launcher
- Vehicle mounts: M2HB machine gun, light machine gun, minigun (base + barrel,
  plus `NV`-prefixed variants), missile launchers and boxes, mortar, mini
  howitzer, mines, autogun turret
- Placeholder "temp" weapons: `tempcannon`, `tempflamer`, `tempheavymachgun`,
  `templightmachgun`, `tempmissilelaunch`, `tempmortor`, `temprocketcar`
- `turretbase_test` / `turretmplate_test`
- `Copy of WeaponBlueprints.xml`: an accidentally shipped Windows Explorer
  "Copy of" duplicate of the weapon definitions.

`WeaponBlueprints.xml` defines 17 weapons. `LoadWeapons` parses it on every
level load (`ParseWeaponBlueprint`), but nothing in either level hands a
weapon out. The flags decide where a weapon can go: on foot, on a vehicle
hard point, on a turret, one-handed, or out of the window in a drive-by.

| Weapon | Model | Ammo | Use | Launch | Clip |
|---|---|---|---|---|---|
| `Handgun` | `handgun` | `Handgun45mm` | on foot, one-handed, drive-by | DirectFire | 12 |
| `Shotgun` | `shotgun` | `ShotgunLeadShot` | on foot | DirectFire | 7 |
| `AK47` | `AK47_2mag` | `AK479mm` | on foot | DirectFire | 60 |
| `HeavyMachineGun` ("Heavy Machine Gun") | `M2HBmachinegun` | `HeavyMachinGun50mm` | hard point | DirectFire | 100 |
| `MiniGun` | `miniGUNbase` + spinning `miniGUNbarrel` | `MiniGun50mm` | hard point | DirectFire | 200 |
| `LightMachineGun` | `lightmachinegun` | `LightMachineGun9mm` | hard point | DirectFire | 100 |
| `MissileLauncher` | `missilebase` + `missilebox` | `Missile` | hard point | DirectFire | 8 |
| `MineLauncher` | `minebase` | `Mine` | hard point | Dropped | 8 |
| `Mortar` | `mortar` | `MortarShell` | on foot | HighArc | 15 |
| `RocketLauncher` | `rocketlauncher` | `Missile` | on foot, hard point, turret | DirectFire | 8 |
| `tempMortar`, `tempCarRLauncher`, `tempCannon`, `tempFlamer`, `tempHeavyMachineGun`, `tempLightMachineGun`, `tempMissileLauncher` | the `temp*` models | mostly `Missile` | hard point (all but `tempMortar`), on foot (all but `tempLightMachineGun`) | DirectFire (`tempMortar`: HighArc) | 8 to 100 |

`RocketLauncher` and four of the placeholders have HUD icon 200, far past the
icons the other weapons use (0 to 3). `tempCannon` and `tempFlamer` fire
missiles; the placeholders look like stand-ins for testing mounts.

The "Copy of" file is an **older version**: it has no `temp*` weapons, gives
the mine launcher a moving part (`mine_barrel.pingu`), and starts with a
`PeaShooter` (`standardgun.pingu`, ammo `PeaShooter9mm`, clip size -1, i.e.
unlimited) that can't be used on foot, on a hard point or on a turret.

**Models that no blueprint uses.** Of the 50 models, 27 appear in neither
blueprint file nor in `ProjectileBlueprints.xml` (which uses `missile` and
`mine`). All but two are not named anywhere in the executable either; the
exceptions are `mount` and `collar`, see the turret note below:

- hand weapons: `aug`, `deserteagle`, `mp5`, `uzi`, `sawnoff`, `m60`,
  `flamethrower`, `missilelauncher`;
- thrown weapons: `grenade`, `molotov`, `c4`;
- the `NV` variants (`NVlightmachinegun`, `NVminiGUNbase`, `NVminiGUNbarrel`,
  `NVmissilebase`, `NVmissilebox`) and `missilebase-1`;
- other mounts: `autogunbase` + `autogunbarrel`, `minihowizt_base` +
  `minihowizt_barrel`, `mount`, `collar`, `caw`;
- `bullet`, `turretbase_test`, `turretmplate_test`.

**Turret models.** `cTurretBlueprint::LoadModels` loads `Weapons/Collar.pingu`
and `Weapons/Mount.pingu`, but stores both in the same field (+0x84), so the
mount replaces the collar. The loader runs on every level load (once per
turret blueprint, under the `Turrets` memory label), so the collar is loaded
each time and then lost.

The weapon inventory code has a helper for cycling to the next on-foot weapon,
which the character's weapon switch uses. Two variants for hard-point
weapons (one skipping `Dropped` weapons such as the mine launcher) are never
called.

### Pick-up items (`archive.imp:/Items/`)
`Binoculars`, `Medikit` (`HealthPack`) and `Wrench` (repair), each with a
model and collision.

### Human characters (`archive.imp:/Characters/newCharacters/`)
`beckett`, `boctor`, `cyclops`, `drfeelgood`, `guard`, `horsemen`, `madam`,
`sandman`, a `Mechanic`, and four biker colour variants (`BikerBlue`/`Green`/
`Grey`/`Orange`, each in two naming styles). Several names match Metallica
song titles ("The Four Horsemen", "Enter Sandman", ...).

Each level's `CharacterPool.xml` still reserves **three `Beckett` characters**
and allocates zero of the others. The same file also lists `nVidiaCyclops`
and `nVidiaBeckett` skeletons, which suggests Nvidia-branded demo versions of
those models.

`Setup/Characters.xml` also lists **Dan** (the test skeleton with its own
test animations), a **Mechanic** and **ATVBloke** (the ATV rider), but none of
the three has a model on the disc.

### Animations (`archive.imp:/Animations/`)
All 227 clips decode (see [FORMATS.md](FORMATS.md#animations-bac-bac-205)).
Matching each clip's first-frame bone offsets against the skeletons' rest
poses shows who they were made for:

- `GogglesAnims` (38 clips, 26 bones): getting into and out of a car through
  either door, bailing out, being run over, and idle/walk/run sets for
  handgun, shotgun and AK. No skeleton on the disc has these proportions
  (Diddy Kong's also has 26 bones but is off by 0.4 units), so they belong to
  a character that was removed, probably the "Goggles" of the folder name.
- `newAnims` (158 clips, 31 bones): the same moveset redone for the shared
  `Male` skeleton (82 clips match its rest pose exactly, the rest within
  0.001). Every human character can play them, though the demo has no
  combat or vehicles to use them. Their bone-remap tables say the exporter's
  scene had 67 bones.
- `TestAnims`: `dan_idle01/02`, `dan_run01`, `dan_walk01` and
  `dan_spotturn01` have 27 bones, matching only `Dan.skel` (no `.bas` or
  model on the disc). `lean_back`, `lean_left` and `testanim` have 31 bones
  but do **not** fit `Male` (0.55 units off); their bones 0-3 form a straight
  vertical chain, the torso layout of `ATVbloke.skel`, so they are most likely
  the ATV rider leaning (moderate confidence, as that skeleton has no `.bas`).
- `ATVbloke.skel`: a rider skeleton for the ATV, in an older skeleton format
  (`skel_version 1.00`: left/right `mirror` pairs instead of `parent` lines).
- Three clips carry a **scale** track, a feature nothing else uses:
  `BisonAnims/gallop`, `newAnims/idle_get_shot_pistol` and
  `newAnims/mean_walk_run_ak_recoil` (body squash on a hit or a hoof
  impact).

**Clips no setup file plays.** The game finds clips only through
`Setup/CharacterAnimation.xml` and `CharacterSubAnimation.xml` (an
`ANIM_*` slot per character with a `FileName`); the executable names no
clip. Together they reference 81 files. The other 146 are never loaded:

| Folder | Unreferenced | Notes |
|---|---|---|
| `GogglesAnims` | all 38 | no character section uses the folder |
| `TestAnims` | all 8 | |
| `newAnims` | 97 of 158 | the `Male` section fills its 64 slots from 53 clips (`mean_walk` alone fills five strafe slots). Unused: the directional pistol sets (`walk_`/`run_pistol_{forward,backward,left,right}_{aim,fire,ready,reload}`, the one-handed `_get_hit_left`/`_right` and `_reload` variants), the AK and shotgun walk/run/recoil sets, `walk_normal_*`/`run_normal_*` strafes, three deaths (`death_explosion_up`, `death_front_multiple_hits`, `death_front_shotgun`) and seven **run-over** reactions (`runover_front_over_bonnet`, `_under_roll`, `_left_spin`, ...; only the plain `runover` is used) |
| `SquawAnims` | `old idle`, `run` | the Squaw has a **run** clip, but its section has only the four slots the other animals use (walk, trot, gallop, idle) |
| `BisonAnims` | `old idle` | |

The clips that *are* referenced still describe the car game: the `Male`
slots include getting into a Mustang, Humvee, big rig, monster truck and
dune buggy, onto an ATV and a dirt bike, bailing out, and RPG aiming.

### Music (`archive.imp:/Sound/Music/`)
| File | Notes |
|---|---|
| `damageincintro.wma` | Intro track. Same length as `dinc_int.wma`; only 11 bytes in the WMA header differ |
| `dinc.wma` | Main "Damage Inc." track |
| `dinc_int.wma` | Duplicate of the intro |
| `music.wma` | The track that `Setup/SoundDatabase.xml` names as the default music section |

These four exist only inside `archive.imp`, not as loose files on the disc.

### Sound effects (`Sound/*.xwb`)
The three wave banks hold 117 sounds (decoded with `tools/assets.py audio`;
names from `Setup/Samplebanks.xml`, see
[FORMATS.md](FORMATS.md#wave-banks-xwb)). The **Vehicle** bank is almost all
Damage Inc. material: car engines (`Mustang`, `Rig`, `Monster`, `Beetle`,
`Van`, `Humvee`, `DirtBike`, `Buggy`), turbo whine, air brakes, tyre surfaces,
collisions, gunfire, rockets, ricochets and explosions.

Never referenced by `Setup/SoundDatabase.xml`, the only place that turns
bank entries into game sounds:

| Bank | Sounds |
|---|---|
| Vehicle | `Boarding01`, `MedColl01`, `MedColl02`, `FootStep02`, `DoorClose01`, `DoorOpen01`, `MachineGun02`, `Misrld1` (missile reload), `Hmgun` |
| Character | `BisonCall01`-`05`: five bison calls, while every other animal sound (`BeastFoot`, `BeastGrunt`, `BeastSnort`, `BeastBreath`) is wired to the ridden animal |
| Env | `Wind01`, stored **twice** (identical data, the build list names it twice). The ambient settings point at `Sound\Environments\envsb`, a sound bank that is not on the disc, instead of this wave bank |

`FootStep02` is probably unused by accident: the database plays `Footstep01`
with a sample count, and the second file's name differs in case.

The Diddy Kong voice clips are all used: `jump_voice1`-`5` (jumping),
`ya_hoo1`, `yi_haa`, `yi_haa2`, `yi_haahaa`, `yi_hee1` ("giddy up"),
`woah1`/`woah2` (stopping) and six random monkey noises (`heeheehee1`,
`heeheeheehaha`, `oohohhahh1`, `wobble1`, `wo_hoo1`, `wooho1`).

The loose `.xwb` and `.wma` files on the disc are byte-identical to the copies
in `archive.imp`, apart from padding to whole 2,048-byte sectors.

### HUD radar maps (`archive.imp:/HUD/Textures/`)
The radar loads its background from `/HUD/Textures/Map<environment name>`
(`Radar_LoadTextures`, which runs at level start). The disc has maps for
**TestLevel, Desert, Colorado and ATVX**, plus **Nevada**, which matches no
current environment name (the Desert level is shown as "Nevada" in the menu,
so it is probably the old name). There is no `MapNRhino` or `MapSRhino`, so
the Rhino demo's radar has no map image to draw: the five maps all belong to
the cut car-combat levels.

Other HUD sheets for the car game: `VehicleWeapons` (light and heavy machine
gun, minigun, missile launcher), `CarWeapons`, `CharacterWeapons`,
`CharacterItems` (binoculars, medikit, wrench), `Health`/`HealthArmour` and
`Target`.

`HUD/HUD.fpj`, `HUD.fex` and `HUD.feb` are a front-end project for the HUD
(`LAYER_HUD_BASE` with an `ID_HUD_RADAR` compass and an `ID_HUD_HEALTH`
car health/armour bar), made in the same editor as the menus
(`C:\Projects\METALLICA\Resource\Generic`). Nothing loads it: the
executable never names it, and the in-game HUD is built in code from
`Setup/HUD.xml` (`LoadHUD`).

### Debug page sprites (`Init/DebugPage.bed`)
Every archive's `Init/` folder carries the sprite sheet of an in-game debug
window: `Close`, `Minimise`, `Maximise`, `More`, `Pointer`, `Pickup`,
`Follow`, `Play`, `Pause`, `Reset`. These are the buttons of the debug
panels (`cDebugPanelTarget`) that developer mode can open.

### The "Chav manager" car scene
Every level creates a `cChavManager` (`InitEnvironmentArchive`, memory label
`cChavManager`), and the environment tweak variables have a `ChavManager`
group (`Serialise_ChavManager`) with: `mBeckettSeat`, `mBadGuySeat`,
`mCarOpenFrame`, `mCarCloseFrame`, `mCarPosition`, `mCarYaw`,
`mCarRockStartFrame`, `mCarRockEndFrame`, `mCarRockStrength`, `mIKYaxis` and
`mTimeMult`. That describes a scripted car sequence from the car game, with
Beckett (the Damage Inc. hero) and a "bad guy" seated in a car whose doors
open and close and which rocks for a while, a *chav* being British slang for a
young thug. Nothing in the Rhino demo triggers it.

### Front-end screens in the code
The XBE still contains working state classes and UI layouts for:

- **Weapon dealer**: buy/sell transactions, "left trunk"/"right trunk" weapon
  slots, ammo. The prompts tell you to press *triangle* to cancel, which is
  PlayStation wording (`LAYER_WEAPON_DEALER_SCREEN`). Triggers can still
  carry a map marker of type `SalvageYard` or `WeaponDealer`
  (`LoadTriggerMarker`).
- **Garage**: vehicle list, current vehicle, selected vehicle specs
  (`cStateGarageScreen`, `LAYER_GARAGE_SCREEN`).
- **LAN search/join** for network play (`Frontend/LanSearchJoin.fex`, the
  `Net` and `NServer` classes).
- **Race config screen** (`cStateRaceConfigScreen`).
- **Start position screen** (`cStateStartPositionScreen`,
  `LAYER_START_POSITION`): a list box (`ID_STARTPOS_LISTBOX`) offering
  "Start Position 1" to "Start Position 3". Unlike the other front-end states,
  which are static objects built at start-up, its constructor is never
  called, so the screen cannot appear.

---

## 2. Unused levels and environments

### The environment list in the code

The executable has a 14-entry environment enum, stored as two lookup tables
(`g_EnvironmentNames` and `g_EnvironmentArchiveNames` in `config/symbols.txt`).
At level start, `InitEnvironmentArchive` takes the environment ID from the
race config and opens `<archive name>.bin/.imp`. Only `nrhino` and `srhino`
exist on the disc.
`OpenArchiveFileSystem` tries `/<name>.bin` and then `/<name>.xml`; if
neither exists it returns no archive. `InitEnvironmentArchive` copes with
that (it only skips setting the archive's search mode), but the loaders
after it do not: `LoadCharacterPool` opens `Worlds/<name>/CharacterPool.xml`
by calling straight into the environment archive object. **Tested in xemu**
with the developer settings and `Environment="Desert"`: the archive comes
back NULL, `LoadCharacterPool` reads its vtable through the null pointer,
the CPU takes a page fault, and the game freezes on the "Loading" screen
for good. Any of the menu buttons for a missing level (Rhino, ATVX, Mad
Max, Nevada, Colorado, San Fransico, Test Level) would end the same way if
the level select were reachable.

| ID | Name | Archive | On disc? | In the menu? |
|---|---|---|---|---|
| 0 | TestLevel | `test` | no | yes ("Test Level") |
| 1 | Vehicle | `vehicle` | no | **no**: vehicle test environment |
| 2 | Character | `char` | no | **no**: character test environment |
| 3 | SanFran | `sanfran` | no | yes ("San Fransico" *sic*) |
| 4 | Desert | `desert` | no | yes ("Nevada") |
| 5 | Colorado | `colorado` | no | yes |
| 6 | **Louisiana** | `louis` | no | **no** |
| 7 | **Washington** | `wash` | no | **no** |
| 8 | **NewYork** | `newyork` | no | **no** |
| 9 | Rhino | `rhino` | no | yes ("Rhino") |
| 10 | NRhino | `nrhino` | **yes** | yes ("Nintendo") |
| 11 | SRhino | `srhino` | **yes** | yes ("Sony") |
| 12 | ATVX | `atvx` | no | yes ("ATVX", with its own settings screen) |
| 13 | MadMax | `madmax` | no | yes ("Mad Max") |

**Louisiana, Washington and New York** are mentioned nowhere else: not in
the menus, the scripts or the archives. They are only in this table, which
suggests they were planned locations for the car-combat game. `rhino`
appears twice in the archive table (an alias for ID 9).

### The single-player level select (never shown)

`Frontend/SinglePlayer.fex` defines **two** level-select layers:

| Layer | Buttons → environment ID |
|---|---|
| `LAYER_SINGLE_SALES` | Rhino → 9, ATVX → 12, Mad Max → 13, Nintendo → 10, Sony → 11 |
| `LAYER_SINGLE_MAIN` | Nevada → `Desert`, Colorado, San Fransico → `SanFran`, Test Level |

**Neither is ever shown.** The main menu's Single Player button
(`cStateMainMenu__HandleMessage`) calls `cPlayerProfile__SetEnvironment(10)` and
goes straight on, so Single Player always loads **NRhino**, the "Nintendo"
world. The front end still builds the level-select state and keeps a
getter for it, `cFrontEndResources__GetSinglePlayerMain`, which nothing
calls; its neighbour `GetMultiplayerMain` is what the Multiplayer button
pushes. So Single Player most likely pushed the level select the same way
before it was hard-wired to NRhino for the demo.

**Restored (verified in xemu):** `tools/patch_debug.py --level-select`
changes the Single Player button to push that state. With the disc's own
files the "SINGLE PLAYER" screen appears with *Rhino, Nintendo, Sony, ATVX*
and *Mad Max* (`LAYER_SINGLE_SALES`, since `SalesPitch` is on by default),
and **Sony loads SRhino straight from the menu**. Rhino, ATVX and Mad Max
have no archive on the disc and hang on "Loading" (see the environment
list above). With a cleaned `Debug.xml` set to `SalesPitch="No"` the same
screen shows the car-combat list instead (`LAYER_SINGLE_MAIN`): *Nevada,
Colorado, San Fransico, Test Level*, none of which has an archive on the
disc. The state that owns the level-select layers,
`cStateSinglePlayerMain`, is constructed by the front end but never entered:
its `Enter` and `HandleMessage` did not run once in the xemu sessions, where
Single Player was chosen each time.

This means **SRhino, the larger "Sony" world, cannot be reached from the
menus of the unmodified game.** It loads with the developer settings
described in [DEBUG.md](DEBUG.md) (`SkipFrontend="Yes"`,
`Environment="SRhino"`), or from the restored level select above. In xemu
it starts with the player as the rhino, not riding it, which matches its
script, where the `Ride` line is commented out.

### How the boot settings are chosen (resolved)

`Debug.xml` is **not read on a normal disc boot**. At startup,
`ParseHostCommandLine` looks for `-host devkit|cd|testkit|proview` and stores
the result in `g_HostType`. With no arguments it stays `cd`, and
`LoadDebugXml` returns immediately when `IsCDHost()` is true. The game then
uses the defaults from `cDebugConfig_ctor`:

| Setting | Default on disc boot | Value in the `Debug.xml` on the disc |
|---|---|---|
| `TryArchiveFirst` | yes | No |
| `EnableTweakVars` | no | Yes |
| `SkipFrontend` | no | Yes |
| `SalesPitch` | **yes** | No |
| `Environment` | 4 (Desert) | Desert |

So the `Debug.xml` shipped on the disc describes a developer setup (skip the
menus, boot straight into the desert test level, tweak vars on). A disc boot
never applies it. Even when it is read, the copy on the disc does not parse:
it is padded to 2,048 bytes with leftover junk after `</Root>` (1,098 bytes;
`Game.xml` has the same problem), and the game's XML reader rejects the file.
`tools/patch_debug.py --debug-xml` writes a cleaned copy.

The "Sony" and "Nintendo" labels suggest Climax prepared the Rhino demo for
two different publishers. The **SRhino** world is much larger (2,446 world
files against 325 for NRhino).

Leftover skydomes for missing levels sit in `archive.imp:/Worlds/SkyDomes/`:
`colorado_mountains`, `colorado-hills`, `desert_*`, `xtream` (ATV Xtreme?),
`Nvidia_Skydome` / `nvidia_001_2048x256`, and `Skydome_Day_harv` /
`Skydome_Day_henry` (artist initials?).

Both Rhino worlds still say `mTrackName="Desert"` in their `settings.xml`,
copied from the Nevada desert level.


### SRhino's map markers (`SRhino.spl`)
The world's spline file is really a list of 54 named markers (position plus
facing) left over from the open-world car game. Only `PlayerStart` and
`NORTH` (the radar's compass reference) are read by the code; no script uses
any of the others.

| Marker | Position (x, z) | Notes |
|---|---|---|
| `PlayerStart` | 1783, 1218 | Where the demo starts |
| `WeaponShop` | 2115, 2067 | Goes with the weapon dealer screen |
| `salvageYard` | 2015, 1393 | |
| `RaceTrack`, `racerSnap`, `racer2Snap`, `playerRaceEndSnap`, `playerCar` | around 700-1900, 1700-2030 | A race against two opponents, ending at the track |
| `BanditCamp`, `CaravanSite`, `ID_DRYSEABED` | 3833, 1775 / 1354, 688 / 467, 3217 | Named places |
| `ID_SETTLEMENT1`, `ID_SETTLEMENT2`, `ID_POI1`-`3` | map corners and edges | Settlements and points of interest (the `ID_` names look like string-table keys) |
| `Mission1`-`15` `PlayerSnap` / `VehicleSnap` | all over the map | Start points for **15 missions** |
| `MPStart1`-`8` | in the north (z 3100-3600) | **Multiplayer** starts; `MPStart5` is missing |

NRhino's spline file has only `PlayerStart` and `ID_SETTLEMENT1`.

### AI tracks (`.aid`)
Both worlds ship an "AID 1.05" file holding one track named
`ExportedTrack <number>`. SRhino's has two nodes 16 units apart near the
weapon shop; NRhino's has four, forming a loop about 50 units across. Both
look like test exports rather than real racing lines.

The executable holds the `.aid` loader twice. `Wittgenstein::cTrackNet::Load`
calls the copy at `TrackNet_LoadAIDFile`; a second copy
(`TrackNet_LoadAIDFile_2`, with its own parse, segment, linking and
tree-building functions) sits in the character code and nothing calls it.
Every helper of the copy is byte-for-byte the same size as its counterpart
except the node reader (`TrackNet_ReadNodes_2`), which is 32 bytes shorter and
stores some node fields at other offsets. The copy was probably compiled
against an older layout of the track node.

### SRhino models not placed in the level
`Worlds/SRhino/Models/` holds 173 models (by base name). Only 85 of them are
named in the level's instance model table
(`Mission1/Instances/models.xml`, `Filename=".\SmallModels\<name>.clm"`).
The other 88 are named by no other file in the three archives and by
nothing in the executable. Most come with a `.pingu` (visible model) and a
`.kdt` (collision). The Reno suburb pieces have a `.row` ("WAHOO 1.03", the
format of the large landscape pieces) instead of a `.pingu`. `Plane_Wreck`
has only its collision (42 triangles). They are Damage Inc. desert
scenery that the Rhino demo dropped:

| Group | Unplaced models |
|---|---|
| Car-combat arena | `Deathmatch_Fence`, `Deathmatch_Fence_B`, `Deathmatch_Gates`, `perimeterfence`, `barricade_2`, `AmmoBox_Sml`, `AmmoBox_Sml_G`, `JerryCan` |
| Bandit camp | `BanditCamp_01`, `BanditCamp_02`, `Bandit_Base`, `BC_Bridge`, `Tent_01`, `Tent_02`, `Shanty_Hut`, `Skull_Banner` |
| Town | `Reno_Suburbs_A`/`_B`/`_Com`, `renosub_Buis`/`_East`/`_South`/`_mid`, `VMART`, `diner`, `Church`, `fire_hydrant`, `swingsnslides`, `Building_Residential`, `Building_Residential_generic`, `Building_Generic02`, `Smallbuilding`, `collapsed_Shop`, `collapsed_building_ramp`, `shop_ramp` |
| Ruins | `ruin`, `semiruin`, `ruins_multicorner`, `Generic_Ruin`, `RubblePile`, `Canyon_Building02` |
| Industry | `OilRefinery_01`, `Wind_Turbine_Base`, `Wind_Turbine_Blades`, `windmill`, `mediumpylon`, `Pair_Smallpylon`, `FalloutPod`, `ControlCenter-1`, `ControlCenter-2`, `BC_Hanger-1`, `Hanger_Walkinable`, `CompoundWall_Complete-1`, `Compound_Slope`, `Compound_Tower`, `Compound_Tower1a`, `CorrigatedSheet`, `metalsheetsection`, `modular`, `justdabase` |
| Bridges and rail | `Bridge_Broken`, `Bridge_Concrete`, `Bridge_Section`, `Bridge_SmlConcrete`, `Bridge_SmlConcrete_W`, `heavydutybridge`, `trainbridge`, `Railroad_Crossing`, `Plank_Gantry` |
| Wrecks | `PaddleSteamer_Broke`, `Plane_Wreck`, `suv_wreck`, `corpse_male_01`, `fizzucked` (a wrecked plane, judging by its textures: `buggeredmetal1`, `planegraffs`, `insignia1`, `cockpitwindow_4bit`; possibly the visible model for `Plane_Wreck`) |
| Terrain and plants | `tree1`–`tree4`, `boulder`, `huge-rocks01`, `Rocks_Scattered`, `bigarch_smoothed`, `fence_10mv1`–`fence_10mv3` |
| Test pieces | `lego-10x10x10`, `lego-20x10x10` (blocks sized by name), `GEN_Crate_Collision` (only a `.hsc` hull, like NRhino's) |

Some are older versions of models that *are* placed: `ControlCenter-1`/`-2`
(placed: `ControlCenter`), `BC_Hanger-1` (`BC_Hanger`),
`CompoundWall_Complete-1` (`CompoundWall_Complete`), `Wind_Turbine_Base` +
`_Blades` (`Wind_Turbine_B`) and `corpse_male_01` (`corpse_male_02_hang`).
The placed set is itself car-game scenery (`Racetrack_Grandstand`,
`Gas_Station`, `Salvage_Yard`, `MachineGun_Nest`, `Carpark_Multi`,
`Burnt_Bus`, `Reno_Watchtower`, ...).

The large pieces (`.row`, see [FORMATS.md](FORMATS.md#large-landscape-pieces-row-wahoo-103))
tell the same story. SRhino's `wahoos.xml` places nine of its seventeen:
`Reno_Hub`, `Reno_Suburbs_Ent`, `Reno_Suburbs_Ind`, `Building_Test_D`, the
bridges and **`Deathmatch_Arena`** (at x 1980, z 3425), so the car-combat
town and arena are still in the Rhino world. `Reno_Suburbs_A`/`_B`/`_Com`,
the four `renosub_*` blocks and `Bridge_SmlConcrete_W` are not placed. In
`Worlds/Generic/`, `PylonWires` is placed by neither world (NRhino places
only `water`).

### Vegetation patches that are never drawn
Each world's `Instances/veggies.xml` lists the vegetation sprites
("veggie patches"), and each vegetation group in a field's instance file
starts with the index of the patch it uses (`cFieldInstances::LoadVeggies`
looks it up in the patch table). That index is 0 in all 79,042 vegetation
instances of both worlds, so only `VeggiePatch0` is ever drawn:
`lightbrown-shrub_8bit` in SRhino, `nrhino-palm` in NRhino. SRhino's other
seven patches are never used: `brown-shrub_8bit`, `grass-clump_8bit`,
`yucca-shrub_8bit`, three sprites called `1`, `2` and `3`, and `health`. The
four plant textures are on the disc in both worlds' `Textures/` folders.
NRhino's second patch is the same palm at full brightness.

### The day cycle is switched off
Both level scripts set up a moving clock: `SRhinoScript.lua` calls
`Game.SetGameTime(06.30)` ("Level starts at 06:30"), `Game.SetTimeCycle(1)`
("Time does indeed pass") and `Game.SetTimeUpdateRate(10)`; NRhino starts at
09.30 with rate 2 (its comment still says 10). The engine has the pieces for
a day: `SunLight` maps the time between its sunrise and sunset hours (4.0 and
20.0) onto the sun's arc, and the shared `Pause.UntilGameTime` /
`Pause.WaitGT` script helpers wait for clock times. But in this build
`cGameTimeManager::Update`, called every frame, is a single instruction that
stores 14.0 into the clock (the constructor sets 12.0). Whatever the script
sets is overwritten on the next frame, so both levels are always at 14:00
and the time-cycle flag and update rate have no effect. Note also that the
scripts write times as decimal hours, so `06.30` is really 06:18.

### Files in older formats that nothing loads
Three file types are exports from an earlier pipeline that the executable
no longer reads (details in [FORMATS.md](FORMATS.md#older-exports-nothing-loads-bum-shm-params)):
the complex-object `.bum` files for `BurningBarrel`, `WaterTower` and
`windmill`; 21 `ROM 1.29` meshes (`.shm`) in `Vehicles/Generic/`; and
`Vehicles/Generic/Generic.params`, the car physics as text. The text
reader for that last one is still in the executable (`Dyne1_ParseParamsText`,
about 10 KB) with no caller. The `.params` file also has `ATV_BEGIN` /
`ATV_END` blocks of quad-bike settings.

### Shared models that neither world places (`Worlds/Generic/Models/`)
`Worlds/Generic/` is shared by both worlds (it is in all three archives).
Its `Models/` folder holds 51 models by base name. The instance tables
name them by their source folders, `..\Generic\SmallModels\<name>.clm` and
`Generic\ComplexModels\<name>.clm`, which the disc flattens into one
`Models/` folder. 17 are placed: `Barrel_Diddy` in NRhino, and in SRhino
`Burnt_Bus`, `Crate_Wooden`, `Destructable_Fence`, `Destructable_Fence_Lrg`,
`Lamp_Post`, `LockUpDoor`, `Pylon_01`, `TrafficLights`, `WaterTower_Support`,
`WaterTower_Tank`, `dumpster`, `van_wreck`, `wreck1` and the animated
`Turbine` (`TurbineBase` + `TurbineBlades`, SRhino's only complex object).
`MuzzleFlash1` and `MuzzleStar1` are used by the weapon effects
(`MuzzleFlash.xml`, `FX.xml`).

The other 32 are placed by neither world and named by nothing in the
executable:

| Group | Models |
|---|---|
| Race-track dressing (`Dyn_` = breakable) | `Dyn_CrashBarrier_01`, `Dyn_CrashBarrier_02`, `Dyn_Fence_Rally_Lrg`, `Dyn_Sign_01_Ahead`, `Dyn_Sign_01_DeadEnd`, `Dyn_Sign_01_LeftTurn`, `Dyn_sign_01_TurnRight`, `Tyre_Lrg` |
| Wasteland props | `Barbed_Coil`, `Barrel_01`, `Crate_01`, `Crate_wood`, `GarbageCan`, `Telegraph_pole`, `antenna`, `Destructable_Chainlink`, `Destructable_Chainlink_LRG`, `PylonWires` (`.row`) |
| Complex objects (`.xml` + parts) | `BurningBarrel` (a barrel with a `BarrelFire` effect; part `BurningBarrelBarrel`), `WaterTower` (a tank on four legs that can be knocked off: `WaterTowerTank`, `WaterTowerleg1`–`4`), `windmill` (`windmillBase`, `windmillArm`, `windmillRotor`; the arm swings 0–90° back and forth and the rotor spins) |
| Test pieces | `Ball_Test` (a ball 2.6 units across), `dome` |

A complex object's parts are files named after the object plus the
component name from its `.xml` (`windmill` + `Arm` = `windmillArm`). The
placed `WaterTower_Tank`/`_Support` pair is a static replacement for the
breakable `WaterTower`. `GarbageCan`, `antenna` and `Destructable_Chainlink`
do turn up in other files, but not as placements: `antenna` and
`Destructable_Chainlink` are part names inside SRhino models
(`Canyon_RadioShack`, `Deathmatch_Gates`), and `ls\GarbageCan.clm` is a
leftover string in the padding of an SRhino instance file
(`srhino0013.bin`), from an older table that did place it.

---

## 3. Unused Diddy Kong Racing Adventure content

- **Rideable animals besides the rhino**: `Bison`, `Squaw` and `RealRhino`
  each have a skeleton, a model and walk/trot/gallop/idle animations. The
  NRhino script starts the player on the **Bison**
  (`Player:Ride{Animal = Bison}`). The SRhino script has that line commented
  out. Instead, clicking the right stick swaps you to the `rhino` agent.
- **`old idle.bac`**: older idle animations kept beside the current ones for
  the Bison and Squaw.
- **NRhino models not placed in the level**: the world's `Models/` folder
  holds `TeePee`, `Tree_BigCherry`, `Tree_BigOak`, `StartSign`, `Grass_tuft`,
  `Grassy_Ring`, `Palms_pair`, `Weeds`, `Dandelion_flower`, `Dandelion_seed`
  and `GEN_Crate_Collision`. None of them appear in the level's instance model
  table (`Mission1/Instances/models.xml`). A **start sign** model existing at
  all points to a planned race start line. The foliage tables do not use
  them either: both NRhino `veggies.xml` files list two patches, both the
  `nrhino-palm` sprite, and foliage is drawn as sprites, not models. No other
  file in the three archives and nothing in the executable names these
  models (only `Weeds` uses the dandelion *textures*).
- Models that *are* placed in NRhino, for reference: palms, coconut, treasure
  `chest`, prickly pear, aloe, `ENV03_Arch`, canyon rock, `Stone_Head`,
  `Jungle_Gates`, `clam`, `Hut`, a pirate `Galleon`, and `Barrel_Diddy` (a
  DK-branded barrel). These fit the pirate-lagoon and jungle-ruins areas from
  the pitch.
- **`ddkr3.wma` and `d.wma`**: loose music files on the disc (duplicated
  inside `archive.imp`) that the game can never play. Music is a streamed
  sound (`Sound.MusicStart{Filename = ...}`): `cSoundObjectStreamBase::SetFile`
  builds the path from the script's file name, but
  `cSoundObjectStream::Load` then overwrites it with the hard-coded
  `d:\Sound\music\ddkr2.wma` before opening the stream. Every music
  stream therefore plays `ddkr2.wma`, and the scripts only ask for `DDKR2`
  anyway.
- Diddy-specific code states: `cStateDiddySplash`, `cStateDiddyOverlays` and
  `cStatePauseMenuDiddyMain`, which back `Game.SetupDiddySplash()` and
  `Game.SetupDiddyOverlays()` in the scripts.
- The generic pause menu `cStatePauseMenuMain` from the car game is still
  reachable: in developer mode (`SkipFrontend="Yes"`, so the Diddy scripts'
  splash/overlay setup never runs) Start opens "PAUSED / MAIN" with *Return To
  Game*, *Options*, *Main Menu* and *Exit Game* instead of Diddy's pause
  screen (seen in xemu).

---

### Shaders that nothing loads (`archive.imp:/Shaders/`)

The folder holds 74 compiled Xbox shaders (`.xvu` vertex, `.xpu` pixel). The
executable loads 38 of them by name (`Shaders\Model*Light*`,
`AnimModel*`, `Terrain`, `TerrainPS2Mimic`, `Bloom*`, `Gaussian*`,
`Sprite{NoTexture,OneTexture,UV1}`, ...). The other 36 are named nowhere:

- `VeggiePatchV` / `VeggiePatchP`: a shader path for the foliage patches,
  which are drawn as sprites instead.
- `TerrainDetailV`, `TerrainDetailP` and `TerrainDetailHighlightP`: a
  separate terrain detail-texture pass, with a highlight variant.
- `TextureBlendV` / `TextureBlendP`, `Billboard`, `SkyVS`, `diffuselight`.
- A family of sprite shaders: `SpriteVS1`-`4`, `SpriteUV2`-`4`, the
  `Transform` and `Lights0` variants of `SpriteUV1`-`4`, `SpritePS` and
  `Spritep` (only plain `SpriteUV1` is loaded).

### Fonts (`archive.imp:/Fonts/`)
The front-end project (`Frontend.fpj`) and the executable load four fonts:
`Debug`, `DamageSmall`, `DamageMed` and `Console`. Two complete fonts
(atlas `.bed`, texture `.bog` and kerning `.ker`) are never named:
**`FontMedium`** and **`font_large`**. `Blimey.ttf` is not a Climax font
at all: its name table says it is Monotype's **Arial** (version 2.76, 1,296
glyphs), renamed after Climax's *Blimey* tweak tool; nothing in the game
renders TrueType.

### Textures that nothing uses

Of the 1,153 textures (`.bog`, by name) in the three archives, these are
named by no model, layout, sprite sheet, script, XML file or the
executable. Terrain colour maps are left out where the code builds their
names (`<field>` from the `.heat`, plus `<field>Small`).

- **Terrain light maps**: every field of both worlds has a `<field>_light`
  and `<field>_lightSmall` (64 textures). The `.heat` only names the colour
  map, and the code only appends `Small`, so these are never loaded. They
  are greyscale and nearly white (brightness 153-255): baked lighting or
  shadow maps for a terrain shading pass that is not used.
- **The Four Horsemen skins**: `horsemen.rom` uses one skin,
  `horseman_pest_256x256` (Pestilence), found in NRhino's model textures.
  The death, famine and war skins (`horseman_*` in NRhino, plus a plural
  `horsemen_*` copy of all four next to the model) are never used.
- **More character skins** in NRhino's model textures: `sampson`, `sawney`,
  `mechanic`, `newhorseman`, `standardmale_01`/`_02`, `civvie_male_01v1`.
- **SRhino buildings that are not on the disc**: the town's textures
  include `bowlorama_4bit` and `bowling_4bit` (a bowling alley),
  `sheriff_sign_4bit` / `sheriff_wall_4bit`, `auto_repairs_4bit`,
  `gasoline_4bit`, `church_surface_4bit`, `garage_door_4bit`,
  `reno_greentile`, `reno_generator`, `temple_window_4bit` and about 35
  more, none of them used by any model in the archives (placed or not).
- **Tyre overlays** for surfaces the demo does not have:
  `uni_tyreoverlay_{dust,grass,mud,snow,wet}palette`.
- **Front end**: `metallicalogo` (the engine's name), `xtreme_screen`,
  `sundial_small` and `1background`.
- **Sky domes**: `clouds_night_4bit`/`_8bit`, `day_henry_8bt`,
  `desert-hills-4bit`, `du_sky02`, `nvidia_001_2048x256`.
- Smaller leftovers: weapon texture sheets (`weapon_tsheet*`), sprite
  shadows (`shadowrect`, `shadowround`, `simpleshadow`), `tracer4bit`,
  `dandilion8bit`, `envsun`, `defaultenvmap`, the `*_grey` terrain detail
  textures and a US flag (`usflag_4bit`).

## 4. Unused script (Lua) functions

The engine exposes 85 functions to Lua across nine libraries, and the scripts
on the disc call only **22** of them. The full table, with handler addresses,
is in [LUA_API.md](LUA_API.md). The notable unused ones:

| Binding | What it suggests |
|---|---|
| `Game.StartWeaponShopScreen` | the leftover weapon dealer can be opened from script |
| `Game.StartRaceConfigScreen` / `StopRaceConfigScreen` | a pre-race setup screen; `GetRaceConfigSetup` *is* used by the generic library |
| `Game.UseVehicles`, `Game.MultiPlayerGame` | toggles for vehicles and multiplayer |
| `Game.GetPOILevel` / `SetPOILevel` | "points of interest" with levels; each POI has a type `Race`, `DeathMatch` or `BountyHunt` (`Serialise_PointOfInterest`), car-combat event types |
| `Game.SetDayNumber` / `GetDayNumber` | a multi-day clock on top of the time-of-day cycle |
| `Game.DoesNodeExist`, `Game.ResetCamera` | general helpers |
| `Cutscene.Start` / `Cutscene.End` | an in-engine cutscene system, never used |
| `Mission.StartMission`, `Fail`, `Active`, `MakeAvailable`, `MakeUnavailable` | a mission structure; only `Mission.Success` is referenced |
| `HUD.CreateKeyLocation`, `FlashKeyLocation(For)`, `DeleteKeyLocation`, `SetMovieBars` | objective markers on the HUD and letterbox bars |
| `Sound.MusicStop`, `MusicFadeIn/Out`, `MusicSetVolume`, `AmbientSetVolume` | music control beyond starting a track |
| `Viewport.DisplayViewport`, `DisplaySplashScreen`, `RemoveSplashScreen` | split-screen / splash control |
| `Ruler.*` (all 9) | distance and facing tests between objects (`IsBehind`, `IsLeftOf`, ...) |
| `Debug.BreakPoint`, `DrawSphere`, `DumpObjectTable`, `TestCreation` | script debugging aids |
| `Camera:` 17 of 20 methods | subject tracking, framing zoom, depth of field, camera shake (`SetJitter`), "humanise" |

The script **object** classes tell the same story (full list in
[LUA_API.md](LUA_API.md)):

| Class | Methods | Used by the demo | Notable unused methods |
|---|---|---|---|
| `Vehicle` | 28 | 0 (vehicles are only created) | `FireWeapon`, `DestroyVehicle`, `Get/SetArmourLevel`, separate front/back/left/right health, `MoveTo`, `TurnTo` |
| `Agent` (the player and NPCs) | 41 | 6 (`Ride`, `SwapCharacter`, `IsDriving`, `FreezeControls`, `RestoreControls`, `AnimFinished`) | `AddWeapon`, `EquipWeapon`, `DriveVehicle`, `AttachToVehicle`, `SetBehaviour`, `UseTrack`, `PlayAnim`, `IsDead` |
| `Trigger` | 11 | 0 | `Enable`, `Disable`, plus radar helpers |

Each script handler records its own name in `g_CurrentScriptCall` for error
messages. Three of them carry copy-pasted names from a neighbouring function:
`Agent:AttachToVehicle` reports itself as `Agent:Break()`, `Camera:SetClip` as
`Camera:SetHumanise()`, and `Viewport.IsViewportBlending` as
`cGameModule::GetTimeUpdateRate()`.

All three share radar methods (`ShowOnRadar`, `SetRadarColour`, `FlashFor`,
...). The radar itself exists: a developer boot into SRhino shows a minimap
with markers in the bottom-left corner, which normal play in NRhino never
displays. The weapon and per-side armour
methods belong to the car-combat game.

---

## 5. Debug and development features

### `Debug.xml` (loose on disc)
This file is **only read when the game is started with a
`-host devkit|testkit|proview` argument**. A normal disc boot ignores it and
uses built-in defaults (see "How the boot settings are chosen" above). The
switches it sets for a dev-kit boot:

| Switch | Default |
|---|---|
| `TryArchiveFirst` | No |
| `LoadThreaded` | Yes |
| `Environment` | Desert |
| `EnableDebugLines` | Yes (only `Vehicles` lines on) |
| `EnableTweakVars` | Yes |
| `SalesPitch` | No |
| HUD `DrawFPS` / `DrawDebugPanels` | Yes |
| HUD `DrawProfiler`, `TerrainStats`, `DrawSafeArea`, `DrawWorldTime`, `DrawLuaInfo`, `DrawProxyPoolUtilisation`, `VehicleParamGraphs` | No |
| Debug lines for Agents, Characters, Wahoos, Splines, StaticInstances, PhysicalInstances, Inventory, Veggies, Triggers, Cameras | No |
| Tweak groups `TweakCameras`, `TweakEffects` | Yes |
| Tweak groups `TweakSound`, `TweakAnimation`, `TweakLighting`, `TweakObjectComponents`, `TweakWheelParams`, `TweakProjectiles` | No |

There are also debug pad bindings on controller 2 / F-keys:
`PickupVehicle`, `HitVehicle`, `ExplodeVehicle`. All three only make sense in
the car-combat game. The executable knows 26 such actions (reloading
vehicle blueprints, weapons, materials, cameras and character files, saving
tuned handling, smoke stacks and effects, failing or completing the mission,
memory and profiler dumps, ...); see
[DEBUG.md](DEBUG.md#debug-hotkeys).

### `Game.xml` (loose on disc)
Holds PC renderer settings (1024×768 windowed, VSync and anti-aliasing notes)
and empty `<Xbox/>` and `<PS2/>` sections, showing that the engine was
multi-platform.

### In the executable
- **A debug console**, registered at every boot (`RegisterConsoleCommands`,
  seen running in xemu). Its commands: `CmdList`, `CVarList`, `Clear`,
  `Quit`, `ConDump <filename>`, `ConDropHeight <dropheight>`,
  `DrawHUD <TRUE/FALSE>`, `DrawLuaInfo`, `DrawProxyPoolUtilisation`,
  `AllMissions`, `EnableMission`, `DisableMission` and `StartMission`
  (handlers `ConsoleCmd_*`). `Quit` is an empty stub: its handler is a bare
  `ret`. `AllMissions` enables every mission of both mission sets;
  `DrawLuaInfo` and `DrawProxyPoolUtilisation` toggle their debug panels and
  ignore the number passed to them. Off-disc (`IsCDHost()` false) the
  console opens by itself on every loading screen
  (`cStateLoadingScreen::Activate`, closed again in `Deactivate`), and
  `LoadGameWorld` opens it to show "You must set LoadThreaded to No in
  Debug.xml" when a debug option needs unthreaded loading. On a disc boot
  nothing found so far opens it.
  The console also has a tab-completion lister (`cConsole__ListCompletions`)
  that prints every command and variable starting with the typed text; nothing
  calls it, so completion was never wired to the console's input.
- **`/User.xml` is never read.** `LoadUserXml` / `Serialise_UserXml`
  (`UserName`, `HostIP`, `UserType`) have no callers; the values stay at
  the defaults set in `cAppBase_Load` (`<Unknown>`, `127.0.0.1`). `UserType` takes
  `Coder`, `Artist`, `Designer`, `Tester`, `Publisher`, `SelfTest` or
  `EndUser`, which suggests per-discipline builds or settings that were
  dropped.
- **Enumerations for the car-combat game** (all `cEnumTable`s in the
  executable): AI behaviours for `Agent:Create` / `Agent:SetBehaviour`
  (`Idle`, `SimpleVehicle`, `SimpleTail`, `VehicleEvade`, `VehicleRace`,
  `CharacterRace`, `VehicleRam`, `NavigateToPoint`, `NVidiaChase`; the last
  is probably left over from a chase demo for NVIDIA); agent tuning messages
  for `Agent:Message` (`FRONTAL_Aggression`, `FRONTAL_Morale`,
  `FRONTAL_Perception_LookDist`, ..., `FRONTAL_Race_LeadDistance`,
  `FRONTAL_Weapons_Enable`, `CEREBELLUM_FirePrimary`); character weapons
  (`Handgun`, `Shotgun`, `AK47`, `RocketLauncher`); vehicle guns (`LMGUN`,
  `HMGUN`, `MLAUNCHER`, `MINIGUN`; this table is not used by any code);
  projectile guidance (`Ballistic`, `DumbFire`, `HugTerrain`, `WireGuided`,
  `FireAndForget`), fuses (`AnyImpact`, `SmartImpact`, `Proximity`, `Timed`,
  `Remote`), visuals (`Invisible`, `Tracer`, `ModelAndSmoke`,
  `ModelFlameAndSmoke`, `Model`) and damage (`(pure impact)`, `Bullet`,
  `LeadShot`, `Explosion`); and network peer states for multiplayer
  (`Waiting for Net ID`, `Lobby`, `Loading Game`, `Loading Frontend`,
  `Loaded Game`, `Playing Game`, `Paused`, `Dying`), printed as
  "Peer State: %s".
- **Unreferenced code in general.** The linker kept functions nothing
  uses: a scan of every call, jump and absolute pointer in the executable
  finds about 13,700 functions (about 650 KB) that are never reached. Most
  are out-of-line copies of small inline helpers (constructors, destructors,
  serialisers that are also inlined), so "unreferenced" alone does not mean
  "cut content". The ones that do point at dropped features are listed in
  this file (for example `LoadUserXml`, `VehicleIs_Mustang`, the
  `Yoke_InputCode*` name functions and `cGameWorldDescription__Serialise`,
  which reads a `mTrackName` and `mNumPlayers` that nothing else uses).
- **A `LOO 1.00` node-list file.** `cNodeList__LoadLOOFile` opens a file,
  checks for a `LOO 1.00` header and reads a list of named entries
  (0x80 bytes each, 32-character names). Nothing calls it and no file on the
  disc has that header.
- **Weapons load at runtime.** `LoadWeapons` and `ParseWeaponBlueprint` run
  during level load (seen in xemu), so the car-combat weapon blueprints are
  parsed even though no weapon can be used.
- **"Covenant" file library with `.ark` archives.** About 230 functions at
  `0x21FD90`-`0x226200` belong to a self-contained file library whose own
  messages call it Covenant (`Covenant error %d (%s)`, `Unknown Covenant
  filesystem '%.*s'`). It has loaders and savers with byte/word/dword/float
  accessors (`CovLoader`, `CovSaver`, buffered versions, `MemSaver`), a
  `ParasiteLoader`, a file finder and directory creator, a checksum hash, and
  an archive reader: `ArkLoader__OpenFile` turns `dir/archive/member` into
  `dir/archive.ark`, finds the member by a name hash and reads it stored,
  LZSS-compressed (`lzssLoader`, 4096-byte window, 18-byte matches) or
  LZHUF-compressed (`lzhufLoader`, 60-byte matches with adaptive Huffman).
  The matching encoders are present too, although their classes have no
  vtable left. Paths select a "filesystem" by a `name|` prefix, and
  `Cov_RegisterProtocol` has no caller, so no filesystem is ever registered;
  none of these functions ran in any xemu session and no `.ark` file is on
  the disc or inside the `.imp` archives. The game reads everything through
  its own `Store` file systems. Other leftover strings:
  `ArkLoader::mInstanceCount = %d: can't have more than one archive open at a
  time!`, `******** Warning: non-linear archive access is BAAAAD ********`,
  `Lazy saver files are identical`, and the options `noassert`, `nocopy` and
  `hash`.
- **Tweak-variable system** (`TweakVar::*`, `NServer::*`, `NIP::Session`):
  live editing of values from a PC over the network. Off-disc
  (`IsCDHost()` false) `cAppBase_Load` calls `NippleServer_Start`, which
  starts XNet and opens a TCP listen socket on **port 100** for one session
  (`init - server listening on port %d`); on a disc boot the server is never
  created. The protocol is text: each message starts with a type letter and
  names are single-quoted with backslash escapes. From the PC:
  `P` sets a path prefix, `L` asks for the list of variables under a path,
  `T` / `D` / `N` mark the start, end and length of a list, and `E` / `S`
  carry one value with its type name (`NServer_ParseMessage`,
  `Unknown message type: %c - skipping this message`). The game answers
  through `NServer::SessionTweakInterface`, which has one call per value
  kind (bool `B`, float `F`, integer `I`, enumerations with their value
  names, strings), each as a single value or a list, with or without a
  range. `TweakVar::BlimeyTweakSystem` is the game side: it finds the node
  by path and calls the node's setter. A second front end,
  `NServer::Loader`, reads the same values from a file and feeds every
  registered tweak system; `NIP::Session`'s own handlers only print what
  they receive (`entry: float: %s[%d] = %f`, ...).
- **An HTML report writer.** `Oats::cSerialiseHTML` is a fourth serialiser
  beside the XML, binary and tweak-variable ones, built on
  `Oats::cHTMLWriter` (headings `H%ld`, paragraphs with `ALIGN`, links,
  tables with `THEAD` / `TBODY` / `TR`, and the styles `STRONG`, `EM`,
  `CENTRE`, `LEFT`, `RIGHT`, `U`, `DEL`, `SUP`, `SUB`, `UL`, `OL`). Its
  constructor has no caller, so nothing can be written as HTML in this
  build.
- **Profilers**: `LumberJack::cCPUProfiler`, `cGPUProfiler`,
  `cHUDDebugProfiler`.
- **Debug options menu**: `LAYER_OPTIONS_DEBUG` / `ID_DEBUG_OPTIONS`.
- **XML memory log**, with a message saying it can't be written on CD builds.
- **Build version string**: `Build version v%d.%02d`.
- **A front-end layout editor** (`Plancake::cDisplayManagerEditor`). The
  menu system has a full WYSIWYG editor for its screen layouts: zoom and pan
  (`StepZoom`, `SetZoom`, `ScreenToView` / `ViewToScreen`), a preview mode,
  nine drag handles around the selected object (`Plancake_SelectHandles_*`),
  snapping to a grid and to other objects' edges (`BuildSnapList`,
  `Plancake_SnapRectForHandle`), mouse placing, moving and resizing
  (`OnMouseDown`, `OnMouseMove`, `BeginPlaceObject` / `EndPlaceObject`,
  resizing that can scale the children), undo and redo lists, and outlines
  drawn around every object (`Plancake_DrawObjectOutline`). Layouts are
  saved back with `cFenderDocument::Save` as XML or binary. The editor's
  constructor is never referenced, and `Save` has no caller, so the
  editor cannot be opened in this build; the layouts were evidently edited
  in the running game with a mouse, probably on the PC version of the engine.
- **A kerning-table writer.** `Font::cKerningTable::Save` writes a `.ker`
  file (version 1.1, a 191 x 191 byte table) and mirrors the loader exactly.
  Nothing calls it; fonts were kerned with a tool built from the same code.
- **A `BOX 1.00` box-list file.** Beside the `LOO 1.00` loader above,
  `cBoxList::LoadBOXFile` reads a list of named boxes (0x7C bytes each,
  64-character names). It has no caller and no file on the disc has the
  header.
- **Debug object spawner.** `Debug_SpawnRandomObjectsAroundViewport(count,
  radius)` drops objects of three random types at random distances and
  headings around the main camera's target, after checking the object pool
  has room. Nothing calls it.
- **Agent marker in the game viewport.** `cGameWorldViewport::DrawAgentMarker`
  draws a sprite and a debug quad at an agent's position; the sprite is
  loaded by the viewport's constructor but the draw function is never called.
- **IK debugging.** `ikMountMesh::DebugDraw` draws the skinned contact
  triangles of a rider's mount mesh with their normals; it and
  `ikMountMesh::FindTriangle` have no callers.
- **An older copy of the track and path code.** The code at
  `0x22000`-`0x2E800` is an earlier version of the `Track`, `TrackNet` and
  AI path (`Wittgenstein::cPath`, `cPathPosition`) code found at
  `0xD7000`-`0xE1000`: its path class keeps a 16-byte sorted map and its
  path position is 0x14 bytes. None of it is called.
- **Unused maths and geometry helpers**: a quartic equation solver
  (`cPolynomial::SolveQuartic`, beside the cubic solver that is used), a
  k-d tree builder for collision skins (`Smash::cCollSkinKDTree::Build`), a
  coloured debug cube model (`Savage::cSavageModel::BuildColouredCube`), a
  wireframe icosphere for the debug line renderer
  (`cDebugLines::AddIcosphere`), relative path helpers
  (`Path_ResolveRelative`, `Path_MakeRelative`), and a second copy of the
  Dyne1 body-body and body-world collision responders.
- **On-foot combat HUD and controls.** Code from the car-combat game for
  a player who leaves the vehicle is still linked in but never called:
  `cHUDPlayerHealth` draws the character's health (`CHEALTH_FILL`) and armour
  (`CARMOUR_FILL`) bars, and `LoadSprites` still loads both sprites. The armour bar
  is a copy of the health bar that still reads the health value.
  `cObjectAgentLocal` has a weapon-switch button handler that cycles
  through the on-foot weapons (`cWeaponInventory::NextOnFootWeapon`) and an
  item-panel handler for a two-slot item selector. Neither is referenced.
  Also unreferenced: the reticule's lock-on mode
  (`cHUDReticule::UpdateLockMode`), blowing a weapon off a damaged car
  (`cVehicleArmour::BlowOffWeapon`, a twin of the wheel version) and the
  shell-ejection point of a weapon (`cObjectWeapon::GetEjectPointAndDir`).
- **Manual gear changes.** The Dyne1 car physics has `ShiftUp` and
  `ShiftDown` for its gearbox (one gear up or down from the current target,
  starting a timed shift) and `cCar::SetDriveState`, which picks between
  two engine rates. None of the three is referenced, so cars only ever
  change gear automatically. They may simply be engine API the game never
  needed rather than a cut option.
- **Unused animation blending modes.** Four evaluators of the animation
  blend tree are never installed: additive blending
  (`AnimBlendOp_EvalAdditive`), per-bone mask selection
  (`AnimBlendOp_EvalMaskSelect`), world-matrix output
  (`AnimBlendOp_EvalWorldMatrices`) and a matrix-space crossfade
  (`AnimBlendOp_EvalMatrixLerp` with `MatrixPose_LerpMasked`, referenced only
  by its own uncalled setup function). The other blend types are used; their
  out-of-line setup functions lack callers only because the game inlines
  them.
- **Network info overlay.** `cNetInfoBC::Draw` would draw a debug panel
  of network information at (40, 350): it measures its text once, draws a
  translucent grey background and prints coloured lines
  (`PrintfColour`, `PrintText`). The draw function is never called.
- **AI behaviours that are never built.** `Wittgenstein::cMaker` creates AI
  behaviours from the ids in the script enum, but the `SimpleVehicle` id
  builds the same `cBehaviour_VehicleRace` object as `VehicleRace`. The real
  `cBehaviour_SimpleVehicle` class (debug states "Driving", "Finding",
  "Found", "GettingIn": find a car and get into it) is complete but never
  constructed. So is `cBehaviour_SimpleAttack` ("Waiting", "Found target",
  "Attack", "Retreating"), which has no enum id at all, and a steering helper,
  `Wittgenstein::cNavigator` (separation from other agents, wandering,
  staying on a path segment, look-ahead).
- **AI blackboard messages.** The Wittgenstein AI has a blackboard that
  agents could post timed messages to (`cBlackboard::PostMessage`,
  `ExpireMessages`, `FindMessage`, with a pool of 0x20-byte messages). None
  of the three is referenced, so the AI never communicates this way.
- **Software Doppler and distance roll-off.** The Tooter sound layer has
  `Tooter_ApplyDoppler` (pitch from the source and listener speeds along
  the line between them) and `Tooter_ApplyDistanceRolloff` (linear volume
  fall-off between a minimum and maximum distance). Neither is referenced,
  presumably because DirectSound's 3D voices do this in hardware.
- **An older instanced-scenery renderer.** `FieldInstanceBatches` and
  `InstanceBatch` load and draw per-field instance batches with a distance
  fade. They are an older version of the `cFieldInstances` code that the
  terrain uses, with a different layout, and nothing calls them.
- **Streamed sound banks.** `StreamBankList` would load a list of streamed
  sound banks, but its constructor is never called and the
  `StreamBanks.xml` it expects is not on the disc.
- **Vertex animation test.** The Crayon renderer has a small vertex
  animation system: `LoadVertexAnim` reads `VertexAnim` groups (`mType`,
  `mName`) from an XML file into a global list, which can be updated each
  frame and searched by name. The only type it knows is `Test`
  (`cVertexAnimTest`), which ping-pongs a 0-1 phase and writes three blend
  weights from it; an unreferenced update beside it spins a matrix around
  the Y axis. Nothing calls the loader, the list functions or the test
  updates, and none of it ran in xemu.
- **Smaller unused helpers** (no references anywhere in the executable):
  an animated zoom for the HUD radar (`cHUDMap::SetInnerRadius` eases the
  map's inner radius to a target over a given time); model-viewer controls
  for 3D display objects in the menus (`cDisplayObject3D::SetClipPlanes`,
  `SetFixedCamera`, `CreateModelCamera` with a free-moving camera,
  `SetFogColour`); `NServer_LoadTweakFile`, which reads a tweak-variable
  file for the network tweak server; and `LoadAllInventoryItemModels` /
  `ReleaseAllInventoryItemModels` for the three on-foot items.
- **On-foot damage.** `cObjectCharacter::ApplyDamage` subtracts a scaled
  amount from a character's health (+0x68, the value the on-foot HUD health
  bar reads) and clamps it at 0. Nothing calls it: on foot, the player can't
  be hurt.
- **More leftovers with no callers:**
  - `Dyne1::cCar::GetGroundSlipFactor`: a 0..1 slip intensity from the wheel
    slip, sideways speed and a third car value, only with wheels on the
    ground; it looks like a source for skid or rumble effects.
  - `cObjectLists::DumpObjectsWithoutGridEntry`: a debug dump of every
    object missing from the world grid, a variant of the object-manager dump
    action.
  - `cTrigger::SetFlag4` / `SetFlag8`: setters for trigger flag bits 2 and
    3, which no code ever tests.
  - `cCerebellum::SetSteerDirection`: the AI's "steer in a direction" mode;
    see the steering bug in [GAME.md](GAME.md#bugs-found-in-the-code).
- **Impostors (billboards of distant models).** The Odeon renderer has a
  complete impostor system: `cImpostorManager` keeps a set of render-target
  slots, ranks impostors by priority each frame, renders a model into its
  slot and draws the slot as a camera-facing sprite. Both model formats have
  an impostor wrapper (`cB1ModelImpostor`, `cB1AnimModelImpostor`,
  `cPinguImpostor`). Nothing constructs the manager or any of the wrappers,
  and none of this code ran in xemu.

### Init placeholders (`/Init/`, in every archive)
`DebugPage`, `missing.bog` / `Missing.rom` / `Missing.pingu` (shown when an
asset fails to load), `clip.bog`, `Seethru.bog`, `white.bog`, and
**`goat.bog`**, an engine placeholder texture.

### Source and Lua leftovers
- `archive.imp:/Strings/Strings.cpp` and `Strings.h`: C++ source files
  shipped by mistake in the archive. The six language string tables beside
  them (`text_en_GB/en_US/de/fr/it/es.txt`) each contain only a single `NONE`
  entry; localisation was never started. The loader's path,
  `Strings/text_%s.txt`, is still in `.rdata`, but no code refers to it,
  so the tables are not even opened.
- **Assertion text without the asserts.** About 500 strings in `.rdata`
  are referenced by nothing: the messages of asserts and debug logs that
  were compiled out of this build but whose text the linker kept. Besides
  plain checks ("Vehicle pool full", "A blueprint list cannot be empty",
  the front end's long trace of display-manager events) they include
  "Make your Wahoo collision geometry smaller you muppet.",
  "Memory leak Pete !", "Where's my vehicle", "Oi, you haven't associated
  a string object with this message type yet" and "Not implemented, be my
  guest!". The file system's "Archive must be .bin or .xml" and "`%s'
  should have exactly one Directory object at root level" show that an
  archive could also be a loose `.xml` directory description, which is why
  `OpenArchiveFileSystem` tries `.xml` after `.bin`.
- `Worlds/Generic/GameLib.lua`: the shared Lua library, including helpers
  for random characters, vehicles and vehicle weapons.
- **Default player names**: network players get placeholder names
  `NetTwat1`, `NetTwat2`, ... (`Multiplayer_DefaultPlayerName`), next to
  their `MPStart%i` start markers.
- **Default player profile**: the code fills in a default player called
  `SomeTwat`, playing `Beckett`, starting at `PlayerStart`, with a `Mustang`
  and a `MissileLauncher` (`PlayerProfile_SetDefaults`,
  `PlayerSetup_SetDefaults`). The Rhino demo replaces all of this through its
  scripts.
- `Mission1/Agents.xml` in both worlds defines `Player1`, `Guard1`, `Guard2`
  and a `Driver`, all with the AI thought `Guard`. These are combat-game agents
  that come along with every level.
- **Terrain editor state in the `.heat` files**: both worlds still carry the
  editor's own settings (`EditorSettings`: camera speed, mouse inversion,
  cull and detail distances, "don't select Wahoos") and the last editor
  camera position (SRhino: x 1850, height 315, z 922, looking down over the
  map). Every field also names the editor's source files
  (`Fields\srhino0505.ter`, `ColourMaps\srhino0505.tga`,
  `DetailTextures\tarmac.tga`), which are not on the disc.
- **SRhino is mostly empty desert**: the world is 4,096 x 4,096 units, while
  the roads, enclosures, the central crater town and the other built-up areas
  sit inside a walled area. Its surface maps use only Tarmac, Sand and
  Sand_Bank, plus one stray Mud cell (field 0508) and 15 `None` cells (fields
  0507, 0508, 0510); NRhino uses only Grass and Sand.
- That same file, `srhino0508.mat`, is 8,193 bytes: one byte more than the
  128 x 128 grid, and the extra byte is `0xCC`, the value debug builds of
  MSVC fill uninitialised memory with.

---

## 6. PlayStation 2 and PC leftovers in the XBE

- The file system's error-text function (`Store_GetErrorString`) still
  carries the PS2 memory-card messages: 22 of them, from *No PS2 memory card
  in port* and *The PS2 memory card is full* to *A PS1 memory card is
  inserted*, *A PocketStation memory card is inserted* and *Old version of
  MCSERV.IRX* / *MCMAN.IRX* (the PS2 memory-card IOP modules), next to a
  Unix-style errno list. The Xbox file system never produces those codes.
- **Shift-JIS conversion.** `String_ToShiftJIS` turns a string into
  full-width Shift-JIS characters (`Ascii_ToShiftJIS`: digits, letters and
  punctuation to their two-byte forms), the encoding PS2 memory-card save
  titles use. Nothing calls it on the Xbox.
- A Winsock version check message, from the PC build of the networking code.
- `SoundDatabase.xml` has separate `<PS2>`, `<PC>` and `<Xbox>` volume
  tables.
- Weapon-dealer prompts use PlayStation button names (see above).
- The front end's button names give both pads at once: `Circle-RED`,
  `Square-BLUE`, `L1`, `R1`, `L2-BLACK`, `R2-WHITE` (PS2 shoulder buttons
  mapped onto the Xbox black and white buttons).
- The front end's controller-button sprite sheet
  (`Frontend/Textures/FE_ControllerButtons`) has only PlayStation buttons:
  `CROSS`, `CIRCLE`, `SQUARE`, `TRIANGLE`, plus the d-pad, yes/no and sound
  on/off. There are no Xbox A/B/X/Y sprites.

---

## To investigate

- [x] Find the level-select dispatch in the disassembly and see whether the
      missing levels can be reached (and what happens when you pick one):
      `patch_debug.py --level-select` restores the screen; SRhino loads,
      the levels without an archive hang on "Loading".
- [x] Check whether `SalesPitch="Yes"` changes anything besides the menu
      layer. It does: with it off, `LoadHUD` also creates the car-combat
      HUD (`cHUDCarWeapons`, and `cHUDPlayerHealth` with vehicle health and
      armour bars), and `LoadVehicleModels` loads a different set of cars
      (see [Vehicles](#vehicles-archiveimpvehicles)).
- [x] Check the veggie/foliage tables for the NRhino plants listed as unplaced
      (they are not there; see [section 3](#3-unused-diddy-kong-racing-adventure-content)).
- [x] Work out the `.bac`, `.bog`, `.rom` and `.pingu` formats so the unused
      models and animations can be previewed (all four parse every file in
      the archives; see [FORMATS.md](FORMATS.md) and `tools/assets.py`).
- [x] Test on hardware or an emulator what a missing environment archive does
      (Rhino / ATVX / Mad Max buttons): it crashes on a null pointer in
      `LoadCharacterPool` and the game hangs on "Loading" (see
      [the environment list](#the-environment-list-in-the-code)).
