# Full trait-grant census (DEEP6 / Wizards & Warriors)

Every one of the 66 traits (the per-PC bitfield at `PC+0x190`), how a **player
character** can obtain it, and which are not grantable at all. Derived read-only
from `deep6-hp-patch-1.00.exe`; regenerate the source data with
`python scripts/trait-info.py`. Mechanism/addresses in
[../../18-trait-system-and-obtainment.md](../../18-trait-system-and-obtainment.md).

**Method.** Traits are only ever set by `GivePCTrait_` (`0x580fab`). All 9 call
sites in the exe were enumerated and their trait source resolved:

| Channel | Site | Traits | Coverage |
|---|---|---|---|
| **Race** (free, at creation) | `CreateChar_`→`GetPCClanTrait_` | 10 (one per race) | table @`0x44004c` — exact |
| **Class signature** (free, when holding the advanced class) | `GMExecuteCode_`→`GetPCRoleTrait_` | 11 (one per advanced class) | table @`0x4400d8` — exact |
| **Guild training** (buy with gold + guild rank) | `GUILDTrainTrait_` | 27 | `GetTrainFlags_` menus — exact |
| **Polymorph** (temporary) | `ApplyPolymorph_`/`PolyMorph_` | Boogreism (42) | fixed |
| **Item INVOKE** (e.g. the Golden Lamp) | `PCItemBox_`→ reward-granter `0x5765a8` (`InvokeTheItem_`) → `GivePCTrait_` | item's reward @ item+0x296 (e.g. Arm of Argus 41) | item-data-driven |
| **Spell/effect** (special) | `ExecuteCode_` fragment @`0x4ab0cf` (+2 mis-attributed twins) | param-driven, targets a monster/PC record | not a character-progression grant |
| GM-script give-trait (op `0x15`/5) | `GMExecuteCode_` @`0x54d2be` | **0 — unused in all 21 town scripts** | exact |

Wild-NPC **dialogue** cannot grant traits: `ExecuteCode_`'s only `GivePCTrait_` is
the spell/effect fragment above, not a dialogue opcode. So the character-trait
channels are exactly **race + class-signature + guild-training**.

## Summary

