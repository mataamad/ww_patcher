# Game data dump

Structured dump of the Wizards & Warriors game **data** — the lookup tables, string table, and
per-level arrays — plus a full census of every file in the install. Companion to
`analysis/scripts-dump/` (the dialogue PAKs). None of the output is in this repo; the commands below make it from your own game files.

**Everything here is regenerable** (read-only, stdlib-only):

```
python scripts/dump-data.py census        # -> manifest/ (one TSV per file type) + INDEX.tsv
python scripts/dump-data.py table --all    # -> tables/<NAME>/ (decoded lookup tables)
python scripts/dump-data.py levels         # -> levels/<fam>/NN.tsv (per-level arrays)
```

Canonical source = the **pristine** install `C:\Games\Wizards and Warriors` (the `- Copy` dir holds
our patched exes + modified PAKs + saves, so it is not canonical). Each source file's sha256 is in
the manifest, so a decode is reproducible and edition-diffable.

## Two tracks

* **Track A — decoded:** structured tables → TSV (`tables/`, `levels/`). Decompile-first:
  each format comes from the engine loader in the Ghidra corpus, recorded in `scripts/data_schemas.py`
  with a per-table `schema.md`.
* **Track B — inventory only:** `manifest/` is a per-file-type census (path, size, sha256, format,
  tier, loader) of **all 11,070 files (~1.37 GB)**. Bulk media (WAV 523 MB, MDL 249 MB, movie, …) is
  recorded by hash, never copied into the repo.

## Layout

```
manifest/
  INDEX.tsv           per-type rollup (files, bytes, tiers) sorted by size — the map
  <EXT>.tsv           one manifest per file type (DAT, BMP, WAV, MDL, BSP, …)
tables/
  D6STRING/strings.tsv    indexed string table — 1866 strings (100% coverage) ✅
  D6ITEM/  D6MONS/  D6NPC/  D6HELM/  D6PROP/  ...   records.tsv + schema.md
levels/
  boun/ swit/ trap/ trig/   NN.tsv per level (container confirmed; fields pending)
notes/
  <format>.md         per-format reversing notes
  bol-tol-object-placement.md   placed items/monsters/props (TEMPLEB.BOL, SPOKE00.TOL, …)
  nvs-nav-points.md             per-map walkable nav grid; world = local × 16
  bsp-level-geometry.md         .BSP container: header/lump dir, planes/verts/entity lumps
```

## Tiers (from the census)

| Tier | Files | Size | Handling |
|---|--:|--:|---|
| 1 lookup-table | 11 | 0.5 MB | **decode → commit** (`tables/`) |
| 2 level-array | 78 | 0.5 MB | Boun/Swit/Trap/Trig decoded; Link/Spec census-only (stride TBD) |
| 3 config-text | 13 | 0.1 MB | copy/annotate (`config/`) |
| 4 dialogue-pak | 2 | 0.5 MB | done in `analysis/scripts-dump/` |
| 5 geometry/media/other | 10,956 | ~1.36 GB | **inventory only** (manifest by hash) |
| runtime-save | 10 | 5.5 MB | save state — never committed as game data |

## Status

- ✅ **Census** — every file inventoried, split by type under `manifest/`.
- ✅ **Lookup tables, decoded 100% coverage** (named fields from the loaders + lossless `raw` hex
  column; see each `tables/<NAME>/schema.md`):
  - `D6STRING` — indexed string table, 1866 strings.
  - `D6ITEM` (857 items), `D6MONS` (372 monsters), `D6MONSND` (120), `D6NPC` (137), `D6HELM` (384),
    `D6PROP` (238) — fixed-stride record tables, key fields named, [I]/[G] regions preserved in `raw`.
  - `D6TREAS` (236), `D6TRLIST` (62) — count-header containers confirmed; fields pending loader RE.
- ✅ **Level arrays** (Boun/Swit/Trap/Trig) — container `[u32 count][records]` confirmed across all
  13 files/family; records emitted boundary-correct (u16 columns). Fields = follow-up; Link/Spec
  await their true stride (census-only).
- ℹ️ **D6WORLD.DAT is NOT a static table** — it's world **save state** (`LoadWorldGameData_` reads it
  as serialized world globals, exactly 5416 B); reclassified `runtime-save`, see `notes/`.

## Follow-up (documented, not yet done)
Per-record field names for the level arrays + D6TREAS/D6TRLIST (needs the segment loader);
D6ITEM modifier/requirement blocks; D6MONS combat-stat block (0x6C–0x9F); Link/Spec stride.
