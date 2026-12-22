#!/usr/bin/env python3
"""Dump the Wizards & Warriors game DATA (lookup tables, per-level arrays) into the repo, and take a
full census of every game file. Companion to scripts/dump-scripts.py (which dumps the dialogue PAKs).

Two tracks:
  * census  -- Track B: walk the game dir, hash + sniff EVERY file, classify into tiers, and write
               analysis/data-dump/manifest.tsv. No bytes committed for bulk media; the manifest is
               the record. This is the "find all data packs / lookups" deliverable.
  * table   -- Track A: decode one structured D6*.DAT lookup table into a records.tsv using the
               schema registry (scripts/data_schemas.py), + a --measure byte-coverage report.
  * levels  -- Track A: decode the per-level D6Boun/D6Link/D6Spec arrays.

Decompile-first: each table's record layout comes from the engine loader in the committed Ghidra
corpus (analysis/decompiled/auto/**), recorded in the schema registry with confidence tags. Nothing
is silently dropped -- undecoded tail bytes are emitted as hex so coverage is always visible.

Read-only against the game dir. Stdlib only. Everything regenerable.

Usage:
    python scripts/dump-data.py census                       # -> analysis/data-dump/manifest.tsv
    python scripts/dump-data.py census --game "C:/path"      # override game dir
    python scripts/dump-data.py table D6ITEM --measure       # decode one table (coverage report)
    python scripts/dump-data.py table --all                  # decode every registered table
    python scripts/dump-data.py levels                       # decode Boun/Link/Spec x13
"""
from __future__ import annotations

import argparse
import hashlib
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

OUT = ROOT / "analysis" / "data-dump"

# Canonical PRISTINE install (dump-scripts.py uses the same base path). The "- Copy" dir holds our
# patched exes + modified PAKs (e.g. GMDATA-talonfix) and runtime saves, so it is NOT canonical.
GAME_CANDIDATES = [
    Path("C:/Games/Wizards and Warriors"),
    Path("C:/Games/Wizards and Warriors - Copy"),
]

# ---- tier / format classification -----------------------------------------------------------
# Tier 1 lookup tables (root D6*.DAT "database" files we decode). loader = corpus entry point.
TIER1_TABLES = {
    "D6ITEM.DAT":   "LoadNPCInventory_ / inventory load",
    "D6MONS.DAT":   "monster_c load / MonRec_Load_",
    "D6MONSND.DAT": "monster sound map",
    "D6NPC.DAT":    "npc_c NPC-record load",
    "D6PROP.DAT":   "prop/scenery load",
    "D6HELM.DAT":   "scenload_c/InitHelmData_ / GetHelmData_",
    "D6STRING.DAT": "general string-table reader (skills @0x3C3C)",
    "D6TREAS.DAT":  "traps_c/SetChestTreasure_",
    "D6TRLIST.DAT": "treasure-list index",
}
# Runtime / save-state (looks like data, is NOT static): never committed as 'game data'.
# D6WORLD.DAT is world save state (LoadWorldGameData_ reads it as serialized world globals:
# gWorldClock+gLexiconKeyX+gNpcStopTime[0x140]+gMsgIDNPC[0x280]+WOccupied[0x1000]+gPortalHome[0x40]
# +pc[0xc0]+[0x66e208][0x18]+gPartyI[0x48] = 5416B exactly) -- not a static table.
RUNTIME_FILES = {"D6ARCHIV.DAT", "ROSTER.DAT", "D6WORLD.DAT"}
RUNTIME_DIR_PARTS = {"save", "save - copy"}
# Bulk-media extensions -> inventory only, never raw-commit. Includes model/anim assets
# (MDL/MIP/M3D/SEQ/ANT/FLT/ALF) that dominate models/ + efxgfx/.
MEDIA_EXT = {".BMP", ".WAV", ".MP3", ".OGG", ".AVI", ".MOV", ".RGB", ".P16", ".FNT", ".ICO",
             ".PTR", ".TWD", ".PAL", ".JPG", ".MDL", ".MIP", ".M3D", ".SEQ", ".ANT", ".FLT",
             ".ALF", ".TOM", ".TOL", ".TMR"}