- **46 / 66 obtainable** by a PC (44 permanent character traits; +Boogreism via polymorph; +Arm of Argus via the Golden Lamp).
- **20 / 66 not grantable to a PC** by any *currently-mapped* channel — monster/summon abilities,
  spell-effect states, or cut content (incl. **Heroic Legacy**). Some may yet be rare item-INVOKE
  rewards (only the Golden Lamp's reward field is decoded so far).

## Full table

Guild ranks shown are the minimum guild rank to train (code gate `edi > N` ⇒ rank `N+1`).

| bit | trait | how obtained | train cost |
|--:|---|---|--:|
| 0 | War Cry | race: Dwarf | 500 |
| 1 | Giant Strike | — none — | 10000 |
| 2 | Ironmight | train: SMIT r5 | 2500 |
| 3 | Fury | class: Barbarian | 2500 |
| 4 | Spellfire | — none — | 10000 |
| 5 | Guardian Ward | — none — | 10000 |
| 6 | Sneak | train: PAWN r2 | 500 |
| 7 | Hawks Brow | class: Ranger | 5000 |
| 8 | Trickery | train: PAWN r4 | 5000 |
| 9 | Anc.Guide | class: Samurai | 5000 |
| 10 | Noble Cause | class: Paladin | 5000 |
| 11 | Berserk | — none — | 10000 |
| 12 | Spirit Shield | train: DOJO r3 | 5000 |
| 13 | Lethal Fist | train: DOJO r3 | 10000 |
| 14 | Mana Seed | race: Oomphaz | 10000 |
| 15 | Backstab | class: Assassin · train: PAWN r6 / DOJO r5 | 5000 |
| 16 | Enlightnment | train: DOJO r6 | 50000 |
| 17 | Soul Bane | — none — | 25000 |
| 18 | Firebrand | — none — | 10000 |
| 19 | Mindspeak | — none — | 10000 |
| 20 | Snakeskin | race: Lizzord | 5000 |
| 21 | Invinc.Will | class: Valkyrie | 10000 |
| 22 | Divine Aura | — none — | 10000 |
| 23 | Double Strike | train: SMIT r4 / DOJO r4 | 2500 |
| 24 | Mercury Heel | — none — | 5000 |
| 25 | Stun Blow | train: SMIT r5 | 2500 |
| 26 | Dodge | race: Pixie | 5000 |
| 27 | Fletchery | train: SMIT r5 | 2500 |
| 28 | Ancient Lore | class: Warlock · train: MAGE r3 / TEMPLE r3 / PAWN r3 | 500 |
| 29 | Blacksmith | train: SMIT r3 | 500 |
| 30 | Occultist | train: MAGE r4 | 1000 |
| 31 | Cabalist | train: TEMPLE r4 | 1000 |
| 32 | Healer | train: TEMPLE r5 | 5000 |
| 33 | Scroll Lore | train: MAGE r5 | 5000 |
| 34 | Merchant | train: PAWN r3 | 500 |
| 35 | Quick Learner | race: Elf | 10000 |
| 36 | Soul Drain | — none — | 50000 |
| 37 | Iron Lung | train: PAWN r5 | 5000 |
| 38 | Grave Bind | class: Zenmaster | 50000 |
| 39 | Nature Keeper | class: Monk | 10000 |
| 40 | Faery Wings | — none — | 5000 |
| 41 | Arms of Argus | **item: INVOKE the Golden Lamp** (the Jinni "Argus" wish) | 25000 |
| 42 | Boogreism | polymorph only (temporary) | 50000 |
| 43 | Vampyrism | — none — | 50000 |
| 44 | Crusade | train: TEMPLE r5 | 5000 |
| 45 | Oath of Swords | train: SMIT r6 | 5000 |
| 46 | Oath of Scrolls | train: MAGE r6 / TEMPLE r6 | 5000 |
| 47 | Arcane Void | — none — | 25000 |
| 48 | Bloodscent | race: Gourk | 10000 |
| 49 | Blood Realm | — none — | 25000 |
| 50 | Regeneration | — none — | 50000 |
| 51 | Night Vision | race: Whiskah | 10000 |
| 52 | Lucky Charm | race: Gnome | 10000 |
| 53 | Gold Digger | race: Ratling | 10000 |
| 54 | Tiger Strike | train: DOJO r3 | 5000 |
| 55 | Quickspeak | train: MAGE r5 / TEMPLE r5 | 5000 |
| 56 | Deadfall | train: PAWN r4 / DOJO r3 | 1000 |
| **57** | **Heroic Legacy** | **— none — (documented in manual; cut/unused)** | 25000 |
| 58 | Guard.Angel | — none — | 50000 |
| 59 | Chi-Master | train: DOJO r5 | 25000 |
| 60 | Dragon Fire | — none — | 50000 |
| 61 | Cloak of Night | class: Ninja · train: PAWN r5 / DOJO r3 | 5000 |
| 62 | Evil Eye | — none — | 50000 |
| 63 | Vamp. Breath | — none — | 10000 |
| 64 | Nat.Leader | race: Human | 10000 |
| 65 | Musician | class: Bard · train: PAWN r2 | 1000 |

## Not grantable to a PC (21)

No race, class-signature, or guild-training path. These are monster/summon
abilities, spell-effect states, or cut content — a PC can only have them via the
roster editor or a save edit:

`1 Giant Strike · 4 Spellfire · 5 Guardian Ward · 11 Berserk · 17 Soul Bane ·
18 Firebrand · 19 Mindspeak · 22 Divine Aura · 24 Mercury Heel · 36 Soul Drain ·
40 Faery Wings · 43 Vampyrism · 47 Arcane Void · 49 Blood Realm ·
50 Regeneration · 57 Heroic Legacy · 58 Guard.Angel · 60 Dragon Fire · 62 Evil Eye ·
63 Vamp. Breath`

(Excluded because they ARE reachable by a non-standard channel: 42 Boogreism via the
polymorph spell (temporary); 41 Arm of Argus via INVOKING the Golden Lamp item.)

> **Caveat added after the Argus finding:** the **item-INVOKE** channel grants traits
> from an item's reward field (item+0x296). Only the Golden Lamp → Arm of Argus is
> confirmed; other special items may grant other traits on INVOKE (the trickster-lamp
> outcomes "Transforms"/"Demon-Possessed" hint at Boogreism/Vampyrism). A full item-data
> scan (item records' +0x296 reward) would sub-classify more of the list above — several
> "monster ability / cut" entries may actually be rare item rewards. **Heroic Legacy (57)
> remains granted by nothing** (no race/class/train/script/polymorph/item-invoke path).

Many read as monster attacks (Dragon Fire, Vamp. Breath, Evil Eye, Regeneration,
Vampyrism, Soul Drain): the trait bitfield is shared with the monster record
format, and the `ExecuteCode_` spell fragment sets these bits on monster/summon
records. **Heroic Legacy** is the standout that *should* be a player trait — the
manual documents it and `PCLevelUp_` honours it — but nothing in the shipped
data grants it.

## Caveat

Fully verified: race, class-signature, guild-training, GM-script (the PC
character-trait channels). **Not** exhaustively enumerated: the `ExecuteCode_`
spell/effect parameters and monster-ability data that would sub-classify the 21
"none" traits into "monster ability" vs "truly cut". That distinction doesn't
change the player-facing result (none of the 21 is a normal character trait), and
Heroic Legacy is confirmed cut regardless.
