# DEEP6 game-data tables (decoded values)

The actual contents of the per-class / per-race / per-gender / per-school data tables
referenced throughout the analysis (docs 17, 25, trait census). Dumped read-only from
`deep6.exe` (HP Patch 1.00 / GOG hotfix2), image base 0x00400000. Regenerate with
`python scripts/read-data.py recs|w|hex <VA> …`.

Classes/roles are indexed 0–14. **0–3 (Warrior, Wizard, Priest, Rogue) are the base
classes you create as; 4–14 are advanced Roles** you become via guilds. Attribute slot
order everywhere is **[0 Str, 1 Int, 2 Spir, 3 Dex, 4 Agi, 5 Fort, 6 Will, 7 Pres]**.

## Per-class core table

| # | Class | HP die | Vit÷ | XP base | base-Hit | base-Speed timer |
|--:|---|--:|--:|--:|--:|--:|
| 0 | Warrior | d10 | 4 | 1000 | 45 | 2600 |
| 1 | Wizard | d5 | 8 | 1100 | 35 | 2900 |
| 2 | Priest | d7 | 6 | 1100 | 35 | 2800 |
| 3 | Rogue | d6 | 7 | 900 | 55 | 2200 |
| 4 | Ranger | d8 | 6 | 1100 | 50 | 2300 |
| 5 | Bard | d6 | 7 | 1200 | 40 | 2700 |
| 6 | Samurai | d10 | 5 | 1200 | 60 | 2000 |
| 7 | Paladin | d12 | 4 | 1200 | 50 | 2400 |
| 8 | Barbarian | d14 | 4 | 1100 | 45 | 2500 |
| 9 | Monk | d8 | 6 | 1200 | 70 | 1800 |
| 10 | Ninja | d8 | 6 | 1300 | 65 | 1900 |
| 11 | Warlock | d5 | 8 | 1300 | 30 | 3000 |
| 12 | Assassin | d10 | 6 | 1500 | 75 | 1700 |
| 13 | Valkyrie | d12 | 6 | 1500 | 80 | 1600 |
| 14 | Zenmaster | d12 | 4 | 1500 | 55 | 2100 |

- **HP die / Vit÷** (`0x5d4c58`, stride 8): per-level HP ≈ `rand(1..die) + Vitality/Vit÷` (doc 17).
- **XP base** (`0x5d4858`, stride 12; num/den = 3/2 for all): cumulative XP to reach level L ≈ `base·2·(1.5^(L-1)−1)`, per-step capped at 250000 (doc 17). Full curve: `analysis/levelup/data/xp-thresholds-by-class.tsv`.
- **base-Hit / base-Speed timer** (`SetRampUp_` jump table `0x4403d4` → per-class immediates): the class's starting to-hit rating and speed-recovery timer (lower timer = faster; Agility lowers it further; sheet shows `(3000−timer)/100`). Note martial roles (Valkyrie 1600, Assassin 1700, Monk 1800) are fastest; casters (Warlock 3000, Wizard 2900) slowest.

## Role attribute-qualification minimums (`0x5d4b40`, 8 bytes/class)

To become/qualify for a role you need these attribute minimums (0 = no requirement):

| Role | Str | Int | Spir | Dex | Agi | Fort | Will | Pres |
|---|--:|--:|--:|--:|--:|--:|--:|--:|
| Warrior | 9 | – | – | – | – | 8 | – | – |
| Wizard | – | 9 | – | – | – | – | 8 | – |
| Priest | – | – | 9 | – | – | – | – | 8 |
| Rogue | – | – | – | 9 | 8 | – | – | – |
| Ranger | 8 | – | 8 | 9 | 9 | 8 | – | – |
| Bard | – | 10 | – | 10 | 8 | – | 8 | – |
| Samurai | 8 | 8 | – | 10 | 10 | 8 | 8 | – |
| Paladin | 8 | – | 10 | 8 | 8 | 8 | – | 10 |
| Barbarian | 12 | – | – | 8 | 8 | 12 | – | 8 |
| Monk | 8 | 8 | 10 | 8 | 10 | 8 | 10 | 8 |
| Ninja | 8 | 8 | 8 | 10 | 10 | 8 | 10 | 8 |
| Warlock | – | 10 | 10 | – | – | 8 | 10 | 10 |
| Assassin | 15 | 15 | 15 | 15 | 15 | 15 | 15 | 15 |
| Valkyrie | 15 | 15 | 15 | 15 | 15 | 15 | 15 | 15 |
| Zenmaster | 15 | 15 | 15 | 15 | 15 | 15 | 15 | 15 |

(Assassin/Valkyrie/Zenmaster require **all attributes ≥ 15** — the elite roles.)

## Creation attribute-priority (`0x5d494c`, base classes only)

Order the rolled attribute values are assigned (best roll → first slot listed):

| Base class | priority order (attribute slots, best→worst) |
|---|---|
| Warrior | Str, Fort, Agi, Dex, Will, Pres, Spir, Int |
| Wizard | Int, Will, Spir, Agi, Dex, Pres, Fort, Str |
| Priest | Spir, Will, Pres, Int, Fort, Agi, Str, Dex |
| Rogue | Dex, Agi, Int, Will, Str, Spir, Fort, Pres |

## Race attribute modifiers (`0x5d49c4`, stride 32)