# Level-geometry family -> Tier 5 (asset), inventory only for now (BSP decode is future work).
GEOMETRY_EXT = {".BSP", ".LSS", ".LGT", ".LFS", ".LF", ".LS", ".L2N", ".NVS", ".NAV", ".LM"}
DIALOGUE_PAK = {"GMDATA.PAK", "NPCDATA.PAK"}
CONFIG_EXT = {".INF", ".INI", ".TXT", ".KBD", ".DOC"}

MAGIC = [
    (b"BM", "BMP"),
    (b"RIFF", "RIFF/WAV"),
    (b"MZ", "PE/EXE-DLL"),
    (b"ID3", "MP3"),
    (b"PK\x03\x04", "ZIP"),
    (b"\x89PNG", "PNG"),
    (b"GIF8", "GIF"),
]


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sniff(path: Path, head: bytes) -> str:
    for sig, name in MAGIC:
        if head.startswith(sig):
            return name
    return path.suffix.upper().lstrip(".") or "?"


def classify(rel: Path, name: str) -> tuple[str, str]:
    """Return (tier, loader/notes)."""
    lower_parts = {p.lower() for p in rel.parts[:-1]}
    if name in RUNTIME_FILES or lower_parts & RUNTIME_DIR_PARTS or name.lower().startswith("game0"):
        return "runtime-save", "world/party save state (save-load docs)"
    if name in DIALOGUE_PAK:
        return "4-dialogue-pak", "done: analysis/scripts-dump/ (dump-scripts.py)"
    if name in TIER1_TABLES:
        return "1-lookup-table", TIER1_TABLES[name]
    base = name.upper()
    LEVEL_FAM = {
        "D6BOUN": "per-level boundaries/collision", "D6LINK": "per-level links/portals",
        "D6SPEC": "per-level special/scripted events", "D6SWIT": "per-level switches",
        "D6TRAP": "per-level traps", "D6TRIG": "per-level triggers",
    }
    for stem, desc in LEVEL_FAM.items():
        if base.startswith(stem):
            return "2-level-array", desc
    if base.startswith("D6SMIT") or base.startswith("D6MAGE") or base.startswith("D6TMPL") \
            or base.startswith("D6PAWN") or base.startswith("D6DOJO"):
        return "1-lookup-table", "per-guild/shop table (SMIT=smithy etc.)"
    ext = path_suffix(name)
    if ext in CONFIG_EXT:
        return "3-config-text", "config / text"
    if ext in GEOMETRY_EXT:
        return "5-geometry", "level geometry/map asset (inventory only)"
    if ext in MEDIA_EXT:
        return "5-media", "bulk media asset (inventory only)"
    if base.startswith("D6") and ext == ".DAT":
        return "1-lookup-table", "UNTRIAGED D6*.DAT -- inspect loader"
    return "5-other", ""


# Windows reserved DOS device names -- a file literally named e.g. "PRN.tsv" resolves to the printer
# device, so git/other tools can't open it. Game files use some of these as extensions (.PRN).
_WIN_RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)),
                 *(f"LPT{i}" for i in range(1, 10))}


def _safe_ext_filename(ext: str) -> str:
    return f"{ext}_" if ext.upper() in _WIN_RESERVED else ext


def path_suffix(name: str) -> str:
    i = name.rfind(".")
    return name[i:].upper() if i >= 0 else ""


def resolve_game(arg: str | None) -> Path:
    if arg:
        p = Path(arg)
        if not p.is_dir():
            sys.exit(f"error: --game '{p}' is not a directory")
        return p
    for c in GAME_CANDIDATES:
        if c.is_dir():
            return c
    sys.exit("error: no game dir found; pass --game")


