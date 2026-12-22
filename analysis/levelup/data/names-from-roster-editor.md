# Names & trait-bit map (from the WnW Roster Editor)

Race, class, attribute, skill and **trait** names recovered from *WnW Roster
Editor 1.1* (`Wizards And Warriors Charactoreditor.zip`, Fendris / urtools.de,
Nov 2000), a VB6 editor for `ROSTER.DAT`. Strings extracted as UTF‑16LE from the
editor exe (read-only). The editor edits the same serialized PC record the game
uses, so these are the developer-facing names.

**Confidence.** The trait-bit ordering is **confirmed** `[C]`: two traits the
level-up code tests by number land exactly on their mechanical meaning —
bit 16 = *Enlightnment* (the `+2` skill-level bonus in `SkillLevel_`) and
bit 35 = *Quick Learner* (the `+25` skill-raise bonus in `ChooseSkill_`).
Race/class indices are confirmed by cross-checks (frail HP races {1,4,8} =
Elf/Pixie/Ratling; Barbarian=8 has the top HP die d14; Wizard=1/Warlock=11 the
d5). The attribute slot↔name mapping is `[I]` inferred (editor display order,
corroborated by the derived-stat formulas — Strength at slot 4/`@0x26` carries
5× weight in the carry-capacity stat).

## Races  (word@0x1a)
`0` Human · `1` Elf · `2` Dwarf · `3` Gnome · `4` Pixie · `5` Oomphaz ·
`6` Whiskah · `7` Gourk · `8` Ratling · `9` Lizzord
→ frail races (−1 HP/level) = **1 Elf, 4 Pixie, 8 Ratling**.

## Classes  (word@0x1c) — with recovered HP die
| # | Class | HP die | # | Class | HP die |
|--:|---|--:|--:|---|--:|
| 0 | Warrior | d10 | 8 | Barbarian | **d14** |
| 1 | Wizard | d5 | 9 | Monk | d8 |
| 2 | Priest | d7 | 10 | Ninja | d8 |
| 3 | Rogue | d6 | 11 | Warlock | d5 |
| 4 | Ranger | d8 | 12 | Assassin | d10 |
| 5 | Bard | d6 | 13 | Valkyrie | d12 |
| 6 | Samurai | d10 | 14 | Zenmaster | d12 |
| 7 | Paladin | d12 | | | |

## Attributes  (8 words at PC+0x1e … 0x2c) `[I]`
`[0]@0x1e` Intelligence · `[1]@0x20` Spirituality · `[2]@0x22` Will ·
`[3]@0x24` Presence · `[4]@0x26` Strength · `[5]@0x28` Dexterity ·
`[6]@0x2a` Agility · `[7]@0x2c` Fortitude.
→ level-up **HP** per-level bonus keys off `attrib[5]` (Dexterity, `@0x28`) plus a
separate 0–255 vitality stat `@0xfe`; **skill points** = `min(level−1, attrib[1]/4)`
i.e. governed by **Spirituality** (`@0x20`).

## Traits  (bitfield at PC+0x190; `HasPCTrait_(pc,N)` tests bit N)
bit → name (0-based). The level-up code tests the starred ones.

```
 0 War Cry        11 Berserk         22 Divine Aura     33 Scroll Lore     44 Crusade         55 Quickspeak
 1 Giant Strike   12 Spirit Shield   23 Double Strike*  34 Merchant        45 Oath of Swords  56 Deadfall
 2 Ironmight      13 Lethal Fist     24 Mercury Heel    35 Quick Learner*  46 Oath of Scrolls 57 Heroic Legacy*
 3 Fury           14 Mana Seed       25 Stun Blow       36 Soul Drain      47 Arcane Void     58 Guard.Angel
 4 Spellfire      15 Backstab        26 Dodge           37 Iron Lung       48 Bloodscent      59 Chi-Master
 5 Guardian Ward  16 Enlightnment*   27 Fletchery       38 Grave Bind      49 Blood Realm     60 Dragon Fire
 6 Sneak          17 Soul Bane       28 Ancient Lore    39 Nature Keeper   50 Regeneration    61 Cloak of Night
 7 Hawks Brow     18 Firebrand       29 Blacksmith      40 Faery Wings     51 Night Vision    62 Evil Eye
 8 Trickery       19 Mindspeak       30 Occultist       41 Arms of Argus   52 Lucky Charm*    63 Vamp. Breath
 9 Anc.Guide      20 Snakeskin       31 Cabalist        42 Boogreism       53 Gold Digger     64 Nat.Leader
10 Noble Cause    21 Invinc.Will     32 Healer          43 Vampyrism       54 Tiger Strike    65 Musician
```

