#!/usr/bin/env python3
"""Whole-exe Ghidra corpus generator.

Drives Ghidra headless (2c) over the canonical base image to produce a browsable,
grep-able corpus + a queryable symbol/xref DB, all regenerable on demand:

    analysis/disasm/<module>/<name>.asm        annotated per-function disassembly
    analysis/decompiled/auto/<module>/<name>.c Ghidra C pseudocode per function
      (<module> = source-file folder from the overlay module map: terrain_c/, d6spoke_c/,
       RTL modules like fwrite/, __unknown/ for unattributed functions)
    analysis/symbols.sqlite             functions / callgraph / globals / global_refs
    analysis/db/*.tsv                    the raw exports the sqlite is built from
    analysis/auto-corpus-INDEX.tsv       one row per function (name, va, size, flags, files)

Base image: exe_variants/deep6-gog-1.0b-hotfix2.exe — the GOG build we patch against. It shares an
identical function-symbol set with hp-patch-1.00 (VAs align with globals.h / key-functions.md /
disasm.py); the two differ only in 365 embedded-string bytes in BEGTEXT, not function starts.
Imported with the borlandcpp compiler spec + the eax/edx/ebx/ecx register convention (applied in
Deep6Dump.java). Symbols applied into the Ghidra project come from the Watcom debug info
(deep6lib/debuginfo.py): public code symbols (~4465), plus — decomp plan #10 — static
function names and the ~3.1k named DATA symbols via scripts/dump-borland-overlay.py's extract(),
merged with the typed globals in analysis/decompiled/globals.h (original overlay names win; our
coined names become the alias column / analysis/borland-overlay/coined-aliases.tsv).

Usage (from repo root; `python`, not python3):
    python scripts/ghidra_dump.py                 # full run (import+analyze first time, else re-dump)
    python scripts/ghidra_dump.py --limit 40      # dump only first 40 fns (fast smoke test)
    python scripts/ghidra_dump.py --reimport      # wipe the project and re-import+analyze
    python scripts/ghidra_dump.py --db-only       # rebuild sqlite/index from existing analysis/db/*.tsv

The corpus itself (analysis/disasm/, analysis/decompiled/auto/, auto-corpus-INDEX.tsv) is COMMITTED,
so every re-dump lands as a reviewable diff. Only the regenerable caches stay git-ignored:
analysis/db/*.tsv, analysis/symbols.sqlite, and the Ghidra project (tools/ghidra-projects/).
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from deep6lib.files import GOG_EXE, load_script  # noqa: E402
from deep6lib.image import parse_pe  # noqa: E402

GHIDRA = ROOT / "tools" / "ghidra_12.1.2_PUBLIC"
JDK = ROOT / "tools" / "jdk-21.0.11+10"
HEADLESS = GHIDRA / "support" / "analyzeHeadless.bat"
SCRIPT_PATH = ROOT / "tools" / "ghidra_scripts"

BASE_EXE = GOG_EXE  # our patch target
PROJ_DIR = ROOT / "tools" / "ghidra-projects"
PROJ_NAME = "deep6"
PROGRAM = BASE_EXE.name  # Ghidra stores the imported program under the file name
LANGUAGE = "x86:LE:32:default"
CSPEC = "borlandcpp"  # a Watcom binary; Ghidra has no Watcom spec, and Deep6Dump installs the real convention

ANALYSIS = ROOT / "analysis"
DB_DIR = ANALYSIS / "db"
FUNCTIONS_TSV = DB_DIR / "functions.tsv"
GLOBALS_TSV = DB_DIR / "globals.tsv"
SQLITE = ANALYSIS / "symbols.sqlite"
INDEX_TSV = ANALYSIS / "auto-corpus-INDEX.tsv"
GLOBALS_H = ANALYSIS / "decompiled" / "globals.h"
TYPES_HEADER = ANALYSIS / "ghidra" / "deep6_types.h"
PROTOTYPES_TSV = ANALYSIS / "ghidra" / "prototypes.tsv"
COMMENTS_TSV = ANALYSIS / "ghidra" / "comments.tsv"
LOCALS_TSV = ANALYSIS / "ghidra" / "locals.tsv"

IMAGE_BASE = 0x00400000

# Curated Ghidra type expressions for global bases whose globals.h form isn't a plain scalar cast
# (struct/array bases). Everything else gets its type from the (*(TYPE *)addr) cast automatically.
GLOBAL_TYPE_OVERRIDES = {
    # Per-PC records, stride 0x27F8, 6 party. Net-POSITIVE: pointer-passing sites render cleanly as
    # `PC_RECORD_BASE + pc` (294 sites) vs the raw `&PC_RECORD_BASE + pc*0x9fe` magic; named fields
    # (gold_total) resolve; unmapped inline accesses become `[i]._pad_...` but still show the per-PC
    # index. Do NOT widen past [6] (swallows the weapon table at 0x66E2AC). More fields -> more wins;
    # the biggest lift is still #2 prototypes (typing fn params PcRecord*/PcDetail*).
    "PC_RECORD_BASE": "PcRecord[6]",
    "PC_REPLY_STRUCT_BASE": "PcReplyEntry[16]",
    "g_seqNameTable": "char *[256]",           # 256-entry animation-name pointer table
    "g_hotspotX1": "short[128]", "g_hotspotY1": "short[128]",  # per-frame hotspot rect word arrays (cap 128)
    "g_hotspotX2": "short[128]", "g_hotspotY2": "short[128]",
    "g_hotspotBall": "short[128]",
}

# Typed globals that are NOT named #defines in globals.h (record bases from doc 25, etc.).
# (name, VA, ghidra-type-expr) — appended to globals.tsv so Deep6Dump labels + types them.
EXTRA_TYPED_GLOBALS = [
    # Per-PC "detail" record (attributes/skills/mana): stride 0x27F8, 6 party (0x6500F0..0x65E0C0).
    # CONFIRMED the 0x27F8 record base: DisablePCAop_ @0x4e492c (pc*0x4FF then [EAX*8+0x6500F0] = pc*0x27F8;
    # pc<6) + Network_Receive_ @0x437da5 (IMUL pc,0x27F8 + 0x6500F0). Net-positive like PC_RECORD_BASE:
    # clean `g_pcDetail + pc` pointer-passing + named attr/skills/mana at direct-index sites.
    ("g_pcDetail", 0x6500F0, "PcDetail[6]"),
]

# Globals to type with an enum from deep6_types.h (decomp-improvement #6). VA-keyed (applied after the
# overlay rename), so `_gKeeperNum == 0x18` renders `== SKANIM_GARETH_CUTSCENE`. Only add where the value
# is reached by direct `== const` compares (else the enum type renders nothing). Others (msg-type,
# spoke-state, item-type) are DEFINED in deep6_types.h but not applied — see the notes there.
ENUM_TYPED_GLOBALS = {
    0x90A2A0: "SkAnimType",   # _gKeeperNum / g_animType — compared `== 0x18` (2 sites)
}

# Tables the compiler placed in the code segment. Named like code in the debug info, but they are data:
# emitted as globals.tsv labels, never as functions (decomp-improvement #4).
DATA_IN_CODE = {
    "_DEEP6GUID", "_g_VelocityInitArray", "_g_MaxDistanceInitArray", "_g_EFXFlags",
    "_PARTICLE_NO_PROCESS_COLLIDE", "_c_dfDIKeyboard", "_c_dfDIMouse", "_Alphabet",
}

# stdint (globals.h) -> Ghidra builtin base type
_STDINT = {"int32_t": "int", "uint32_t": "uint", "int16_t": "short", "uint16_t": "ushort",
           "int8_t": "char", "uint8_t": "byte", "char": "char", "int": "int", "void": "void"}


def _pointed_type_expr(cast: str) -> str:
    """A global holds the pointed-to type of its globals.h cast: '(*(int32_t *)a)' -> 'int',
    '(*(void **)a)' -> 'void *', '((const char **)a)' -> 'char *'."""
    t = cast.replace("const", "").strip()
    stars = t.count("*")
    base = _STDINT.get(t.replace("*", "").strip(), t.replace("*", "").strip())
    ptr = max(stars - 1, 0)
    return (base + (" " + "*" * ptr if ptr else "")).strip()


def emit_symbol_tables() -> tuple[int, int, int, int]:
    """Write functions.tsv (VA<TAB>name) and globals.tsv from the debug info + globals.h."""
    DB_DIR.mkdir(parents=True, exist_ok=True)
    img = parse_pe(BASE_EXE.resolve())

    # --- functions: public names first, then statics (Watcom debug info) ---
    ovl = load_script(ROOT / "scripts" / "dump-borland-overlay.py").extract(BASE_EXE.resolve())
    seg_code, seg_data = ovl["seg_base"][1], ovl["seg_base"][2]
    modpath = ovl["modules"]
    func_by_va: dict[int, str] = {}
    code_data_labels: list[tuple[int, str]] = []  # data-in-code -> globals.tsv labels
    for s in img.symbols:
        if s.name in DATA_IN_CODE:
            code_data_labels.append((img.va(s.offset), s.name))
        else:
            func_by_va.setdefault(img.va(s.offset), s.name)  # several names can share an empty stub

    taken_names = set(func_by_va.values())
    ovl_statics = 0
    for name, off, seg, mod, kind in ovl["records"]:
        if seg != 1 or kind != 5:
            continue
        va = seg_code + off
        if name in DATA_IN_CODE:
            code_data_labels.append((va, name))
            continue
        if va in func_by_va:
            continue  # a public name already owns this start
        if name in taken_names:  # the same static name in two modules, or a public's name
            stem = re.sub(r"[^A-Za-z0-9]+", "_", modpath.get(mod, "").rsplit("\\", 1)[-1].rsplit(".", 1)[0])
            name = f"{name}{stem}" if f"{name}{stem}" not in taken_names else f"{name}{va:x}"
        func_by_va[va] = name
        taken_names.add(name)
        ovl_statics += 1

    # va -> source file (overlay module attribution; kind4 publics + kind5 statics + kind0 thunks)
    func_module: dict[int, str] = {}
    for name, off, seg, mod, kind in ovl["records"]:
        if seg == 1:
            func_module.setdefault(seg_code + off, modpath.get(mod, ""))

    with FUNCTIONS_TSV.open("w", encoding="utf-8") as f:
        f.write("# VA\tname\tsource-module  (Watcom debug info)\n")
        for va in sorted(func_by_va):
            f.write(f"0x{va:x}\t{func_by_va[va]}\t{func_module.get(va, '')}\n")

    # --- globals from globals.h (name -> (addr, ghidra-type-expr)) ---
    glob: dict[str, tuple[int, str]] = {}
    if GLOBALS_H.exists():
        defA = re.compile(r"#define\s+(\w+)\s+\(\*\(([^)]*)\)\s*(0x[0-9A-Fa-f]+)\s*\)")  # (*(TYPE)ADDR)
        defC = re.compile(r"#define\s+(\w+)\s+\(\(([^)]*)\)\s*(0x[0-9A-Fa-f]+)\)")        # ((TYPE)ADDR)
        defB = re.compile(r"#define\s+(\w+)\s+(0x[0-9A-Fa-f]+)\s*(?:/\*|$)")              # NAME ADDR (bare)
        for line in GLOBALS_H.read_text(encoding="utf-8", errors="replace").splitlines():
            m = defA.search(line) or defC.search(line)
            if m:
                glob.setdefault(m.group(1), (int(m.group(3), 16), _pointed_type_expr(m.group(2))))
                continue
            m = defB.search(line)
            if m:
                addr = int(m.group(2), 16)
                if addr >= IMAGE_BASE:  # skip strides/offsets like 0x56, 0x298
                    glob.setdefault(m.group(1), (addr, ""))
    # curated struct/array bases override the auto-derived type
    for name, expr in GLOBAL_TYPE_OVERRIDES.items():
        if name in glob:
            glob[name] = (glob[name][0], expr)
    # typed globals not present in globals.h (doc-25 record bases)
    for name, addr, expr in EXTRA_TYPED_GLOBALS:
        glob[name] = (addr, expr)

    # --- #10: merge the ~3.1k original DATA symbols (seg2 public+static), VA-keyed ---
    # NAMING POLICY (owner, 2026-07-21): the original overlay name WINS everywhere, including over
    # our coined behavioral names; the coined name is demoted to the alias column (4th, ignored by
    # Deep6Dump but kept greppable via analysis/borland-overlay/coined-aliases.tsv). Types curated
    # under coined names are re-keyed by VA so they survive the rename.
    gva: dict[int, list] = {}  # va -> [name, type, alias]
    for name, (addr, typ) in glob.items():
        gva.setdefault(addr, [name, typ, ""])
    renamed = 0
    for want_kind in (2, 3):  # publics first so a public name wins over a same-VA static
        for name, off, seg, mod, kind in ovl["records"]:
            if seg != 2 or kind != want_kind:
                continue
            va = seg_data + off
            cur = gva.get(va)
            if cur is None:
                gva[va] = [name, "", ""]
            elif cur[0] in glob and cur[0] != name:
                cur[2] = cur[0]  # coined name -> alias
                cur[0] = name
                renamed += 1
    for va, name in code_data_labels:  # kind5 data-in-code (BEGTEXT const tables)
        gva.setdefault(va, [name, "", ""])

    # enum types (#6) override the scalar type on the VAs that hold an enum value
    for va, enum in ENUM_TYPED_GLOBALS.items():
        if va in gva:
            gva[va][1] = enum
        else:
            gva[va] = ["DAT_%08x" % va, enum, ""]

    with GLOBALS_TSV.open("w", encoding="utf-8") as f:
        f.write("# VA\tname\ttype\talias  (overlay names + types from globals.h/overrides; "
                "alias = our superseded coined name)\n")
        for va in sorted(gva):
            name, typ, alias = gva[va]
            f.write(f"0x{va:x}\t{name}\t{typ}\t{alias}\n")

    # committed, greppable record of coined-name -> original-name mappings
    aliases = ROOT / "analysis" / "borland-overlay" / "coined-aliases.tsv"
    if aliases.parent.exists():
        with aliases.open("w", encoding="utf-8") as f:
            f.write("va\toriginal\tcoined_alias\n")
            for va in sorted(gva):
                name, _typ, alias = gva[va]
                if alias:
                    f.write(f"0x{va:x}\t{name}\t{alias}\n")

    return len(func_by_va), ovl_statics, len(gva), renamed


def run_ghidra(limit: int, reimport: bool) -> None:
    if not HEADLESS.exists():
        sys.exit(f"Ghidra not found at {HEADLESS}. Run: python tools/fetch-tools.py")
    if not BASE_EXE.exists():
        sys.exit(f"Base exe not found: {BASE_EXE}")

    if reimport and PROJ_DIR.exists():
        shutil.rmtree(PROJ_DIR)
    PROJ_DIR.mkdir(parents=True, exist_ok=True)
    have_project = (PROJ_DIR / f"{PROJ_NAME}.gpr").exists()

    post = ["-postScript", "Deep6Dump.java",
            str(FUNCTIONS_TSV), str(GLOBALS_TSV), str(TYPES_HEADER), str(PROTOTYPES_TSV),
            str(COMMENTS_TSV), str(LOCALS_TSV), str(ANALYSIS)]
    if limit > 0:
        post.append(str(limit))

    cmd = [str(HEADLESS), str(PROJ_DIR), PROJ_NAME]
    if have_project:
        cmd += ["-process", PROGRAM]
    else:
        cmd += ["-import", str(BASE_EXE), "-processor", LANGUAGE, "-cspec", CSPEC]
    cmd += ["-scriptPath", str(SCRIPT_PATH)] + post

    env = dict(os.environ)
    env["JAVA_HOME"] = str(JDK)
    print("[ghidra]", "process" if have_project else "import+analyze",
          f"(limit={limit or 'all'})\n         " + " ".join(cmd))
    # stdin from DEVNULL so the .bat never blocks on a "Press any key" pause
    proc = subprocess.run(cmd, env=env, stdin=subprocess.DEVNULL)
    if proc.returncode != 0:
        sys.exit(f"[ghidra] analyzeHeadless exited {proc.returncode}")


def _module_dir(module: str | None) -> str:
    """Corpus subfolder for a source module: basename with dots folded to underscores
    ('D:\\d6\\work\\terrain.c' -> 'terrain_c', 'blast.ASM' -> 'blast_ASM', RTL 'fwrite' as-is),
    '__unknown' when unattributed. Keep in sync with moduleDir() in Deep6Dump.java."""
    base = (module or "").replace("\\", "/").rsplit("/", 1)[-1]
    base = re.sub(r"[^A-Za-z0-9_.-]", "_", base).replace(".", "_")
    return base or "__unknown"


def _rows(tsv: Path):
    if not tsv.exists():
        return
    with tsv.open(encoding="utf-8") as f:
        header = f.readline().rstrip("\n").lstrip("#").strip().split("\t")
        for line in f:
            line = line.rstrip("\n")
            if not line or line.startswith("#"):
                continue
            yield dict(zip(header, line.split("\t")))


def build_db() -> None:
    if SQLITE.exists():
        SQLITE.unlink()
    con = sqlite3.connect(SQLITE)
    cur = con.cursor()
    cur.executescript(
        """
        CREATE TABLE functions (va TEXT PRIMARY KEY, name TEXT, size INTEGER, named INTEGER, decompiled INTEGER, module TEXT);
        CREATE TABLE callgraph (caller_va TEXT, callee_va TEXT);
        CREATE TABLE globals   (va TEXT PRIMARY KEY, name TEXT);
        CREATE TABLE global_refs (global_va TEXT, global_name TEXT, from_va TEXT, from_func_va TEXT, ref_type TEXT);
        """
    )
    for r in _rows(DB_DIR / "functions.tsv"):
        cur.execute("INSERT OR REPLACE INTO functions VALUES (?,?,?,?,?,?)",
                    (r.get("va"), r.get("name"), int(r.get("size") or 0),
                     int(r.get("named") or 0), int(r.get("decompiled") or 0), r.get("module") or ""))
    for r in _rows(DB_DIR / "callgraph.tsv"):
        cur.execute("INSERT INTO callgraph VALUES (?,?)", (r.get("caller_va"), r.get("callee_va")))
    for r in _rows(GLOBALS_TSV):
        cur.execute("INSERT OR REPLACE INTO globals VALUES (?,?)", (r.get("VA") or r.get("va"), r.get("name")))
    for r in _rows(DB_DIR / "global_refs.tsv"):
        cur.execute("INSERT INTO global_refs VALUES (?,?,?,?,?)",
                    (r.get("global_va"), r.get("global_name"), r.get("from_va"),
                     r.get("from_func_va"), r.get("ref_type")))
    cur.executescript(
        """
        CREATE INDEX ix_fn_name ON functions(name);
        CREATE INDEX ix_cg_caller ON callgraph(caller_va);
        CREATE INDEX ix_cg_callee ON callgraph(callee_va);
        CREATE INDEX ix_gr_name ON global_refs(global_name);
        CREATE INDEX ix_gr_func ON global_refs(from_func_va);
        """
    )
    con.commit()

    # --- browsable index ---
    # Corpus layout: one folder per source module (terrain_c/, blast_ASM/, fwrite/, __unknown/).
    disasm = ANALYSIS / "disasm"
    decomp = ANALYSIS / "decompiled" / "auto"
    expected: set[str] = set()  # valid "moduledir/basename" keys (plain + collision-suffixed)
    with INDEX_TSV.open("w", encoding="utf-8") as f:
        f.write("va\tname\tsize\tnamed\tdecompiled\tmodule\tasm\tc\n")
        for va, name, size, named, dec, module in cur.execute(
                "SELECT va,name,size,named,decompiled,module FROM functions ORDER BY va"):
            san = re.sub(r"[^A-Za-z0-9_.-]", "_", name)[:120]
            mdir = _module_dir(module)
            expected.add(f"{mdir}/{san}")
            expected.add(f"{mdir}/{san}_{va.removeprefix('0x')}")  # Deep6Dump's collision suffix
            a = f"analysis/disasm/{mdir}/{san}.asm" if (disasm / mdir / f"{san}.asm").exists() else ""
            c = f"analysis/decompiled/auto/{mdir}/{san}.c" if (decomp / mdir / f"{san}.c").exists() else ""
            f.write(f"{va}\t{name}\t{size}\t{named}\t{dec}\t{module or ''}\t{a}\t{c}\n")

    # --- prune corpus files orphaned by renames/moves (e.g. FUN_00416338.* -> Terrain_Draw_.*,
    # or the old flat layout after the per-module-folder change) ---
    pruned = 0
    for d, ext in ((disasm, ".asm"), (decomp, ".c")):
        for p in d.rglob(f"*{ext}"):
            rel = p.relative_to(d).as_posix()
            key = rel[: -len(ext)]
            if "/" not in key:  # flat-layout leftover from before the per-module folders
                p.unlink()
                pruned += 1
                continue
            if key not in expected:
                p.unlink()
                pruned += 1
        for sub in [s for s in d.iterdir() if s.is_dir()]:
            if not any(sub.iterdir()):
                sub.rmdir()
    if pruned:
        print(f"[db] pruned {pruned} stale corpus files (renamed/removed/moved functions)")

    nfn = cur.execute("SELECT COUNT(*) FROM functions").fetchone()[0]
    nnamed = cur.execute("SELECT COUNT(*) FROM functions WHERE named=1").fetchone()[0]
    ndec = cur.execute("SELECT COUNT(*) FROM functions WHERE decompiled=1").fetchone()[0]
    ncg = cur.execute("SELECT COUNT(*) FROM callgraph").fetchone()[0]
    ngr = cur.execute("SELECT COUNT(*) FROM global_refs").fetchone()[0]
    con.close()
    print(f"[db] {SQLITE.relative_to(ROOT)}: {nfn} functions "
          f"({nnamed} named, {ndec} decompiled), {ncg} call edges, {ngr} global refs")
    print(f"[db] index -> {INDEX_TSV.relative_to(ROOT)}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--limit", type=int, default=0, help="dump only first N functions (smoke test)")
    ap.add_argument("--reimport", action="store_true", help="wipe project and re-import+analyze")
    ap.add_argument("--db-only", action="store_true", help="rebuild sqlite/index from existing analysis/db/*.tsv")
    a = ap.parse_args()

    if a.db_only:
        build_db()
        return 0

    nfn, nstat, nglob, renamed = emit_symbol_tables()
    print(f"[symbols] functions.tsv={nfn} ({nstat} of them static), "
          f"globals.tsv={nglob} ({renamed} coined names superseded by overlay originals)")
    run_ghidra(a.limit, a.reimport)
    build_db()
    return 0


if __name__ == "__main__":
    sys.exit(main())
