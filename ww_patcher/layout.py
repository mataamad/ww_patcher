"""layout: what the patcher offers, and the fixed place of each part inside the D6PATCH section.

Every feature and shared dispatcher has a constant offset with room to grow, so switching one feature on
or off never moves another; an unselected feature's slot stays zero. Offsets count from the section start.
Once a patcher has been released, keep them stable: its manifest has them baked in.
"""
from __future__ import annotations

from deep6lib.pe import DEFAULT_VSIZE

# feature (apply-merged FEATURES) or dispatcher kind (deep6lib.patch.DISPATCHERS) -> (offset, size)
SLOTS: dict[str, tuple[int, int]] = {
    "quicksave":      (0x0000, 0x0800),
    "spell-keep":     (0x0800, 0x0400),
    "cutscene-anim":  (0x0C00, 0x0200),
    "serpent-height": (0x0E00, 0x0200),
    "dialogue-skip":  (0x1000, 0x1000),
    "skillscroll":    (0x2000, 0x2000),
    "present":        (0x4000, 0x0080),
    "render":         (0x4080, 0x0080),
    "voice":          (0x4100, 0x0080),
    "tick":           (0x4180, 0x0080),
    "refocus":        (0x4200, 0x0400),
}

# feature -> (checkbox label, description) for the command line and the installer
TEXT: dict[str, tuple[str, str]] = {
    "quicksave": ("Quicksave / quickload (F8 / F9)",
                  "F8 saves to the last slot, F9 loads it."),
    "spell-keep": ("Remember recent spells",
                   "Each character's recent spells survive entering towns, changing maps and loading."),
    "dialogue-skip": ("Skip dialogue",
                      "SKIP buttons for wild NPCs, shops, guilds and Gareth's Dream; SPACE also skips in shops "
                      "and in the wild. Shop chatter runs 3x faster."),
    "cutscene-anim": ("Restore Gareth's gestures",
                      "Gareth gestures as often as in the original retail game."),
    "skillscroll": ("Scrollable skills and traits",
                    "Scroll buttons on the level-up skill list and on the character sheet."),
    "serpent-height": ("Serpent Temple tunnel fix",
                       "The party can climb out of the flooded tunnel at the bottom of the Serpent Temple."),
    "refocus": ("Redraw after alt-tab",
                "Repaints the screen when you switch back to the game."),
}


def validate(features, kinds) -> None:
    """Every feature and dispatcher needs a slot, every feature needs a text, and no slots may overlap."""
    if set(SLOTS) != set(features) | set(kinds):
        raise ValueError(f"ww_patcher/layout.py SLOTS out of date: {sorted(set(SLOTS) ^ (set(features) | set(kinds)))}")
    if set(TEXT) != set(features):
        raise ValueError(f"ww_patcher/layout.py TEXT out of date: {sorted(set(TEXT) ^ set(features))}")
    end, last = 0, None
    for name, (off, size) in sorted(SLOTS.items(), key=lambda kv: kv[1]):
        if off < end or off % 16:
            raise ValueError(f"slot {name} at {off:#x} overlaps {last} or is not 16-byte aligned")
        end, last = off + size, name
    if end > DEFAULT_VSIZE:
        raise ValueError(f"slots end at {end:#x}, past the section ({DEFAULT_VSIZE:#x})")
