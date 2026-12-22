#!/usr/bin/env python3
"""apply-merged.py -- build ONE W&W exe with all fixes, in an added D6PATCH section.

The free space at the end of the code section is about 432 B, far too little, so this appends a 64 KB
section (executable and writable, deep6lib/pe.py) and gives each feature a region of it. Only small
detours are written into the game's own code. Always build FROM the pristine base
(exe_variants/deep6-gog-1.0b-hotfix2.exe): every hook site is compared with its original bytes first, so a
wrong or already patched exe is refused.

Each feature lives in its own script as `feat_xxx(out, sec, alloc, subs) -> description`. Features that
need the same hook site append a routine to subs["present" | "render" | "voice" | "tick"], and one shared
dispatcher per kind calls them all (deep6lib/patch.py, DISPATCHERS).

ww_patcher builds through the same build(), with a fixed slot per feature.
The intro skip and the quest fix are GMDATA.PAK edits, not exe code, so they are separate scripts.

Usage:
  python scripts/apply-merged.py exe_variants/deep6-gog-1.0b-hotfix2.exe --output deep6-merged.exe
  python scripts/apply-merged.py BASE --list
  python scripts/apply-merged.py BASE --only quicksave --output OUT
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from deep6lib import pe  # noqa: E402
from deep6lib.files import BASE_SHA, atomic_write, load_script, sha256  # noqa: E402
from deep6lib.patch import DISPATCHERS, Alloc, new_subs  # noqa: E402


def _feature(name: str, script: str, func: str):
    return name, getattr(load_script(ROOT / script), func)


FEATURES = [
    # F8 quick-save (chime + "QUICKSAVED") / F9 quick-load
    _feature("quicksave", "scripts/apply-quicksave-quickload.py", "feat_quicksave"),
    # each character's spell history survives towns, map changes and loading
    _feature("spell-keep", "scripts/apply-spell-keep.py", "feat_spell_keep"),
    # SKIP buttons and SPACE for wild NPCs, shops/guilds and Gareth's Dream; faster shop chatter
    _feature("dialogue-skip", "scripts/apply-dialogue-skip.py", "feat_dialogue_skip"),
    # Gareth's gestures as often as in the retail game
    _feature("cutscene-anim", "scripts/apply-cutscene-anim-fix.py", "feat_cutscene_anim"),
    # scrolling skill and trait lists, on level-up and on the character sheet
    _feature("skillscroll", "skill-scroll/build-section.py", "feat_skillscroll"),
    # the party can climb out of the flooded Serpent Temple tunnel
    _feature("serpent-height", "scripts/apply-serpent-height.py", "feat_serpent_height"),
    # repaint every screen after alt-tab
    _feature("refocus", "scripts/apply-refocus.py", "feat_refocus"),
]


class Placed(NamedTuple):
    name: str            # feature name, or "<kind>-chain" for a shared dispatcher
    offset: int          # from the start of D6PATCH
    used: int
    desc: str


def build(base: bytes, only=None, slots=None):
    """Returns (exe bytes, section, [Placed]).

    only   feature names to include (default: all)
    slots  None: pack everything one after another. Otherwise {feature or dispatcher kind: (offset, size)},
           and each gets only its own slot, so what else is selected never moves it."""
    unknown = set(only or ()) - {name for name, _ in FEATURES}
    if unknown:
        raise RuntimeError(f"unknown feature(s) {sorted(unknown)}; known: {', '.join(n for n, _ in FEATURES)}")
    data, sec = pe.add_section(base)
    out, subs, report, shared = bytearray(data), new_subs(), [], Alloc(sec)

    def room(name: str) -> Alloc:
        if slots is None:
            return shared
        offset, size = slots[name]
        return Alloc({"va": sec["va"] + offset, "vsize": size})

    for name, feat in FEATURES:
        if only is None or name in only:
            alloc = room(name)
            start = alloc.region(0)                    # aligned start
            desc = feat(out, sec, alloc, subs)
            report.append(Placed(name, start - sec["va"], alloc.cur - start, desc))
    for d in DISPATCHERS:
        if subs[d.kind]:
            va, size = d.install(out, sec, room(d.kind), subs[d.kind])
            report.append(Placed(f"{d.kind}-chain", va - sec["va"], size,
                                 f"{d.kind} dispatcher @ {va:#x} -> " + " -> ".join(n for n, _ in subs[d.kind])))
    return bytes(out), sec, report


def print_report(report) -> None:
    for p in report:
        print(f"  +{p.offset:#06x} {p.used:>5} B  {p.desc}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("exe", type=Path)
    ap.add_argument("--output", type=Path)
    ap.add_argument("--only", help="comma-separated features (default: all)")
    ap.add_argument("--list", action="store_true", help="list the features and exit")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args(argv)
    if a.list:
        print("features:", ", ".join(n for n, _ in FEATURES))
        return 0
    try:
        base = a.exe.read_bytes()
        if sha256(base) != BASE_SHA and not a.force:
            raise RuntimeError(f"base is not the pristine hotfix2 (sha {sha256(base)[:16]}...); use --force")
        out, sec, report = build(base, a.only.split(",") if a.only else None)
        print(f"D6PATCH @ {sec['va']:#x} ({sec['vsize'] // 1024} KB):")
        print_report(report)
        if not a.output:
            print("(dry run: pass --output to write)")
            return 0
        atomic_write(a.output, out)
        print(f"[ok] {a.output}\n  output SHA-256: {sha256(out)}")
        return 0
    except RuntimeError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
