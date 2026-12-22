#!/usr/bin/env python3
"""Extract the level-up / progression data tables into analysis/levelup/data/.

Read-only. Pulls the per-class HP-die table and XP-threshold table directly from
the executable (section-aware), and writes the derived cumulative XP curve and
skill-level thresholds computed from the exact integer recurrences recovered in
CurrentPCLevel_ (XP), RollHpMax_ (HP) and SkillAtLevel_/SkillLevel_ (skills).

    python scripts/dump-levelup-tables.py
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))
from deep6lib.files import HP_EXE  # noqa: E402
from deep6lib.pe import PE  # noqa: E402

OUT = PROJECT / "analysis" / "levelup" / "data"

HP_DIE_TABLE = 0x5D4C58   # stride 8: +0 = die, +4 = vitality divisor
XP_TABLE = 0x5D4858       # stride 12: +0 = base, +4 = numerator, +8 = denominator
NUM_CLASSES = 15


def xp_curve(base, num, den, cap=250000, levels=20):
    """Exact CurrentPCLevel_ recurrence: cumulative XP to REACH each level."""
    out = {1: 0, 2: base}
    cumulative = delta = base
    for lvl in range(3, levels + 1):
        delta = (num * delta) // den
        if delta > cap:
            delta = cap
        cumulative += delta
        out[lvl] = cumulative
    return out


def skill_raw_for_level(L):
    """SkillAtLevel_: raw skill points needed to REACH skill level L (thresholds x1.5)."""
    total, T = 0, 100
    for _ in range(L):
        total += T
        T = (T * 3) // 2
    return total


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    img = PE(HP_EXE.read_bytes())

    def dword(va):
        return struct.unpack_from("<i", img.read(va, 4), 0)[0]

    # 1. HP die table.
    lines = ["class\thp_die\tvit_divisor\t; RollHpMax_ rolls 1..die/level; L1 vit bonus = Vit//div"]
    for c in range(NUM_CLASSES):
        die = dword(HP_DIE_TABLE + c * 8)
        div = dword(HP_DIE_TABLE + c * 8 + 4)
        lines.append(f"{c}\t{die}\t{div}")
    (OUT / "hp-dice-by-class.tsv").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # 2. XP base table + derived cumulative curve.
    lines = ["class\tbase\tnum\tden\tL2\tL3\tL4\tL5\tL6\tL7\tL8\tL10\tL15\tL20"]
    for c in range(NUM_CLASSES):
        base = dword(XP_TABLE + c * 12)
        num = dword(XP_TABLE + c * 12 + 4)
        den = dword(XP_TABLE + c * 12 + 8)
        t = xp_curve(base, num, den)
        cols = [t[l] for l in (2, 3, 4, 5, 6, 7, 8, 10, 15, 20)]
        lines.append(f"{c}\t{base}\t{num}\t{den}\t" + "\t".join(str(x) for x in cols))
    (OUT / "xp-thresholds-by-class.tsv").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # 3. Skill-level thresholds (class-independent).
    lines = ["skill_level\ttotal_raw_required\tincrement_from_prev"]
    prev = 0
    for L in range(1, 13):
        raw = skill_raw_for_level(L)
        lines.append(f"{L}\t{raw}\t{raw - prev}")
        prev = raw
    (OUT / "skill-level-thresholds.tsv").write_text("\n".join(lines) + "\n", encoding="utf-8")

    for name in ("hp-dice-by-class.tsv", "xp-thresholds-by-class.tsv", "skill-level-thresholds.tsv"):
        print(f"  wrote analysis/levelup/data/{name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
