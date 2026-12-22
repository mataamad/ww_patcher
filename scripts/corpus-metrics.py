#!/usr/bin/env python3
"""Score the auto-decomp corpus so quality improvements are measurable (decomp-improvement-plan #7).

Scans analysis/decompiled/auto/*.c and counts the decompiler artifacts that the plan's annotation
items are meant to eliminate, so each `python scripts/ghidra_dump.py` re-run shows a delta:

    raw-abs-deref     *(int *)0x65f220 ...          absolute-address derefs      (plan #1/#5: global types)
    raw-off-deref     *(int *)(base + 0x108) ...    base+hex-offset derefs       (plan #1/#8: struct coverage)
    undefinedN        undefined4 x; ...             untyped values               (plan #2: prototypes)
    param_N           param_1..param_N              unnamed parameters           (plan #2: prototypes)
    iVar/uVar         iVar1, uVar2 ...              generic locals               (plan #9: locals.tsv)
    DAT_              DAT_005d7d50 ...              unnamed globals              (globals.h coverage)
    reg-ghosts        extraout_ECX, unaff_EBX ...   convention/prototype gaps    (plan #4: register ghosts)
    decomp-fail       "// decompile failed/exception" files

Prints a totals table (with delta vs the previous snapshot) + worst-offender files, and saves the
snapshot to analysis/corpus-metrics.json (committed, so deltas also track across commits).

Usage (from repo root):
    python scripts/corpus-metrics.py              # scan, print, update snapshot
    python scripts/corpus-metrics.py --top 20     # longer worst-offender lists
    python scripts/corpus-metrics.py --no-save    # don't touch the snapshot (dry look)
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AUTO = ROOT / "analysis" / "decompiled" / "auto"
SNAPSHOT = ROOT / "analysis" / "corpus-metrics.json"

# metric -> compiled regex, in report order. Counts are per-occurrence.
METRICS: dict[str, re.Pattern[str]] = {
    # cast deref applied straight to an absolute VA: `*(int *)0x65f220`
    "raw-abs-deref": re.compile(r"\*\s*\)\s*0x[0-9a-fA-F]{5,}"),
    # cast deref applied to a parenthesized expr containing a hex constant:
    # `*(undefined4 *)(DAT_005d7d50 * 4 + 0x92a320)`, `*(short *)(pc + 0x1e)`
    "raw-off-deref": re.compile(r"\*\s*\)\s*\([^()]*0x[0-9a-fA-F]+[^()]*\)"),
    "undefinedN": re.compile(r"\bundefined\d*\b"),
    "param_N": re.compile(r"\bparam_\d+\b"),
    "iVar/uVar": re.compile(r"\b[iu]Var\d+\b"),
    "DAT_": re.compile(r"(?<![0-9A-Za-z])_?DAT_[0-9a-fA-F]{8}\b"),
    "reg-ghosts": re.compile(r"\b(?:extraout|unaff|in)_[A-Z][A-Za-z0-9_]*\b"),
}
FAIL = "decomp-fail"
ORDER = list(METRICS) + [FAIL]


def scan(auto_dir: Path) -> tuple[dict[str, dict[str, int]], int]:
    """Return ({metric: {file: count}} for nonzero counts only, total file count)."""
    per: dict[str, dict[str, int]] = {m: {} for m in ORDER}
    files = sorted(auto_dir.rglob("*.c"))  # corpus is grouped one folder per source module
    for f in files:
        rel = f.relative_to(auto_dir).as_posix()
        text = f.read_text(encoding="utf-8", errors="replace")
        if text.lstrip().startswith(("// decompile failed", "// decompile exception")):
            per[FAIL][rel] = 1
            continue
        for metric, rx in METRICS.items():
            n = len(rx.findall(text))
            if n:
                per[metric][rel] = n
    return per, len(files)


def totals(per: dict[str, dict[str, int]]) -> dict[str, dict[str, int]]:
    return {m: {"total": sum(v.values()), "files": len(v)} for m, v in per.items()}


def fmt_delta(cur: int, prev: int | None) -> str:
    if prev is None:
        return ""
    d = cur - prev
    return "=" if d == 0 else f"{d:+d}"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--top", type=int, default=10, help="worst-offender files per metric (default 10)")
    ap.add_argument("--no-save", action="store_true", help="don't update analysis/corpus-metrics.json")
    a = ap.parse_args()

    if not AUTO.is_dir():
        sys.exit(f"corpus not found: {AUTO} — run: python scripts/ghidra_dump.py")

    per, nfiles = scan(AUTO)
    tot = totals(per)

    prev = None
    if SNAPSHOT.exists():
        try:
            prev = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
        except Exception:
            prev = None

    print(f"[corpus-metrics] {nfiles} files in {AUTO.relative_to(ROOT)}"
          + (f"  (prev snapshot: {prev.get('date', '?')}, {prev.get('nfiles', '?')} files)" if prev else ""))
    print(f"{'metric':<15}{'total':>9}{'d-total':>9}{'files>0':>9}{'d-files':>9}{'%files':>8}")
    for m in ORDER:
        t, fw = tot[m]["total"], tot[m]["files"]
        pt = prev["totals"].get(m, {}).get("total") if prev else None
        pf = prev["totals"].get(m, {}).get("files") if prev else None
        pct = 100.0 * fw / nfiles if nfiles else 0.0
        print(f"{m:<15}{t:>9}{fmt_delta(t, pt):>9}{fw:>9}{fmt_delta(fw, pf):>9}{pct:>7.1f}%")

    if a.top > 0:
        for m in ORDER:
            if m == FAIL:
                worst = sorted(per[m])[: a.top]
                if worst:
                    print(f"\nworst {m}: " + ", ".join(worst)
                          + (f" (+{len(per[m]) - len(worst)} more)" if len(per[m]) > len(worst) else ""))
                continue
            worst = sorted(per[m].items(), key=lambda kv: -kv[1])[: a.top]
            if worst:
                print(f"\nworst {m}:")
                for name, n in worst:
                    print(f"  {n:>6}  {name}")

    if not a.no_save:
        SNAPSHOT.write_text(json.dumps({
            "date": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "nfiles": nfiles,
            "totals": tot,
        }, indent=1) + "\n", encoding="utf-8")
        print(f"\n[corpus-metrics] snapshot -> {SNAPSHOT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
