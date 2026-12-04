# Diddy Kong Racing Adventure — background

## What it is

*Diddy Kong Racing Adventure* was Climax Group's pitch for a GameCube sequel
to *Diddy Kong Racing*, put together around 2004. It was never announced. The
only thing Climax built was a short playable demo to sell the idea. The demo
runs on **Xbox** hardware because Climax's in-house engine and tools already
targeted Xbox; GameCube was the intended platform for the finished game.

The project stayed unknown until a game archivist got hold of the prototype
and showed it in a video in late 2016. A playable copy of the build leaked in
May 2020, and that copy is what this repository disassembles.

| | |
|---|---|
| Developer | Climax Group |
| Demo hardware | Xbox (prototype) |
| Intended platform | Nintendo GameCube |
| Status | Pitch, rejected / cancelled |
| Genre | Kart-style racing with an adventure hub |
| Players | 1–4 (planned) |

## Planned story

Wizpig, the villain of the first game, comes back for revenge and teams up
with the Kremlings. While Diddy is away visiting Timber's island, the Kremlings
kidnap members of the Kong family and start bulldozing Kongo Island's jungle so
Wizpig can turn the whole island into a giant racetrack. When Diddy gets home,
he rounds up the original racers to stop him.

An earlier draft of the pitch had a different villain: a white rhinoceros
called **Baron von Snort**, instead of Wizpig.

## Planned gameplay

- **Adventure mode** in the spirit of the original: an explorable Kongo Island
  hub linking villages, with hidden areas, extra characters and secrets.
- **Bosses**: you reach a boss either by winning a qualifying heat or by
  fetching an item the villain wants. Beating bosses frees Diddy's captured
  friends.
- **Non-racing events**: obstacle courses and stunt challenges.
- **Vehicles**: planes, jet skis, quad bikes, buggies and hover scooters.
  You could swap vehicles in the middle of a race, and collect parts that
  customise vehicles and unlock new routes.
- **"Mount control"**: the player shifts the rider's position on the vehicle
  with the C-stick.
- **Fruit-based attacks**: different fruit gives different attacks. A "dark
  fruit" triggers the character's personal special move, at the cost of some
  health. A melee "rumble" attack is paid for with bananas.
- **Multiplayer**: up to four players locally, with every course and character
  already unlocked in single-player. Free-for-all or 2-vs-2. Planned modes:
  - straight race and time trial
  - **Knockout Cup**: the last-place racer drops out each time
  - **Elimination**: a demolition-derby battle
  - **Show-off**: a follow-the-leader skills game
  - **Fruit Bowl**: collect a particular type of fruit
- **Track variants**: each course would have a normal and a "monochrome"
  version with layout differences, plus time-of-day and weather settings and
  a mirror mode.

## Planned locations

The pitch describes 16 villages, each with three courses. Areas mentioned:

- the Kong family's home village
- Icy Peaks, with Candy Kong's ski chalet
- Pirate Lagoon, with Funky Kong's surf resort
- a rainforest
- the Kremling construction camp: treetop walkways and a half-built stadium
- Krem Co. Industries
- Krunch's den: abandoned mine shafts, racing ruins, and Cranky's mud spa
- a swamp with the ruins of an ancient city
- Wizpig's high-tech lair

## Planned characters

The pitch aimed for **14 playable characters** in Mario Kart-style weight
classes, each with a special move fired by a dark fruit. The roster was never
locked down: after Microsoft bought Rare, it was unclear which Rare-created
characters Climax could still use.

| Character | Special move idea |
|---|---|
| Diddy Kong | giant gorilla faces that attack rivals |
| Tiptup | circling rings of turtle shells |
| Timber | a roar that sends out a slowing sonic wave |
| Krunch | chases racers down with his jaws |
| Dark Pipsy | thrown wedges of cheese that slow rivals or spin them out |
| Dark Bumper | a mud tornado |
| Conker | exploding nuts |
| Donkey Kong | unlocked by winning every race |

The pitch also mentions dark versions of Diddy and others. Dixie Kong and
Lanky Kong were considered, and the team hoped to get Banjo and Mumbo Jumbo.
If a character fell through, another Kong would take the slot.

## What the demo actually contains

The leaked build matches none of the above. It is a tech demo built on
Climax's in-house engine, which was codenamed **"Metallica"** (the XBE's debug
path is `C:\Projects\metallica\code\Output\xbox\final\Metallica\MetallicaF.exe`).
In the demo, Diddy Kong rides animals, mainly a rhino (the rhino model was
reused from another project), around desert and jungle terrain. Much of the
engine and data is left over from a different Climax project; see
[UNUSED.md](UNUSED.md).

### Executable facts

| | |
|---|---|
| File | `default.xbe`, SHA-1 `c361f295cfaf924a733a1fa09dbd9deaab8040d3` |
| Internal title | `MetallicaF` (title ID `FEEDFEED`, i.e. a dev placeholder) |
| Link date | 2004-07-09 23:22:27 UTC |
| Disc file dates | 2004-11-19 |
| Signing | debug/dev keys (the entry point is XOR'd with the debug key) |
| XDK | 1.0.5659 (QFE 1) |
| Build config | `final` (optimised, but with the debug HUD, tweak vars and profiler built in) |

### Bugs found in the code

- **Only one small-projectile effect at a time.** `Effects_SpawnSmallProjectile`
  looks through 128 effect slots for a free one (or the one closest to
  dying), but never advances its pointer: it checks the first slot 128 times
  and always reuses it. Every new small projectile restarts the same effect.
- **Turret collar model.** `cTurretBlueprint::LoadModels` stores the collar
  and mount models in the same field, so the collar is loaded and lost (see
  [UNUSED.md](UNUSED.md#weapons-archiveimpweapons)).
- **Music file name ignored.** `cSoundObjectStream::Load` replaces the file
  name the script asked for with `d:\Sound\music\ddkr2.wma` (see
  [UNUSED.md](UNUSED.md)).
- **AI direction steering uses x twice.** In direction mode,
  `cCerebellum::UpdateSteering` builds the heading as (x, 0, x) from the
  stored direction (+0x74), instead of (x, 0, z). The z value (+0x7C) is only
  added once as a bias and then cleared. Nothing in the demo calls
  `SetSteerDirection`, so the AI never uses this mode.
- **Time of day frozen.** `cGameTimeManager::Update` sets the clock to 14.0
  every frame, so the start times and day cycle the level scripts ask for
  never happen (see
  [UNUSED.md](UNUSED.md#the-day-cycle-is-switched-off)).
