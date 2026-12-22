"""build: apply the selected features to a base exe, each in its fixed slot (layout.py)."""
from __future__ import annotations

from deep6lib.files import ROOT, load_script
from deep6lib.patch import DISPATCHERS
from ww_patcher.layout import SLOTS, validate

AM = load_script(ROOT / "scripts" / "apply-merged.py")
FEATURE_ORDER = [name for name, _ in AM.FEATURES]        # a feature's index is its bit in the client's mask
validate(FEATURE_ORDER, [d.kind for d in DISPATCHERS])


def build_fixed(base: bytes, enabled):
    """Returns (exe bytes, section, [Placed])."""
    return AM.build(base, enabled, SLOTS)
