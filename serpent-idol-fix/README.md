# Serpent Temple: characters stuck in the flooded tunnel — analysis + fix

The snake figurine needed for the library sockets lies past a flooded tunnel that characters can
get stuck in. **Fix: limit the height used by the movement check** for party members on this map
([`scripts/apply-serpent-height.py`](../scripts/apply-serpent-height.py)), part of the normal build. No game data is edited and it works on existing saves.

Status: **works in-game (2026-12-22):** the owner took a six-character party up and down the slope and
through the whole tunnel. On the same build with the fix switched off they
got stuck on the slope and never got past it, in two runs. Moving the idol was tried first and dropped, because the sticking
point is before the place it was moved to.

File format notes are in
[`../analysis/data-dump/notes/`](../analysis/data-dump/notes/)
(`bol-tol-object-placement.md`, `nvs-nav-points.md`, `bsp-level-geometry.md`).

---

## 1. Where the figurine actually lives

- The item is **D6ITEM id 113 "Serpent Idol"** ("?Small Figurine?") —
  `analysis/data-dump/tables/D6ITEM/records.tsv`. Needed for the library's
  fifth socket (`wizards_and_warriors.txt`: *"Use the snake figurine on the
  fifth socket"*); found *"jump into the water ... follow the right way ...
  find another figurine with the shape of a snake"* — i.e. the flooded
  backdoor area at the bottom of the temple.
- The Serpent Temple = **TEMPLEA + TEMPLEB** maps (dungeon case table in
  `d6spoke_c/LoadSpokeSegment_.asm` @`0x483004`: town 2 → TEMPLEB+TEMPLEA;
  name strings @ `0x5c5874..`). Community maps confirm 3 levels; TEMPLEB is
  the lower map.

## 2. How world objects are placed (new RE result)

Per-dungeon object placements live in **`<MAP>.BOL`** files (53 in the
install). Loader `scenload_c/LoadBspObjects_` @ `0x4d6f98`
(`sprintf(name,"%s.BOL",map)` — fmt @ `0x5c7768`; sibling
`LoadTerrainObjects_` @ `0x4d6b3c` loads `<SPOKEnn>.TOL` for wilderness maps,
same record format):

- file = `[0x40-byte header][count-1 records × 0x40]` (header dword0 =
  slots, so records = slots−1);
- record dword0 = ASCII tag: `'I'|'M'|'P' + 3 ASCII digits` = type + D6ITEM /
  D6MONS / D6PROP id (`'I'` → fn @ `0x4d5880`, `'M'/'N'` → `0x4a42d0`,
  `'P'` → `0x4d5db4`);
- bytes 4..19 = float32 x,y,z,w **position**; byte 20 flag; float@24 yaw-ish
  payload (336.0 on the idol); rest zero.

The only Serpent Idol placement in all 53 BOLs (+3 TOLs) is
**TEMPLEB.BOL offset `0x7C0`**: `I113` at world
`(-69120.5, -22510.5, 4351.5)`.

## 3. Coordinates: world vs map-local (new RE result)

- **local = world / 16**, same axis order. Confirmed three ways: every BOL
  object ÷16 lands inside its map's nav-point bounding box (exact extreme
  matches: monster M029 y=-30707 → local -1919.2 vs nav min -1920);
  `TEMPLEB.NVS` nav points sit at 128-local-unit grid spacing; the BSP entity
  lump light origins are in the same local space.
- **Nav points**: `<MAP>.NVS` = magic u32, two u32 counts (442/355 for
  TEMPLEB), then count2 × 8-float records (xyz first). Walkable/AI grid.
- **BSP entity lump identified**: last lump of `templeb.bsp` @ `0x182c10`
  (15102 B) is Quake-style text entities (`worldspawn`, 36× `func_door` with
  `d6maxmove`/`d6entid`, 100× `light` with `origin`). Header layout reversed:
  u32 version (=28) + 15 lumps × (u32 offset, u32 size); planes lump @
  `0x7c` (2852 × 20 B), vertex lump @ `0x1a1fc` (16711 verts).

## 4. Why characters get stuck (rewritten 2026-12-22)