| # | Race | Str | Int | Spir | Dex | Agi | Fort | Will | Pres |
|--:|---|--:|--:|--:|--:|--:|--:|--:|--:|
| 0 | Human | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 1 | Elf | −1 | +2 | 0 | 0 | +1 | −1 | 0 | −1 |
| 2 | Dwarf | +2 | −1 | 0 | 0 | −2 | +1 | 0 | 0 |
| 3 | Gnome | −2 | 0 | 0 | +2 | 0 | −2 | 0 | +2 |
| 4 | Pixie | −3 | 0 | +2 | 0 | +3 | −2 | 0 | 0 |
| 5 | Oomphaz | +3 | +2 | +2 | −3 | −4 | 0 | 0 | 0 |
| 6 | Whiskah | −1 | 0 | +1 | 0 | +2 | −1 | −1 | 0 |
| 7 | Gourk | +2 | −2 | 0 | 0 | 0 | +2 | 0 | −2 |
| 8 | Ratling | −2 | +1 | 0 | +2 | +2 | −3 | 0 | 0 |
| 9 | Lizzord | +2 | 0 | 0 | −2 | +2 | 0 | −2 | 0 |

## Gender attribute modifiers (`0x5d490c`, stride 32)

| Gender | Str | Int | Spir | Dex | Agi | Fort | Will | Pres |
|---|--:|--:|--:|--:|--:|--:|--:|--:|
| 0 (Male) | +1 | 0 | 0 | 0 | 0 | +1 | 0 | 0 |
| 1 (Female) | 0 | 0 | 0 | 0 | +1 | 0 | 0 | +1 |

(Final creation attribute = class-prioritised roll + race mod + gender mod, then raised to the role's minimum.)

## Magic school → governing attribute (`0x5d50a0`, word/school)

| School # | School | Governing attribute |
|--:|---|---|
| 0 | Spiritcraft (Spirit) | Spirituality (idx 2) |
| 1 | Firecraft (Sun) | Intellect (idx 1) |
| 2 | Mooncraft (Moon) | Will (idx 6) |
| 3 | Vinecraft (Vine) | Spirituality (idx 2) |
| 4 | Stonecraft (Stone) | Intellect (idx 1) |
| 5 | Demoncraft (Fiend) | Will (idx 6) |

Table value = `[2,1,6,2,1,6]`; read by `SpellLevelGain_`@0x446d0a as `word[rec+0x1e+2·idx]`.
This is the decisive proof of the attribute→offset map (doc 25 §1).

## Race → innate trait (`GetPCClanTrait_` `0x44004c`)
Human→Nat.Leader · Elf→Quick Learner · Dwarf→War Cry · Gnome→Lucky Charm · Pixie→Dodge ·
Oomphaz→Mana Seed · Whiskah→Night Vision · Gourk→Bloodscent · Ratling→Gold Digger · Lizzord→Snakeskin.

## Class → signature trait (`GetPCRoleTrait_` `0x4400d8`, advanced roles)
Ranger→Hawks Brow · Bard→Musician · Samurai→Anc.Guide · Paladin→Noble Cause · Barbarian→Fury ·
Monk→Nature Keeper · Ninja→Cloak of Night · Warlock→Ancient Lore · Assassin→Backstab ·
Valkyrie→Invinc.Will · Zenmaster→Grave Bind. (Base classes 0–3: none.)

## Skill index → name (`D6STRING.DAT` @file 0x3C3C, index = position+1)

| idx | skill | idx | skill | idx | skill | idx | skill |
|--:|---|--:|---|--:|---|--:|---|
| 1 | Sword | 9 | Shield | 17 | Fiendcraft | 25 | Artifacts |
| 2 | Axe | 10 | Kung Fu | 18 | Leadership | 26 | Enchants |
| 3 | Mace | 11 | Sorcery | 19 | Athletics | 27 | Blessings |
| 4 | Pole&Staff | 12 | Spiritcraft | 20 | Scout | 28 | Gallantry |
| 5 | Dagger | 13 | Suncraft | 21 | Traps&Locks | 29 | Prowess |
| 6 | Bow | 14 | Mooncraft | 22 | Pickpocket | 30 | Deathstrike |
| 7 | Throwing | 15 | Vinecraft | 23 | Stealth | 31 | Incantation |
| 8 | 2nd Weapon | 16 | Stonecraft | 24 | Forge | 32 | Music |

Skill value = `word@(rec+0x140+2·idx)`; level = repeatedly subtract a threshold starting
100, ×1.5 each. Anchors: Gallantry=28, Leadership=18, Kung Fu=10, craft=12–17 (all code-traced).

## Per-school mana fields (rec offsets)

6 schools s=0..5: **current mana[s] = word@(rec+0x1D8+2·s)**, **max mana[s] = word@(rec+0x1E4+2·s)**.
Max grows by **Spirituality** per spell learned & per level, capped at `(level+Spirituality)·10`
(doc 25 §2). School order matches the school→attr table above (0 Spirit … 5 Fiend).

## Other tables (dumped elsewhere)
- **Trait training prices** (`0x5ed018`, dword/trait) and full trait obtainment: `analysis/traits/trait-census.md`.
- **Per-race innate skill bases** (`0x5d4ec0`, stride 32, 16 words/race): e.g. Human = skills[2]=15, [3]=5, [4]=25, [5]=15, [9]=5, [10]=5, [11]=100, [14]=10 (SetClanResist_ adds level). Full dump: `python scripts/read-data.py w 0x5d4ec0 160`.
- **Weapon-type descriptors** (`0x66e2ac`, stride 0x11c): class/subclass, strength-rating@+0x7a, weapon-skill index@+0xea (doc 25 §4).