# ============================ census (Track B) ============================
def cmd_census(args) -> int:
    game = resolve_game(args.game)
    rows = []
    for path in sorted(game.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(game)
        try:
            with open(path, "rb") as fh:
                head = fh.read(16)
            size = path.stat().st_size
            digest = sha256_of(path)
        except OSError as e:
            rows.append((str(rel).replace("\\", "/"), "?", "?", "?", "ERROR", "?", str(e)))
            continue
        fmt = sniff(path, head)
        tier, loader = classify(rel, path.name)
        rows.append((str(rel).replace("\\", "/"), str(size), digest, path_suffix(path.name).lstrip("."),
                     fmt, tier, loader))

    # Split into one manifest per file type (extension). Files with no extension -> NOEXT.tsv.
    from collections import defaultdict, Counter
    HDR = "relpath\tsize\tsha256\text\tformat\ttier\tloader_or_notes\n"
    mandir = OUT / "manifest"
    if mandir.exists():
        for old in mandir.glob("*.tsv"):
            old.unlink()                       # clear stale per-type files (extensions can vanish)
    mandir.mkdir(parents=True, exist_ok=True)
    by_ext: dict[str, list] = defaultdict(list)
    for r in rows:
        key = (r[3] or "NOEXT").upper()
        by_ext[key].append(r)
    for ext in sorted(by_ext):
        fname = _safe_ext_filename(ext)               # avoid Windows reserved device names (PRN, CON, …)
        with open(mandir / f"{fname}.tsv", "w", encoding="utf-8", newline="\n") as fh:
            fh.write(f"# game data census (type={ext}) -- source: {game}\n")
            fh.write("# regenerate: python scripts/dump-data.py census\n")
            fh.write(HDR)
            for r in sorted(by_ext[ext]):
                fh.write("\t".join(r) + "\n")

    # INDEX.tsv: per-type rollup (count, bytes, tiers seen) — the map into the split manifests.
    tiers = Counter(r[5] for r in rows)
    total_bytes = sum(int(r[1]) for r in rows if r[1].isdigit())
    idx = OUT / "manifest" / "INDEX.tsv"
    with open(idx, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(f"# per-type manifest index -- source: {game}\n")
        fh.write(f"# {len(rows)} files, {total_bytes/1e6:.1f} MB total. regenerate: python scripts/dump-data.py census\n")
        fh.write("type\tfiles\tbytes\ttiers\n")
        for ext in sorted(by_ext, key=lambda e: -sum(int(x[1]) for x in by_ext[e] if x[1].isdigit())):
            grp = by_ext[ext]
            tb = sum(int(x[1]) for x in grp if x[1].isdigit())
            seen = ",".join(sorted({x[5] for x in grp}))
            fh.write(f"{ext}\t{len(grp)}\t{tb}\t{seen}\n")

    print(f"[census] {len(rows)} files, {total_bytes/1e6:.1f} MB -> {mandir}/ ({len(by_ext)} types)")
    print(f"    index -> {idx.relative_to(ROOT)}")
    for tier in sorted(tiers):
        tb = sum(int(r[1]) for r in rows if r[5] == tier and r[1].isdigit())
        print(f"    {tier:<16} {tiers[tier]:>5} files  {tb/1e6:>8.1f} MB")
    return 0


# ============================ table decode (Track A) ============================
def cmd_table(args) -> int:
    import data_schemas as S
    game = resolve_game(args.game)
    names = list(S.SCHEMAS) if args.all else [args.name]
    if not names or names == [None]:
        sys.exit("error: pass a table NAME or --all (registered: " + ", ".join(S.SCHEMAS) + ")")
    rc = 0
    for name in names:
        if name not in S.SCHEMAS:
            print(f"  skip {name}: not registered")
            rc = 1
            continue
        rc |= decode_table(game, name, S.SCHEMAS[name], args.measure)
    return rc


def decode_table(game: Path, name: str, schema: dict, measure: bool) -> int:
    src = game / f"{name}.DAT"
    if not src.exists():
        print(f"  {name}: source {src} missing")
        return 1
    data = src.read_bytes()
    if schema.get("kind") == "strtab":
        return decode_strtab(name, data, schema, measure)
    if schema.get("kind") == "countrecs":
        return decode_countrecs(name, data, schema, measure)
    header = schema.get("header", 0)
    stride = schema["stride"]
    fields = schema["fields"]              # list of (off, kind, fname)
    body = data[header:]
    count = schema.get("count")
    if count is None:
        count = len(body) // stride
    tdir = OUT / "tables" / name
    tdir.mkdir(parents=True, exist_ok=True)
    tsv = tdir / "records.tsv"
    used = bytearray(len(body))
    ibase = schema.get("index_base", 0)                # engine record index of the first body record
    raw = schema.get("raw", False)                     # append the full record as hex (lossless)
    idx_name = schema.get("index_name", "idx")
    with open(tsv, "w", encoding="utf-8", newline="\n") as fh:
        cols = [idx_name] + [f[2] for f in fields] + (["raw"] if raw else [])
        fh.write("\t".join(cols) + "\n")
        for i in range(count):
            base = i * stride
            if base + stride > len(body):
                break
            vals = [read_field(body, base + off, kind, used) for off, kind, _ in fields]
            if raw:
                vals.append(body[base:base + stride].hex())
                for j in range(base, base + stride):
                    used[j] = 1
            fh.write(f"{i + ibase}\t" + "\t".join(vals) + "\n")
    accounted = sum(used[:count * stride]) if count else 0
    span = count * stride
    cov = (accounted / span * 100) if span else 0
    print(f"  {name}: {count} recs x {stride}B  ->  {tsv.relative_to(ROOT)}")
    if measure:
        print(f"      coverage: {accounted}/{span} field-bytes in body ({cov:.0f}%), "
              f"header {header}B, file {len(data)}B, tail {len(body) - span}B")
    return 0


def decode_strtab(name: str, data: bytes, schema: dict, measure: bool) -> int:
    """Indexed string table: [u32 count][ {u32 id, u32 file_offset} x count ][NUL-terminated pool].
    Fully self-describing -- the pool starts at 4 + count*8 (== the first entry's offset)."""
    import struct as _s
    count = _s.unpack_from("<I", data, 0)[0]
    pool_start = 4 + count * 8
    tdir = OUT / "tables" / name
    tdir.mkdir(parents=True, exist_ok=True)
    tsv = tdir / "strings.tsv"
    used = bytearray(len(data))
    for j in range(pool_start):
        used[j] = 1                                    # header + index are fully accounted
    bad = 0
    with open(tsv, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("id\toffset\ttext\n")
        for i in range(count):
            sid, off = _s.unpack_from("<II", data, 4 + i * 8)
            if not (0 <= off < len(data)):
                bad += 1
                fh.write(f"{sid}\t{off}\t<BAD OFFSET>\n")
                continue
            end = data.find(b"\x00", off)
            if end < 0:
                end = len(data)
            for j in range(off, min(end + 1, len(data))):
                used[j] = 1
            text = data[off:end].decode("latin1", "replace").replace("\t", "\\t").replace("\n", "\\n")
            fh.write(f"{sid}\t{off}\t{text}\n")
    print(f"  {name}: {count} strings (ids {_s.unpack_from('<I', data, 4)[0]}..) -> {tsv.relative_to(ROOT)}")
    if measure:
        acct = sum(used)
        print(f"      coverage: {acct}/{len(data)} bytes ({acct/len(data)*100:.0f}%), "
              f"pool@{pool_start:#x}, bad offsets {bad}")
    return 0


def decode_countrecs(name: str, data: bytes, schema: dict, measure: bool) -> int:
    """Count-header container [u32 count][count records of `stride`] with a header slot of `stride`
    (confirmed: total_slots-1 == the header u32). Fields not yet named -> u16 columns, boundary-
    correct, full coverage. Same shape as the level arrays; used for D6TREAS/D6TRLIST."""
    stride = schema["stride"]
    header = schema.get("header", stride)
    hdr_count = struct.unpack_from("<I", data, 0)[0]
    body = data[header:]
    count = len(body) // stride
    nwords = stride // 2
    tdir = OUT / "tables" / name
    tdir.mkdir(parents=True, exist_ok=True)
    tsv = tdir / "records.tsv"
    with open(tsv, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(f"# {name} -- header u32 count={hdr_count}, stride={stride}B, {count} records; "
                 f"fields not yet reversed (w0..w{nwords-1} = the record's u16 words).\n")
        fh.write("idx\t" + "\t".join(f"w{j}" for j in range(nwords)) + "\n")
        for i in range(count):
            rec = body[i * stride:(i + 1) * stride]
            fh.write(f"{i}\t" + "\t".join(str(struct.unpack_from("<H", rec, j * 2)[0]) for j in range(nwords)) + "\n")
    print(f"  {name}: hdr_count={hdr_count}, {count} recs x {stride}B -> {tsv.relative_to(ROOT)}")
    if measure and count != hdr_count:
        print(f"      NOTE: derived count {count} != header count {hdr_count}")
    return 0


def read_field(body: bytes, off: int, kind: str, used: bytearray) -> str:
    """kind: u8/s8/u16/s16/u32/s32/strN (fixed NUL-padded). Marks bytes used for coverage."""
    if kind.startswith("str"):
        n = int(kind[3:])
        raw = body[off:off + n]
        for j in range(off, min(off + n, len(used))):
            used[j] = 1
        return raw.split(b"\x00")[0].decode("latin1", "replace")
    fmt, size = {"u8": ("<B", 1), "s8": ("<b", 1), "u16": ("<H", 2), "s16": ("<h", 2),
                 "u32": ("<I", 4), "s32": ("<i", 4), "f32": ("<f", 4)}[kind]
    if off + size > len(body):
        return ""
    for j in range(off, off + size):
        used[j] = 1
    v = struct.unpack_from(fmt, body, off)[0]
    return f"{v:g}" if kind == "f32" else str(v)


# ============================ levels (Track A) ============================
def cmd_levels(args) -> int:
    import data_schemas as S
    game = resolve_game(args.game)
    rc = 0
    for fam, schema in S.LEVEL_FAMILIES.items():
        for lvl in range(schema.get("levels", 13)):
            src = game / f"D6{fam}{lvl:02d}.dat"
            if not src.exists():
                continue
            rc |= decode_level(src, fam, lvl, schema)
    return rc


def decode_level(src: Path, fam: str, lvl: int, schema: dict) -> int:
    """Container CONFIRMED across all 13 files/family (first u32 of the header slot == record count):
    file = [header slot of `stride`, its first u32 = N][N records of `stride`]. Per-record FIELD
    layout is not yet reversed (needs the segment loader), so records are emitted as hex + the
    leading u16s -- boundary-correct and diffable, no fabricated field semantics. schema.md documents
    the container + the pending field RE."""
    data = src.read_bytes()
    stride = schema["stride"]
    header = schema.get("header", stride)              # first slot is the count header
    body = data[header:]
    count = len(body) // stride
    hdr_count = struct.unpack_from("<I", data, 0)[0] if len(data) >= 4 else -1
    ldir = OUT / "levels" / fam.lower()
    ldir.mkdir(parents=True, exist_ok=True)
    tsv = ldir / f"{lvl:02d}.tsv"
    nwords = stride // 2
    with open(tsv, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(f"# D6{fam}{lvl:02d} -- header u32 count={hdr_count}, stride={stride}B, {count} records.\n")
        fh.write(f"# fields not yet reversed; w0..w{nwords-1} = the record's u16 words (fully cover the {stride}B record).\n")
        fh.write("idx\t" + "\t".join(f"w{j}" for j in range(nwords)) + "\n")
        for i in range(count):
            rec = body[i * stride:(i + 1) * stride]
            words = [str(struct.unpack_from("<H", rec, j * 2)[0]) for j in range(nwords)]
            fh.write(f"{i}\t" + "\t".join(words) + "\n")
    print(f"  D6{fam}{lvl:02d}: hdr_count={hdr_count}, {count} recs x {stride}B -> {tsv.relative_to(ROOT)}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--game", help="game install dir (default: auto-detect pristine install)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("census")
    t = sub.add_parser("table")
    t.add_argument("name", nargs="?")
    t.add_argument("--all", action="store_true")
    t.add_argument("--measure", action="store_true")
    sub.add_parser("levels")
    args = ap.parse_args(argv)
    return {"census": cmd_census, "table": cmd_table, "levels": cmd_levels}[args.cmd](args)


if __name__ == "__main__":
    raise SystemExit(main())
