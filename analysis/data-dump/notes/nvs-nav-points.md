# `.NVS` — map navigation points (walkable grid)

Per-map AI/navigation point cloud. Reversed 2026-08 well enough to use as a
**source of guaranteed-walkable coordinates**; several tail fields remain
`[G]`.

## Files

66 files, one per map (`TEMPLEA.NVS` 26 156 B, `TEMPLEB.NVS` 11 372 B, …).
A tiny companion `.l2n` file sits next to each NVS observed so far (temples)
— "leaves→nav"? `[G]`.

## Format

```
[u32 magic = 0xFFFFFD66]
[u32 count1]        // TEMPLEA 1011, TEMPLEB 442 — purpose unknown [G]
[u32 count2]        // TEMPLEA  817, TEMPLEB 355 — number of nav records [C]
[count2 × 32-byte records]      // (filesize-12) == count2*8 floats, exact [C]
```

Record = **8 × f32**; the first three are the position in *map-local*
coordinates:

| off | meaning |
|---|---|
| 0,4,8 | x, y, z (local units; **y = up**) `[C]` |
| 12..28 | five floats: observed values 0.0 / NaN patterns — flags or links `[G]` |

Grid spacing is **128 local units** between neighbours (both temples).

## Coordinate relation to world space `[C]`

**world = local × 16**, same axis order (x,y,z; **y up**). Verified:

- every `.BOL` object position ÷16 lands inside its map's NVS bounding box,
  with exact extreme matches (e.g. TEMPLEB monster M029 y −30707 → −1919.2 vs
  nav min −1920);
- BSP vertices and entity-lump light origins occupy the same local ranges
  ([bsp-level-geometry.md](bsp-level-geometry.md));
- placed quest items sit within ~34–120 local units of a nav point, typically
  ~90 above the floor point — the one exception (the Serpent Idol, 132+
  units off-grid inside a recess) is exactly the placement that is broken;
  see [`../../../serpent-idol-fix/README.md`](../../../serpent-idol-fix/README.md).

## Uses

- Picking safe relocation coordinates for placed objects: snap onto a nav
  xyz×16.
- Sanity-checking any geometry edit: nav points must stay walkable/clear.

## Reader code (not yet located)

No dedicated loader function has been tagged in the corpus yet. Candidates:
`scenload_c/LoadTerrainBsps_` / `LoadTerrainNavPnts_` /
`AdjustTerrainNavPnts_` (terrain-flavoured), and the `.l2n` reader. Finding the
nav consumer would confirm the meaning of count1 and the five tail floats.

## Axis and origin correction (2026-12-22)

**y is UP** (x and z are horizontal). Evidence: 282 of 355 TEMPLEB nav points sit exactly 68 local
units above a floor when measured along -y; the engine adds head height to component [1]; the
object grid (`AddOList_`) indexes cells by [0] and [2]. Earlier versions of these notes said z.

BOL/NVS/BSP positions are relative to their dungeon segment. Runtime world position =
`[_bspListBSP[seg] 0x605170 + seg*4] + 0x118EC` (3 floats) + local * 16 (`Bsp2WorldTrans_` 0x458DB4;
`LoadBspObjects_` adds the same origin). `seg` is **1-based** in the load order of
`LoadSpokeSegment_` (map 2: TEMPLEB = 1, TEMPLEA = 2).
