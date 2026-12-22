#!/usr/bin/env python3
"""Skip the Gareth's Dream speech at the start of a new game, by changing 3 bytes of GMDATA.PAK.

The speech is a guild script: dir[22] at file 0x80d7, 117 bytes, with its text in dir[54]. On the first visit:

    +0x17  SET_RWD 1, +0x1a JOURNAL 0      setup, still runs
    +0x1d  RESPONSE 1 ... RESPONSE 27      the speech
    +0x6e  RWD, then the end               still runs

The first line becomes a jump past the last one, so only the 27 spoken lines are lost. Works for new games and
"reset adventures", with any exe. The merged build's skip buttons are the alternative that keeps the speech.

    python scripts/apply-intro-skip.py "C:/Games/Wizards and Warriors/GMDATA.PAK"                      # dry run
    python scripts/apply-intro-skip.py "C:/Games/Wizards and Warriors/GMDATA.PAK" --apply --in-place
    python scripts/apply-intro-skip.py "C:/Games/Wizards and Warriors/GMDATA.PAK" --restore --in-place
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from deep6lib import bytepatch  # noqa: E402

PATCH = bytepatch.BytePatch(
    site=0x80F4, old=bytes.fromhex("080100"), new=bytes.fromhex("076E00"),
    old_text="RESPONSE 1 (first line of the speech)", new_text="GOTO +0x6e (past the last line)",
    region=(0x80D7, 0x75), region_sha256="1637f2bc36dc4105fbcc32b9dfaac28257d84ecbd484f7a05b090866d212ff28",
    targets=(("GMDATA.PAK as shipped (retail, GOG, HP and Ross builds)",
              "e7833b5b33d59138d960f8f1cb1e99d85096fa313e163f0fe64c8f1eada82dc3",
              "cf3b2be7ac5489c57fb94610193db3d2338fba630f9a8eedf8095a2861a1459d"),))

if __name__ == "__main__":
    raise SystemExit(bytepatch.main(PATCH, __doc__))
