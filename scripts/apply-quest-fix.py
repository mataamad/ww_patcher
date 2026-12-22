#!/usr/bin/env python3
"""Fix the two Brimloch Roon guild quests you can never get in normal play (GMDATA.PAK data edits).

Both come from the same slip in the original scripts: the quest turn-in writes the finished state to the
PREVIOUS quest's journal key, so the finished quest stays "accepted" forever. Of every quest in
GMDATA.PAK these are the only two that are accepted but never marked finished (audit in
analysis/quests/quest-order-fix.md).

  Talon's Fang   dir[15] = Miruth, Guild of the Shadow. Turning in the Leprechaun quest (key 0x2e) writes
                 key 0x2d (Talrik). 0x2e stays 1, and the offer router at +0x5f9 says "there ain't much
                 to do" while 0x2e == 1. It also pays the 5000 XP again on every visit.
                 +0x0a8, +0x0dd   SET_JRNL 0x2d := 2  ->  SET_JRNL 0x2e := 2

  Shrine/Aegis   dir[19] = Sabastio, League of Sorcery. Turning in Aegis (key 0x34) writes 0x33 (Seed), so
                 it pays 5000 XP on every visit.  +0x14f  0x33 -> 0x34
                 The offer is also refused once the shrine is open, which the Seed quest before it needs.
                 +0x638   GOTO +0x674 (refuse)  ->  GOTO +0x63b (offer)
                 The turn-in only needs the shrine open and the quest accepted, so it completes normally.

Saves already stuck on the Leprechaun quest repair themselves on the next talk to Miruth.

The first version of this patch (Dec 2026) edited the wrong scripts: 0x62c3 is Duke Brinsly at the Town
Hall, and 0x7a99/0x7a9b tested "Mada Mabbig is dead". If those bytes are found they are put back.

Writes a new PAK, never overwrites the input.
    python scripts/apply-quest-fix.py [--pak <in>] [--out <out>]
"""
from __future__ import annotations
import argparse
from pathlib import Path

DEFAULT_PAK = Path("C:/Games/Wizards and Warriors/GMDATA.PAK")
MIRUTH, SABASTIO = 0x589d, 0x746c

# (file offset of instruction, original bytes, patched bytes, what)
EDITS = [
    (MIRUTH + 0x0a8, "23ffff2d0000 0200", "23ffff2e0000 0200", "Leprechaun turn-in (stone already found)"),
    (MIRUTH + 0x0dd, "23ffff2d0000 0200", "23ffff2e0000 0200", "Leprechaun turn-in"),
    (SABASTIO + 0x14f, "23ffff330000 0300", "23ffff340000 0300", "Aegis turn-in"),
    (SABASTIO + 0x638, "077406", "073b06", "Aegis offer when the shrine is already open"),
]
# (offset, original, value written by the withdrawn first version)
WITHDRAWN = [(0x62c3, 0xc2, 0xac), (0x7a99, 0x0b, 0x08), (0x7a9b, 0x19, 0xc8)]


def patch(data: bytes) -> tuple[bytes, list[str]]:
    d, log = bytearray(data), []
    for off, orig, bad in WITHDRAWN:
        if d[off] == bad:
            d[off] = orig
            log.append(f"{off:#x}: {bad:#04x} -> {orig:#04x}  (undo withdrawn edit)")
        elif d[off] != orig:
            raise SystemExit(f"{off:#x} is {d[off]:#x}: not a GMDATA.PAK this knows")
    for off, old, new, what in EDITS:
        old, new = bytes.fromhex(old), bytes.fromhex(new)
        cur = bytes(d[off:off + len(old)])
        if cur == old:
            d[off:off + len(new)] = new
            log.append(f"{off:#x}: {old.hex(' ')} -> {new.hex(' ')}  ({what})")
        elif cur != new:
            raise SystemExit(f"{off:#x} is {cur.hex(' ')}: not a GMDATA.PAK this knows")
    return bytes(d), log


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pak", type=Path, default=DEFAULT_PAK)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    new, log = patch(a.pak.read_bytes())
    out = a.out or a.pak.with_name("GMDATA-questfix.PAK")
    if out.resolve() == a.pak.resolve():
        raise SystemExit("--out must differ from --pak")
    out.write_bytes(new)
    print("\n".join(log) or "already patched")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
