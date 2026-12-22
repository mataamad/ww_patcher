# `.BOL` / `.TOL` — placed world objects (items, monsters, props)

Per-map **object placement lists**: every item lying in the world, every
hand-placed monster spawn, every scenery prop. This is the file you edit to
move/relocate a pickup (see [`../../../serpent-idol-fix/README.md`](../../../serpent-idol-fix/README.md)
for a working example) — not the dialogue scripts and not the BSP.

Reversed 2026-08 from the loaders; confidence tags per repo convention.

## Files

| Family | Naming | Count in install | Loaded for |
|---|---|---|---|
| `.TOL` | `SPOKE00.TOL`, `spoke03.tol`, `spoke11.tol` | 3 | wilderness "spoke" maps (town numbers 0, 3, 11) |
| `.BOL` | `<MAP>.BOL` e.g. `TEMPLEA.BOL`, `CRYPTB.BOL` | 53 | all indoor/dungeon maps |

Both share one binary format. Case-insensitive filenames; a stray
`pyramb_old.bol` exists in the install (leftover, unreferenced).

## Format `[C]`

```
[u32 slotCount]
[slotCount × 0x40-byte records]     // records used = slotCount - 1
```

Record layout (`LoadBspObjects_`; offsets in bytes):

| off | type | meaning |
|---|---|---|
| 0   | char[4] | **ASCII tag**: type letter + 3 decimal digits (the object id) |
| 4   | f32 x,y,z,w | **position** in *world* units (world = local × 16, see [bsp-level-geometry.md](bsp-level-geometry.md)) |
| 0x14 | u8 | flag (passed to spawner; seen 0/±) |
| 0x18 | f32 | payload, likely yaw angle degrees (336.0 on TEMPLEB's idol) `[G]` |
| 0x10.. | — | secondary block starting at 0x10 handed to the spawner |
| 0x20 | u8 | monster-only extra param (monster branch passes `rec[0x20]`) |

Tag letters `[C]` (dispatch @ `0x4d7104`–`0x4d7123`):

| Letter | Value | Spawner | Id namespace |
|---|---|---|---|
| `'I'` | 0x49 | fn @ `0x4d5880` | D6ITEM id (1-based) |
| `'M'` | 0x4D | fn @ `0x4a42d0` | D6MONS id |
| `'P'` | 0x50 | fn @ `0x4d5db4` | D6PROP id |

(Dispatch: `< 0x49` skipped; `'I'`; `< 0x4D` skipped; `'M'`; `'P'`; anything
else skipped. No `'N'` handler.)

Example — the Serpent Idol placement (whole game: exactly one):

```
TEMPLEB.BOL @ 0x7C0:  "I113"  f32(-69120.5, -22510.5, 4351.5, 0.0)  ... f32 336.0 @0x18
```

## Loaders (where in the assembly)

All in `scenload.c` (disassembly: `analysis/disasm/scenload_c/`):

- **`LoadBspObjects_`** @ `0x4d6f98` (size 937) — dungeon maps. Called once
  per sub-map slot from the per-town init sequence in
  `analysis/disasm/d6spoke_c/LoadSpokeSegment_.asm` (the spoke-init code), call sites `0x483a1f` … `0x483c60`.
- **`LoadTerrainObjects_`** @ `0x4d6b3c` (size 655) — wilderness `.TOL`
  variant, called @ `0x4839f0`; followed by call to `0x4d7344` (unidentified
  sibling, next function after `LoadBspObjects_`).
- Both: `fopen(name,"rb")` via helper `0x5aab14` (mode string `"rb"` @
  `0x5c7560`), `fread(buf,0x40,1,f)` helper `0x5aaf56`, `fclose` `0x5aade6`,
  messages through `sprintf` `0x5ab186` into log buffer `0x628270`, fatal exit
  `0x438d40`.
- Filename construction: dungeon names are plain stems ("TEMPLEA") copied onto
  the stack from string table `0x5c5874`–`0x5c592b`; extension appended via
  `"%s.BOL"` @ `0x5c7768`. `.TOL` suffix appended from `".TOL"` @ `0x5c5850`.

### Which maps load which BOLs `[C]`

Jump table `CS:[townNum*4 + 0x483004]` (townNum = `[0x5d27dc]`, 0..12):

| Town # | Target | Sub-maps / action (slot order) |
|---|---|---|
| 0, 3, 11 | `0x4839e2` | `SPOKEnn.TOL` via `LoadTerrainObjects_` |
| 1 | `0x4839ff` | CRYPTA, CRYPTB |
| 2 | `0x483a39` | TEMPLEB, TEMPLEA |
| 4 | `0x483a70` | SHURU |
| 5 | `0x483a93` | MINESA, MINESB, MINESC, MINESD |
| 6 | `0x483afc` | OGREA, OGREB, OGREC |
| 7 | `0x483b4b` | DRAGONA, DRAGONB, DRAGONC |
| 8 | `0x483b97` | LICHA, LICHB |
| 9 | `0x483bd0` | SUNKENA, SUNKENB |
| 10 | `0x483c06` | SHRINEA |
| 12 | `0x483c28` | PYRAMA, PYRAMB |

(The t*-prefixed terrain-tile maps — `ttemple.bsp`, `ttoada.bsp`, … — belong
to the outdoor spokes, loaded through the terrain path, not this table.)

### Spawn bookkeeping globals `[C]`

| Address | Meaning |
|---|---|
| `[0x5da974]` | world-object count; hard cap `0x1400` ("MAX_WORLDOBJECTS", str @ `0x5c7624`) |
| `[0x5d280c]` | monster count; cap `0xC8` (str @ `0x5c783c`) |
| `0x91ea98` | worldtag → object lookup, `u32[]`, capacity `0x14F0` entries ("MAX_WORLDTAGS", str @ `0x5c7770`). Indexed by **sequential record position** (slot base from `[slot*4+0x9136b8]` + record index) — *not* by the ASCII id. Encoded value = object index \| type-bit: items `\|0x40000000`, props `\|0x08000000`, monsters `\|0x20000000` |
| `[0x5da98c]` / `[slot*4 + 0x9136b8]` | per-slot state shared between loader halves |
| `[0x6b72d4]` | D6ITEM count (bounds-checks `'I'` ids) |

(The 3-digit ASCII id is passed to the spawners as the D6ITEM/D6MONS/D6PROP
record id; the worldtag lookup is a separate, positional namespace.)

Item spawner detail (`0x4d5880`) `[C]`: validates `1 <= id <= [0x6b72d4]`,
then reads the D6ITEM record as `[0x66e392 + id*284]` (284 = D6ITEM stride;
category u16 @ +0x2C via `sar 16`, rejects category ≥ `0xF0`, error string @
`0x5c7444`). Confirms D6ITEM linkage independently of the file-loader work in
[`../../data/key-functions.md`](../../data/key-functions.md).

Prop special-cases `[C]`: `rec[0x14]>0 && gTownNumber==5` → `AddPropToMineGrup_`
(mine-cart groups); `rec[0x23]!=0` clears obj+0x7D; id 29 with obj+0xA6 high
word != −1 hooks a particle emitter.

No checksum/CRC on `.BOL`/`.TOL` in these paths `[C]` — the TOWNSMIT checksum
strings apply to `D6SMIT%02d.DAT` only.

## Method (how this was found — reusable)

1. Suspected placed objects come from level data, not scripts; scanned the exe
   for filename format strings (`rg` over printable-string dump) → found
   `"%s.BOL"` @ `0x5c7768`, `".TOL"` @ `0x5c5850`, `".ls"/".lss"/".bsp"` @
   `0x1a9c88`.
2. `rg 5c7560` over `analysis/disasm/**` found all readers of the fopen-mode
   buffer → the two loader functions above (already in the Ghidra corpus).
3. Read the real disassembly (`analysis/disasm/scenload_c/*.asm`) rather than
   the rough auto-decompile; decoded the tag dispatch and digit parsing.
4. Empirically validated against pristine install files: header/slot arithmetic,
   tag histograms, and the single `I113` hit across all 53 `.BOL`s.

## Axis and origin correction (2026-12-22)

**y is UP** (x and z are horizontal). Evidence: 282 of 355 TEMPLEB nav points sit exactly 68 local
units above a floor when measured along -y; the engine adds head height to component [1]; the
object grid (`AddOList_`) indexes cells by [0] and [2]. Earlier versions of these notes said z.

BOL/NVS/BSP positions are relative to their dungeon segment. Runtime world position =
`[_bspListBSP[seg] 0x605170 + seg*4] + 0x118EC` (3 floats) + local * 16 (`Bsp2WorldTrans_` 0x458DB4;
`LoadBspObjects_` adds the same origin). `seg` is **1-based** in the load order of
`LoadSpokeSegment_` (map 2: TEMPLEB = 1, TEMPLEA = 2).
