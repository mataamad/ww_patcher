#!/usr/bin/env python3
"""Consolidated trait reference for DEEP6: name, how it's granted, training price.

Pulls three exe tables (read-only) and joins them with the trait names recovered
from the WnW Roster Editor (see analysis/levelup/data/names-from-roster-editor.md):

  * race    -> trait   : GetPCClanTrait_  jump table @ 0x44004c  (applied at creation)
  * class   -> trait   : GetPCRoleTrait_ jump table @ 0x4400d8  (class signature ability)
  * trait   -> price   : guild training price table @ 0x5ed018  (buyable via GUILDTrainTrait_)

Traits themselves are a per-PC bitfield at PC+0x190; HasPCTrait_(pc,N) tests bit N,
GivePCTrait_ @0x580fab sets it. See 18-trait-system-and-obtainment.md.

    python scripts/trait-info.py            # full table
    python scripts/trait-info.py 57         # one trait
"""
from __future__ import annotations
import struct, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from deep6lib.files import HP_EXE  # noqa: E402
from deep6lib.pe import PE  # noqa: E402

TRAITS = ["War Cry","Giant Strike","Ironmight","Fury","Spellfire","Guardian Ward","Sneak",
 "Hawks Brow","Trickery","Anc.Guide","Noble Cause","Berserk","Spirit Shield","Lethal Fist",
 "Mana Seed","Backstab","Enlightnment","Soul Bane","Firebrand","Mindspeak","Snakeskin",
 "Invinc.Will","Divine Aura","Double Strike","Mercury Heel","Stun Blow","Dodge","Fletchery",
 "Ancient Lore","Blacksmith","Occultist","Cabalist","Healer","Scroll Lore","Merchant",
 "Quick Learner","Soul Drain","Iron Lung","Grave Bind","Nature Keeper","Faery Wings",
 "Arms of Argus","Boogreism","Vampyrism","Crusade","Oath of Swords","Oath of Scrolls",
 "Arcane Void","Bloodscent","Blood Realm","Regeneration","Night Vision","Lucky Charm",
 "Gold Digger","Tiger Strike","Quickspeak","Deadfall","Heroic Legacy","Guard.Angel",
 "Chi-Master","Dragon Fire","Cloak of Night","Evil Eye","Vamp. Breath","Nat.Leader","Musician"]
RACES = ["Human","Elf","Dwarf","Gnome","Pixie","Oomphaz","Whiskah","Gourk","Ratling","Lizzord"]
CLASSES = ["Warrior","Wizard","Priest","Rogue","Ranger","Bard","Samurai","Paladin","Barbarian",
 "Monk","Ninja","Warlock","Assassin","Valkyrie","Zenmaster"]
# recovered from the jump tables (see docstring):
RACE_TRAIT = {0:64,1:35,2:0,3:52,4:26,5:14,6:51,7:48,8:53,9:20}
CLASS_TRAIT = {4:7,5:65,6:9,7:10,8:3,9:39,10:61,11:28,12:15,13:21,14:38}
PRICE_TABLE_VA = 0x5ed018
# guild -> [(trait, min_rank)] offered for training, decoded from GetTrainFlags_ (0x52d798).
# rank gate in the code is `edi > N`, so min guild rank to buy = N+1.
GUILD_OFFERS = {
 "SMIT":  [(29,3),(23,4),(2,5),(25,5),(27,5),(45,6)],
 "MAGE":  [(28,3),(30,4),(33,5),(55,5),(46,6)],
 "TEMPLE":[(28,3),(31,4),(32,5),(44,5),(55,5),(46,6)],
 "PAWN":  [(6,2),(65,2),(28,3),(34,3),(8,4),(56,4),(37,5),(61,5),(15,6)],
 "DOJO":  [(12,3),(13,3),(61,3),(56,3),(54,3),(23,4),(15,5),(59,5),(16,6)],
}
TRAIN_BY_TRAIT = {}
for g, lst in GUILD_OFFERS.items():
    for t, r in lst:
        TRAIN_BY_TRAIT.setdefault(t, []).append(f"{g}>=r{r}")


def main() -> int:
    img = PE(HP_EXE.read_bytes())
    price = [struct.unpack_from("<i", img.read(PRICE_TABLE_VA + i * 4, 4), 0)[0] for i in range(66)]
    race_by_trait, class_by_trait = {}, {}
    for r, t in RACE_TRAIT.items():
        race_by_trait.setdefault(t, []).append(RACES[r])
    for c, t in CLASS_TRAIT.items():
        class_by_trait.setdefault(t, []).append(CLASSES[c])

    want = int(sys.argv[1]) if len(sys.argv) > 1 else None
    print(f"{'bit':>3}  {'trait':<16} {'train$':>7}  granted-by")
    for n in range(66):
        if want is not None and n != want:
            continue
        src = []
        if n in race_by_trait:  src.append("race:" + "/".join(race_by_trait[n]))
        if n in class_by_trait: src.append("class-sig:" + "/".join(class_by_trait[n]))
        if n in TRAIN_BY_TRAIT: src.append("train:" + ",".join(TRAIN_BY_TRAIT[n]))
        if not src:             src.append("** NOT GRANTED BY ANYTHING (town side) **")
        print(f"{n:>3}  {TRAITS[n]:<16} {price[n]:>7}  {'; '.join(src)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