**y is UP** (x and z are horizontal); earlier versions of these notes said z.

Owner's report: the character sticks under water, trying to get out of the tunnel.

- World movement goes through `world_move_` `0x52B014`. For creatures it also tests the vertical
  line from the feet to feet + **model height** (entity `+0x5C`, `0x6283CC + idx*0x2A8`, world units; set
  from the model by `CalcModelHeight_`). If that touches solid it tries to slide, else cancels the move.
- Measured clear height on collision hull 0: 136 local units in the upper tunnel, about 96 (1536 world) at
  the sides of the slope up from the deep tunnel (x -3850..-4050) and 108 in its middle.
- The idol itself is at local (-4320, -1407, 272), on a mound past that slope.
- Not a cause: dead slimes. The body test (`ObjectCollision_f_`) skips creatures whose state
  `0x62857A` is above 2. A living one does block.

**It is not about race.** `InitPCToMonster_` `0x49796C` sets every party member to a fixed 1536 world
(96 local); a live party of human, elf (male and female) all read exactly that. Only polymorph and a network
equip message replace it with the model's own height (`PolymorphMonsterModel_` `0x49AA98`).

| run ([logs](logs/)) | furthest up the slope | times across x -3960 |
|---|---|---|
| fix on | -4504 (idol cave) | 10 |
| fix off, run 1 | -3948 | 0 |
| fix off, run 2 | -3948 | 0 |

Stuck point without the fix: local (-3948, -1599, 844..884), 1 unit above the floor, two different
characters. So hugging the floor does **not** get you through.

**Cause not found.** What is known: with the fix off everybody stops at the same x and the same level
(feet y -1600, head -1504) across the whole width of the tunnel, and lowering the height lets them through.
Earlier versions of these notes blamed the ~96 unit gap. That does not hold up:

- the middle of the slope has 108 units, yet it was refused there too;
- [`replay/replay.c`](replay/replay.c) runs the exe's own movement code over the real `templeb.bsp`. At full
  height it climbs past x -3947 every time (60 of 60 runs: 5 speeds, 4 vertical speeds, 3 z positions).

The replay leaves out world objects, creatures and rotating objects (`GatherRotObjects_` `0x569BE0`,
`ObjectCollision_f_`), so the blocker is probably one of those or some live state. Unproven lead: the
visible water surface is at y -1504.25, level with the head at the stopping point. None of the 36 `func_door`
models is near there. To settle it, stand at the stuck point and trace those calls in the running game.

## 5. The fix

Detour at the routine's entry. For party members (entity 0..5) on map 2 the height is limited to 1280
world (80 local) while the routine runs, then restored. A polymorphed character gets the same limit.

Checked offline by running the patched code in the replay: on map 2 a party member of 1536 moves exactly as the
original code moves one of 1280 (12 of 12 paths), the height is back afterwards, and map 3, a monster
slot and an already shorter character move exactly as in the original.

The normal build does nothing else. The test build (`LOG = True`) also logs to `debug.log`, positions in temple-local units:

```
D6T height pc1 = <world> world, <local> local (ids <+0x18> <+0x1A> model <+0x130>)
D6T blocked pc1 h<real height> from x y z want x y z got x y z hit <code>
```

`hit` 0 = the map (or a door/prop), `2000xxxx` = creature slot xxxx (hex).

### Seen once: wedged on the slope

In the first session one character stopped at local (-3953, -1568, 864): floating level, 29 units above the
floor, head touching the ceiling where it slopes down. The owner could not look down to dive, and it was
fine after a reload, so it was put down to a view glitch and not pursued. The glitch's cause is unknown; it
followed an F11 and an F12, so if it comes back, check those first.

## 6. Try it

Play with the merged build, or build the [teleport](../teleport/README.md) version to get there quickly: F7 (first entry,
"BEFORE THE TIGHT SPOT"), F11, F12 to remove the slimes, then go up the slope.

### Fallback not taken: enlarging geometry

Editing the BSP brushes (planes lump @ `0x7c`, verts @ `0x1a1fc`, lump dir
layout in §3) to widen the recess is possible but much higher risk (lightmap
and leaf references move with brush edits). The height limit avoids it.
