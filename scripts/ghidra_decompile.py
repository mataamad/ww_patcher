#!/usr/bin/env python3
"""Print one function's Ghidra C pseudocode by name or VA.

Corpus-first: if the function is already in analysis/decompiled/auto/, print that instantly.
Otherwise fall back to a headless Ghidra decompile against the persistent `deep6` project (which
must carry our symbols — run scripts/ghidra_dump.py once).

    python scripts/ghidra_decompile.py CheckBlockInput_
    python scripts/ghidra_decompile.py 0x58e3cc
    python scripts/ghidra_decompile.py --fresh CheckBlockInput_   # skip the corpus cache, force Ghidra
"""
from __future__ import annotations

import os
import re
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GHIDRA = ROOT / "tools" / "ghidra_12.1.2_PUBLIC"
JDK = ROOT / "tools" / "jdk-21.0.11+10"
HEADLESS = GHIDRA / "support" / "analyzeHeadless.bat"
SCRIPT_PATH = ROOT / "tools" / "ghidra_scripts"
PROJ_DIR = ROOT / "tools" / "ghidra-projects"
PROJ_NAME = "deep6"
PROGRAM = "deep6-gog-1.0b-hotfix2.exe"

AUTO = ROOT / "analysis" / "decompiled" / "auto"
SQLITE = ROOT / "analysis" / "symbols.sqlite"


def _sanitize(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]", "_", name)[:120]


def _name_for_va(va_hex: str) -> str | None:
    if not SQLITE.exists():
        return None
    con = sqlite3.connect(SQLITE)
    try:
        for cand in {va_hex, va_hex.lower(), "0x" + va_hex.lower().removeprefix("0x")}:
            row = con.execute("SELECT name FROM functions WHERE va=?", (cand,)).fetchone()
            if row:
                return row[0]
    finally:
        con.close()
    return None


def _from_corpus(query: str) -> Path | None:
    name = _name_for_va(query) if query.lower().startswith("0x") else query
    if not name:
        return None
    # corpus is grouped one folder per source module (terrain_c/, __unknown/, ...)
    return next(AUTO.rglob(_sanitize(name) + ".c"), None)


def _from_ghidra(query: str) -> str | None:
    if not (PROJ_DIR / f"{PROJ_NAME}.gpr").exists():
        sys.exit(f"No Ghidra project at {PROJ_DIR}. Run: python scripts/ghidra_dump.py")
    tmp = Path(tempfile.gettempdir()) / f"deep6-decomp-{os.getpid()}.c"
    cmd = [str(HEADLESS), str(PROJ_DIR), PROJ_NAME, "-process", PROGRAM, "-readOnly",
           "-scriptPath", str(SCRIPT_PATH), "-postScript", "Deep6Decompile.java", query, str(tmp)]
    env = dict(os.environ)
    env["JAVA_HOME"] = str(JDK)
    subprocess.run(cmd, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True)
    if tmp.exists():
        c = tmp.read_text(encoding="utf-8", errors="replace")
        tmp.unlink()
        return c
    return None


def main() -> int:
    args = [a for a in sys.argv[1:]]
    fresh = "--fresh" in args
    args = [a for a in args if a != "--fresh"]
    if not args:
        sys.exit("usage: ghidra_decompile.py [--fresh] <name|0xVA>")
    query = args[0]

    if not fresh:
        cached = _from_corpus(query)
        if cached:
            sys.stdout.write(cached.read_text(encoding="utf-8", errors="replace"))
            return 0

    c = _from_ghidra(query)
    if c is None:
        sys.stderr.write(f"decompile: not found: {query}\n")
        return 1
    sys.stdout.write(c)
    return 0


if __name__ == "__main__":
    sys.exit(main())
