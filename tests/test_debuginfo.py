"""Symbol names must sit on the right addresses (they were shifted by one record until 2026-12-22)."""
import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from deep6lib import debuginfo  # noqa: E402

GOG = ROOT / "exe_variants" / "deep6-gog-1.0b-hotfix2.exe"
OTHERS = [ROOT / "exe_variants" / n for n in ("deep6-retail-disc1.exe", "deep6-hp-patch-1.00.exe")]
EXES = [GOG] + [p for p in OTHERS if p.exists()]


@pytest.mark.parametrize("exe", EXES, ids=lambda p: p.stem)
def test_every_symbol_is_inside_its_own_module(exe):
    info = debuginfo.load(exe)
    assert len(info.records) > 8000
    assert [r for r in info.records if info.module_at(r.seg, r.off) != r.mod] == []


def test_window_procedure_is_the_one_the_game_registers():
    info = debuginfo.load(GOG)
    va = {r.name: info.seg_base[r.seg] + r.off for r in info.records}
    data = GOG.read_bytes()
    start = 0x400 + va["_WinMain@16"] - 0x410000
    assert struct.pack("<I", va["_WndProc@16"]) in data[start:start + 0x400]
