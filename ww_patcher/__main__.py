"""ww_patcher CLI (prototype).

Patch our fixes onto a GOG 1.0b hotfix2 deep6.exe, each feature independently on/off, backup +
replace in place. Always builds FROM the pristine base (deep6.exe.bak) so re-running to change the
selection is safe and idempotent.

    python -m ww_patcher --list
    python -m ww_patcher "C:/Games/Wizards and Warriors/deep6.exe"                 # all features, in place
    python -m ww_patcher "C:/Games/.../deep6.exe" --only quicksave,skillscroll     # just these two
    python -m ww_patcher "C:/Games/.../deep6.exe" --off refocus,cutscene-anim      # all except these
    python -m ww_patcher exe_variants/deep6-gog-1.0b-hotfix2.exe --output /tmp/out.exe --dry-run
"""
from __future__ import annotations

import argparse
from pathlib import Path

from deep6lib import pe
from deep6lib.files import BASE_SHA, atomic_write, sha256
from ww_patcher.build import AM, FEATURE_ORDER, build_fixed
from ww_patcher.layout import TEXT


def _resolve_exe(p: Path) -> Path:
    return p / "deep6.exe" if p.is_dir() else p


def _pristine_base(target: Path) -> bytes:
    """Return the pristine base bytes, creating deep6.exe.bak on first run. Errors clearly if the
    install isn't a clean GOG 1.0b hotfix2."""
    bak = target.with_suffix(target.suffix + ".bak")
    if bak.exists():
        data = bak.read_bytes()
        if sha256(data) != BASE_SHA:
            raise SystemExit(f"error: {bak.name} is not pristine GOG 1.0b hotfix2 "
                             f"(sha {sha256(data)[:16]}…); remove it and restore a clean deep6.exe")
        return data
    cur = target.read_bytes()
    if sha256(cur) == BASE_SHA:
        atomic_write(bak, cur)                      # first run: snapshot the pristine exe
        print(f"  backup: {bak.name}")
        return cur
    # not pristine and no backup — refuse rather than patch an unknown/already-patched exe
    patched = pe.find_section(cur) is not None
    why = "already patched (has D6PATCH)" if patched else f"unexpected base (sha {sha256(cur)[:16]}…)"
    raise SystemExit(f"error: {target.name} is {why} and there is no {bak.name}.\n"
                     f"       Restore a clean GOG 1.0b hotfix2 deep6.exe (sha {BASE_SHA[:16]}…) first.")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="ww_patcher", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("target", nargs="?", type=Path, help="deep6.exe (or the game folder)")
    ap.add_argument("--only", help="comma-separated features to enable (default: all)")
    ap.add_argument("--off", help="comma-separated features to disable (from all)")
    ap.add_argument("--output", type=Path, help="write here instead of backup+replace in place")
    ap.add_argument("--dry-run", action="store_true", help="build + report, write nothing")
    ap.add_argument("--list", action="store_true", help="list features and exit")
    a = ap.parse_args(argv)

    if a.list or not a.target:
        print("features (all on by default):")
        for n in FEATURE_ORDER:
            print(f"  {n:<15} {TEXT[n][1]}")
        return 0

    if a.only and a.off:
        raise SystemExit("error: use --only OR --off, not both")
    enabled = set(a.only.split(",")) if a.only else set(FEATURE_ORDER)
    if a.off:
        enabled -= set(a.off.split(","))
    if not enabled:
        raise SystemExit("error: no features selected")

    target = _resolve_exe(a.target)
    if not target.exists():
        raise SystemExit(f"error: not found: {target}")

    # base bytes: for in-place we manage a .bak; for --output we read the given file directly
    if a.output:
        base = target.read_bytes()
        if sha256(base) != BASE_SHA:
            raise SystemExit(f"error: {target.name} is not GOG 1.0b hotfix2 (sha {sha256(base)[:16]}…)")
    else:
        base = _pristine_base(target)

    try:
        out, sec, report = build_fixed(base, enabled)
    except RuntimeError as e:
        raise SystemExit(f"error: {e}")

    print(f"D6PATCH @ {sec['va']:#x}; {len(enabled)} feature(s):")
    AM.print_report(report)
    print(f"  output SHA-256: {sha256(out)}")

    if a.dry_run:
        print("(dry run — nothing written)")
        return 0
    dest = a.output if a.output else target
    atomic_write(dest, out)
    print(f"[ok] wrote {dest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
