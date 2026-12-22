# `.BSP` — level geometry container

Status: **container + 3 of ~15 lumps identified** (2026-08). Enough to locate
geometry around a known point; not yet enough to rebuild/edit brushes safely.
Companion to [bol-tol-object-placement.md](bol-tol-object-placement.md) and
[nvs-nav-points.md](nvs-nav-points.md).

## Files

72 `.BSP`: one per dungeon sub-map (`templea.bsp` 2 426 712 B, `templeb.bsp`
1 599 248 B, …), plus `models/monster/*.bsp` vehicle models which go through a
different loader (`CreateBSPFile_`). Loaded by name via `"%s.bsp"`
(string @ `0x1a6fac`; error "DEEP6: Unable To Load BSP %s" @ `0x1a6fb4`,
"Unable To Complete BSP %s" @ `0x1a9d70` — the latter from
`bspfile_c/FreeBSPFile_`, i.e. a post-load fixup pass).

Engine code: `analysis/decompiled/auto/bspfile_c/` (auto-decompiles are rough
— prefer `analysis/disasm/bspfile_c/*.asm`) plus physics consumers
`bsp_phys_c/`, `collide_c/`, `wcoll_c/`, `smcoll_c/`, `obj_phys_c/`.

## Header `[C]`

```
[u32 version = 28]
[15 × (u32 offset, u32 length)]     // lump directory; data starts at 0x7C
```

Lump indices are stable between templea and templeb (verified end-to-end
containment; empty lump 2 in both).

### templeb.bsp lump map

| # | offset | length | identified |
|---|---|---|---|
| 0 | 0x0182c10 | 15102 | **entity text** (see below) |
| 1 | 0x000007c | 57040 | **planes**: 2852 × 20 B `(f32 nx,ny,nz,dist, u32 type)` — all normals unit-length `[C]` |
| 2 | — | 0 | empty |
| 3 | 0x001a1fc | 200532 | **vertices**: 16711 × f32 xyz (local units, **y up**) `[C]` |
| 4 | 0x017c710 | 25855 | semi-printable — texture/material names? `[G]` |
| 5 | 0x004b150 | 90168 | **render nodes**: 3757 × 24 B `(i32 planenum, i16 children[2], s16 bbox[6], u16 firstface, u16 numfaces)` `[C]` |
| 6 | 0x0061188 | 344656 | floats with many ±0.5/±1.0 patterns — texinfo? `[G]` |
| 7 | 0x00b53d8 | 244080 | ? (12204 × 20 B fits face count from model header — likely **faces**) `[I]` |
| 8 | 0x016020c | 115970 | ? |
| 9 | 0x00f0d48 | 73312 | **clipnodes** (collision): 9164 × 8 B; two hull trees rooted at 0 and 4830 `[C]` |
| 10 | 0x000df4c | 49840 | **leaves**: 1780 × 28 B Quake `dleaf_t` (`i32 contents`, `-2` solid / `-1` empty / `-3` water) `[C]` |
| 11 | 0x0102ba8 | 29140 | u16 index runs — marksurfaces/leaf-face lists `[G]` |
| 12 | 0x0142780 | 118968 | **edges**: 29742 × 2×u16 vertex indices `[C]` |
| 13 | 0x0109d7c | 231940 | **surfedges**: 57985 × signed i32 edge indices `[C]` |
| 14 | 0x015f838 | 2516 | **models**: 37 × 68 B (f32 bounds+origin, hull roots incl. clipnode roots 0/4830 for model 0, visleafs 1186, firstface/numfaces) `[C]` |

(templea.bsp same indices; lengths differ. Regenerate both maps with a 20-line
Python read of the header.)

## Coordinate space `[C]`

BSP contents (vertices, light origins, nav points) are in **map-local units;
world = segment origin + local × 16**, y up. Local bounds for templeb: x −6240..768,
y −1984..96, z −496..4640 (vertex dump; matches NVS/BOL÷16 ranges).

## Collision: clipnodes and the two hulls `[C]` (2026-08 addendum)

Lump 9 is a Quake-style CLIPNODE array (`[i32 planenum, i16 child,
i16 child]` × 8 B; templeb has 9164). Model records reference TWO tree roots:
**small hull root = 0, large hull root = 4830** — tall races collide against
the large hull (this is the mechanism behind "too tall to fit" spots).
Walk convention (verified against contents): `side = n·p − d`;
`side<0 → children[1]`, else `children[0]`; negative child = contents directly
(`-2` solid, `-1` empty; no water in clip hulls). Render nodes (lump 5,
24-byte stride) use leaf refs as `−child−1` with the same side order.
Clipnode trees reference the shared plane array, but NOT every render plane
(e.g. plane 932 exists only in the render tree).

## Entity text lump `[C]`

Lump 0 is plain ASCII, Quake-style:

```
{ "classname" "worldspawn" "worldtype" "0" }
{ "model" "*1" "d6flags" "0" "d6rotz" "0" "d6roty" "0" "d6rotx" "0"
  "d6entid" "1" "d6maxmove" "160" "d6axis" "1" "d6type" "1"
  "classname" "func_door" }
{ ... "origin" "-1048 -1589 2690" "classname" "light" ... }
```

templeb counts: 1 worldspawn, 36 func_door, 100 light. Doors carry
`d6maxmove` (travel distance), `d6axis`, `d6type`, `d6entid` (matches the
Swit/link ids used by trigger scripts). No item/monster entities — those come
exclusively from `.BOL`.

## Companion per-map files (inventory-level only)

Extensions observed on disk / in strings (@ `0x1a9c88` etc.):
`.ls` (large, per-map; lightmaps or surface data `[G]`), `.lss`,
`.lf` / `.lfs` (identical sizes — duplicate copies `[G]`), `.lgt` ("DEEP6:
Trigger Link Error On Event <%s>" nearby suggests lights+links `[G]`),
`.rgb`, `.twd` texture wad ("DEEP6: Unable To Load TWAD %s" @ `0x1a9d50`),
`.l2n`. None decoded; treat as coupled outputs of the lighting pipeline when
editing geometry (see caveat below).

## Caveats for editing

- Unknown whether any load path validates the BSP; no checksum string seen on
  these paths (unlike D6SMIT files) `[I]`.
- Geometry edits shift leaf/light references: the `.ls/.lf/.lgt` family is
  indexed by surface/leaf and would need regenerating or may render wrong.
- The auto-decompiles for bspfile_c are heavily garbled (register reuse);
  work from `analysis/disasm/bspfile_c/*.asm`.

## Axis and origin correction (2026-12-22)

**y is UP** (x and z are horizontal). Evidence: 282 of 355 TEMPLEB nav points sit exactly 68 local
units above a floor when measured along -y; the engine adds head height to component [1]; the
object grid (`AddOList_`) indexes cells by [0] and [2]. Earlier versions of these notes said z.

BOL/NVS/BSP positions are relative to their dungeon segment. Runtime world position =
`[_bspListBSP[seg] 0x605170 + seg*4] + 0x118EC` (3 floats) + local * 16 (`Bsp2WorldTrans_` 0x458DB4;
`LoadBspObjects_` adds the same origin). `seg` is **1-based** in the load order of
`LoadSpokeSegment_` (map 2: TEMPLEB = 1, TEMPLEA = 2).