Traits used by the level-up path (`PCLevelUp_`, `ChooseSkill_`,
`SkillLevel_`):
- **16 Enlightnment** → `+2` effective skill level (`SkillLevel_`).
- **23 Double Strike** → boosts skill[11] in a `PCLevelUp_` sub-block.
- **35 Quick Learner** → `+25` extra raw when spending a skill point.
- **52 Lucky Charm** → attribute-point roll: `+0..1` per level (50%), if Heroic Legacy absent.
- **57 Heroic Legacy** → attribute-point roll: `+1` per level guaranteed (and `+1` at 25% in catch-up).

## Where traits come from (from the exe) `[C]`

Trait bits at `PC+0x190` are set by `GivePCTrait_` @`0x580fab` (`or [eax+ebx*4+0x190],edx`) and cleared by `TakePCTrait_`. The nine
grant sites: creation (race), the guildmaster script engine `GMExecuteCode_`, the other
script engine `ExecuteCode_`, `GUILDTrainTrait_`, and polymorph/endgame helpers.

**Racial trait** — `GetPCClanTrait_` @`0x00440074` (race word@0x1a → trait), applied at
creation by `CreateChar_`:

| race | trait | | race | trait |
|---|---|---|---|---|
| 0 Human | 64 Nat.Leader | | 5 Oomphaz | 14 Mana Seed |
| 1 Elf | 35 Quick Learner | | 6 Whiskah | 51 Night Vision |
| 2 Dwarf | 0 War Cry | | 7 Gourk | 48 Bloodscent |
| **3 Gnome** | **52 Lucky Charm** | | 8 Ratling | 53 Gold Digger |
| 4 Pixie | 26 Dodge | | 9 Lizzord | 20 Snakeskin |

**Class signature ability** — `GetPCRoleTrait_` @`0x00440104` (class word@0x1c → trait),
granted by the guild script when you hold the advanced class:

| class | trait | | class | trait |
|---|---|---|---|---|
| 4 Ranger | 7 Hawks Brow | | 10 Ninja | 61 Cloak of Night |
| 5 Bard | 65 Musician | | 11 Warlock | 28 Ancient Lore |
| 6 Samurai | 9 Anc.Guide | | 12 Assassin | 15 Backstab |
| 7 Paladin | 10 Noble Cause | | 13 Valkyrie | 21 Invinc.Will |
| 8 Barbarian | 3 Fury | | 14 Zenmaster | 38 Grave Bind |
| 9 Monk | 39 Nature Keeper | | | |
(basic classes 0–3 Warrior/Wizard/Priest/Rogue: none.)

**Role-granted traits** (incl. **57 Heroic Legacy**) come via the generic "grant trait N"
guild-script op (`GMExecuteCode_` site @`0x54d2be`, sub-op 5), where N is an evaluated script
operand from GMDATA.PAK — i.e. handed out on joining/advancing a specific Role. Not racial,
not a class signature; pinning the exact Role needs the compiled guild bytecode parsed.

## Skills
Skill names (alphabetical in the editor, not storage order): Artifacts, Athletics,
Axe, Bless, Bow, DeathStrike, Enchant, Fiendcraft, Forge, Gallantry, Incantation,
KungFu, Leadership, LocksnTraps, Mace, Mooncraft, Music, PickPockets, PoleStaff,
Prowess, Scout, SecondWeapon, Shield, Sorcery, Spiritcraft, Stealth, Stonecraft,
Suncraft, Sword, Thrown, Vine. Mana is per-school (Spiritcraft, Firecraft,
Mooncraft, Vinecraft, Stonecraft, Demoncraft…).
