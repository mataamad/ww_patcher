#!/usr/bin/env python3
"""Golden-SHA regression harness.

Rebuilds every DEEP6 build config from its pristine base and compares the SHA-256 to a recorded
"golden" value in golden.json. It answers exactly one question — *did a change alter the output
bytes?* — which is the safety net for refactors that must stay byte-identical (the deep6lib /
keystone migration, etc.). It does NOT verify correctness: a golden SHA of a buggy build just
faithfully locks in the bug.

  python tests/golden.py --check    # rebuild all, compare (exit 1 on any mismatch)
  python tests/golden.py --bless     # rebuild all, RECORD current SHAs into golden.json
  python tests/golden.py --list      # show configs + recorded goldens
  pytest tests/test_golden.py        # same checks under pytest

Discipline: a golden SHA is only meaningful once the build is RUNTIME-CONFIRMED by the owner —
`--bless` deliberately, after confirmation, not on first successful compile. Intentional changes
(a new feature, a keystone re-encode) legitimately change the SHA → re-test at runtime, then
`--bless` again. Requires deterministic builds (true here: fixed base + appended deterministic
bytes, no embedded timestamps).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = Path(__file__).resolve().parent / "golden.json"
NOCD = "exe_variants/deep6-gog-1.0b-hotfix2.exe"

# name -> argv (paths relative to ROOT; run with cwd=ROOT). "{out}" is replaced with the output path.
CONFIGS: dict[str, list[str]] = {
    "merged":      ["scripts/apply-merged.py", NOCD, "--output", "{out}"],
    "quicksave":   ["scripts/apply-quicksave-quickload.py", NOCD, "--apply", "--output", "{out}"],
    "skillscroll": ["skill-scroll/build-section.py", NOCD, "--output", "{out}"],
}


def build_sha(name: str) -> str:
    """Build one config from its pristine base into a temp file; return the output SHA-256."""
    argv = CONFIGS[name]
    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / f"{name}.exe"
        cmd = [sys.executable] + [a.replace("{out}", str(out)) for a in argv]
        r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
        if r.returncode != 0 or not out.exists():
            raise RuntimeError(f"build '{name}' failed (rc={r.returncode}):\n{r.stderr or r.stdout}")
        return hashlib.sha256(out.read_bytes()).hexdigest()


def load_golden() -> dict[str, str]:
    return json.loads(GOLDEN.read_text()) if GOLDEN.exists() else {}


def _bless() -> int:
    data = {name: build_sha(name) for name in CONFIGS}
    GOLDEN.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
    print(f"blessed {len(data)} configs -> {GOLDEN.relative_to(ROOT)}")
    for k, v in sorted(data.items()):
        print(f"  {k:12s} {v}")
    return 0


def _check() -> int:
    golden = load_golden()
    bad = 0
    for name in CONFIGS:
        exp = golden.get(name)
        got = build_sha(name)
        ok = (got == exp)
        bad += (not ok)
        if ok:
            print(f"OK    {name}")
        elif exp is None:
            print(f"MISS  {name}  (no golden — run --bless)")
        else:
            print(f"DIFF  {name}\n        expected {exp}\n        got      {got}")
    print(f"\n{'FAIL' if bad else 'PASS'}: {len(CONFIGS) - bad}/{len(CONFIGS)} match")
    return 1 if bad else 0


def _list() -> int:
    golden = load_golden()
    for name, argv in CONFIGS.items():
        print(f"{name:12s} {golden.get(name, '(unblessed)')}\n             {' '.join(argv)}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--check", action="store_true", help="rebuild all, compare to golden.json")
    g.add_argument("--bless", action="store_true", help="rebuild all, record current SHAs")
    g.add_argument("--list", action="store_true", help="show configs + recorded goldens")
    a = ap.parse_args(argv)
    if a.bless:
        return _bless()
    if a.list:
        return _list()
    return _check()


if __name__ == "__main__":
    raise SystemExit(main())
