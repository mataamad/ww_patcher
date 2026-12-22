# 25 — Stats, combat, magic & skills (mechanics reference)

Consolidated reverse-engineering of DEEP6's character mechanics: attributes and what
they govern, derived stats (HP, mana, carry, Hit/Parry/Shield/Armor/Speed), weapon &
spell damage, and skills/traits. Verified against the disassembly; the game manual
(analysis/reference/manual.htm) is used for the "what"
but **treated as a hypothesis to confirm — it sometimes lies** (see
[analysis/reference/README.md](analysis/reference/README.md)).

Addresses: HP Patch 1.00 / GOG hotfix2 `deep6.exe`, image base `0x00400000`. PC record
base `0x0065F220`, stride `0x27F8`; the combatant/monster array shares that record
format at base `0x006500F0`. Confidence `[C]` confirmed / `[I]` inferred / `[M]` manual-only.

> **All the decoded data-table *values*** referenced here (per-class HP die / XP / base-Hit /
> base-Speed, role attribute-qualification minimums, class creation priorities, race & gender
> attribute modifiers, magic-school→attribute, race/class trait grants) are written out in
> **[analysis/data/game-data-tables.md](analysis/data/game-data-tables.md)** — not just cited by address.

> Status: all sections code-confirmed. Open sub-items (low priority): exact per-school
> max-mana pool formula (§2, governance confirmed); the Shield-skill→shield-rating and
> Armor→rating scaling done in the combat-state *setup* (not the resolver); the
> "requires-both-hands" weapon-descriptor bit; and whether monster targeting reads
> Presence via a derived value (§1 caveat).

## 1. Attributes — what each governs  `[M/C]`

The 8 primary attributes are 16-bit values at PC record offsets `0x1e..0x2c` (idx0..7),
cap 18 (raisable past 18 by magic). **The storage order is the identity permutation =
the manual's listed order** — fully code-verified (`[C]`), not guessed. (The roster
editor's alphabetical *display* order is NOT the storage order.)

| offset | idx | Attribute | Governs | Code evidence |
|---|---|---|---|---|
| `0x1e` | 0 | **Strength** | carry capacity; weapon Str-rating; Str>15 bonus damage; chest force | max-carry `word@0xfa` ≈ (5·Str·body)/8, `CreateChar_`@0x441263 |
| `0x20` | 1 | **Intellect** | **skill-pts/level**; Sun/Stone magic; stealing | skill-pt cap `PCLevelUp_`@0x447243; magic-school table |
| `0x22` | 2 | **Spirituality** | max Mana & regen; Spirit/Vine magic | school→attr table `0x5d50a0`=[2,1,6,2,1,6] (realms 0,3→idx2) |
| `0x24` | 3 | **Dexterity** | **Hit** (to-hit); trap disarm; stealing | `SetPCThHc_`@0x44031d → `word@0x11c` (Hit) |
| `0x26` | 4 | **Agility** | **Parry** & **Speed** | `SetRampUp_`@0x44042f → Speed timer `dword@0x12c`; `SetPCThHc_`@0x44039c → `word@0x120` (Parry) |
| `0x28` | 5 | **Fortitude** | **Hit Points**; resurrection | HP roll `RollHpMax_`@0x446822; body `word@0xfe` |
| `0x2a` | 6 | **Will** | magic resist & spell power; Moon/Fiend magic; bargaining | school→attr table (realms 2,5→idx6) |
| `0x2c` | 7 | **Presence** | monster **targeting** (Monk/Ninja inverted) | by elimination; no raw `@0x2c` read in combat AI (see note) |

**The decisive evidence** was the magic-school→attribute table at `0x5d50a0` (word per
school = `[2,1,6,2,1,6]`), read by `SpellLevelGain_`@0x446d0a as `word[rec + 0x1e +
2·idx]`. Cross-referenced with each realm's spells, realms Spirit/Vine→idx2, Sun/Stone→idx1,
Moon/Fiend→idx6 = manual's Spirituality/Intellect/Will — nailing three offsets with hard
data and forcing Presence=idx7. Agility=idx4 is independently solid (it uniquely drives
*two* stats, Speed + Parry, matching the manual). `[C]`

> **Presence caveat (resolved):** Presence (`@0x2c`) is read **only at character creation**
> (`CreateChar_`); a full `.text` scan finds **zero** Presence reads (and zero indexed-
> attribute reads) in the combat/AI code. The real target selector `AllySpellAIFindTarget_`
> (0x49be84) scores candidates purely by **combat-state metrics** — HP fraction, a
> vulnerability score, resistance ratios, proximity and facing angle — with **no attribute
> term and no Monk/Ninja inversion**. So the manual's "higher Presence = attacked more
> (Monk/Ninja inverted)" has **no corresponding code in this build**. `[C]` (Creation does
> compute `rec+0x16C = 2·Dex+Agi+Presence+100`, but nothing in the AI reads it.)
>
> **Correction:** an earlier draft put Strength at `0x26`; that was a mis-read — the
> `5·attr@0x26 + 2·attr@0x1e + 500` formula I saw is `dword@0x2754` (a stamina/movement
> composite), **not** carry capacity. Carry is `word@0xfa` and keys off Strength@`0x1e`.

## 2. Hit points, carry weight, mana  `[C]`

**Max HP is level-dependent** (not level-independent). `RollHpMax_` (0x446774) sums a level-1 base roll + one roll per level 2…current level; each
roll = the class HP die (per-class table `0x5d4c58`) + a Fortitude/body modifier − a
spellcaster-race penalty. `GainHitPoints_` (0x4468f0) applies the increment at level-up. So the
**per-level gain** ≈ class-die + Fortitude (no explicit level term — the source of the
"looks level-independent" impression), but the **total** scales with level. Full formula/
tables in [17-levelup-formulae.md](17-levelup-formulae.md).

**Carry capacity** = `word@0xfa` ≈ `(5 · Strength · body)/8` (set in `CreateChar_` /
level-up), where **`body` = `word@0xfe`** = `2·Fortitude + Strength − 2·Agility + race/gender`
— a physique/mass composite (also feeds height and Parry). Current carried weight =
`word@0xfc` (summed from item weights by `MakeInventory_`@0x57c464). Encumbrance
(green/yellow/red) = the ratio `carried/capacity` (`EncumberClass_`@0x57b811). Matches
the manual's "Strength, Fortitude and overall stature (pixies carry less)".
`ResetPC_`(reset), `CheckEquipItem_`(equip-slot restriction) are NOT the carry calc.

**Mana is per magic school (6 schools)**, all governed by **Spirituality** (attr@0x22) —
*not* the school's own casting attribute. Fields: **current mana[s] = word@(rec+0x1D8+2·s)**,
**max mana[s] = word@(rec+0x1E4+2·s)** (s = 0..5). `[C]`
- **Opening a school / learning a spell** (`ChooseSpell_` 0x444290): first spell →
  `max = max(spell's base-mana, 20)`, `current = max`; each further spell in an open school →
  `max += Spirituality`.
- **Per level gained** (`SpellLevelGain_` 0x446a98, per open school): if `max < (charLevel +
  Spirituality)·10` then `current += Spirituality` and `max += Spirituality`.
- So **max mana ≈ max(spellBase,20) + Spirituality·(spells learned + levels)**, capped at
  `(level + Spirituality)·10`. Character level enters only via that cap; the craft skill does
  **not** size the pool (it gates the max spell *level* learnable).
- `ManaFood_` (0x4b5164) spends (Δ<0) / restores (Δ>0) all 6 schools' current, clamped to max.
  **Mana Seed (+25% regen) has no located code path** — there's no passive per-tick mana regen
  writer in this build (replenishment = level-up growth, spell-learn growth, restore spells,
  full-refill events); the "+25% regen" is manual lore. `[M]`

## 3. Combat derived stats: Hit / Parry / Speed  `[C]`

Computed by `SetPCThHc_` (0x4401b0) and `SetRampUp_` (0x440410) from weapon skills +
attributes + role:
- **Hit** (to-hit %) = `word@0x11c` — weapon-skill average + **Dexterity**(idx3)/3 + role/level terms.
- **Parry** (avoid %) = `word@0x120` — weapon-skill average + **Agility**(idx4)/3 + body(`word@0xfe`) terms.
- **Speed** = timer `dword@0x12c` (floored at 500), from **Agility**(idx4) + a per-class base
  table in `SetRampUp_`; lower timer = faster; shown on the sheet as `(3000 − @0x12c)/100`.
  (Higher Agility → lower timer → more frequent attacks, per the manual.)
- **Armor Rating** = `word@0x628574` (+bonus `@0x62852e`), **Shield** = `word@0x628576` — see §4.
  These live in the per-combatant "combat-state" block at `0x628370 + idx*0x2a8`, offsets
  `+0x200..0x206` = Hit `0x628570` / Parry `0x628572` / Armor `0x628574` / Shield `0x628576`.

*(Which of `@0x11c`/`@0x120` is literally labelled "Hit" vs "Parry" on-screen uses
runtime-loaded label pointers; the attribute wiring above — Dex→one, Agi→the other + Speed
— is certain.)*

## 4. Melee combat: to-hit, weapon damage, two-handed, dual-wield, shields, armor  `[C]`

The **melee swing resolver is `ExecFight_` (0x4c04ec)** (6988 bytes;
it's the whole to-hit + damage + traits + armor/shield pipeline), invoked by the combat
dispatcher `ATQCheck_` (0x4d85d4) on fight-message type `0x15`. It computes a
final number and hands it to `DamageMonster_` (0x4b3674), which only *applies* it.
`ExecFight_(attacker, target, secondStrikeFlag, ctx)`.

### To-hit (one d20)
`r = Random(20)`. **Hit connects if `(hitScore − parry) > r`** (r=0 auto-hit, r=19 auto-miss).
- `hitScore` = weapon base-hit + attacker **Hit** stat (`0x628570`) + **weapon-skill level**
  (`SkillLevel_`, skill index from the weapon descriptor) + **strMod** (see below) +
  `rand(0..Gallantry/2)` + Noble Cause `+3` + Anc.Guide `+2` − range penalty (ranged) −
  weapon-wear − `rand(0..Leadership/2)` (only when the defender is a PC).
- `parry` = defender **Parry** stat (`0x628572`, only when aware/facing) + Dodge trait `+4/+2` − armor-wear.

### Weapon damage pipeline
Base = the weapon's 3-dword spec `{count, sides, bonus}` (from the combatant record at
`+0x2ba + atkType*0x56`), rolled by `DiceRoll_(count,sides,bonus)` = **`count d sides +
bonus`**. Then (pseudocode, all instruction-traced):
```
dmg = DiceRoll(count, sides, bonus)          # weapon dice
strMod = attackerStrength − weaponStrengthRating       # melee (main hand) only
    if strMod < 0:  dmg −= min(|strMod|/2, dmg/2);  hitScore += strMod   # too heavy
    elif heavy weapon (rating>11) & strMod>0: excess/4 added to BOTH dmg and hit
    else (light weapon): no strength damage bonus
dmg += tempBuffDie (0x628530)                  # spell/bless buffs
dmg −= (dmg − M·dmg/durThreshold)/2            # weapon wear/fatigue
dmg += (N d2)                                  # misc bonus die
if Arms of Argus(41): dmg += rand(4..8)
if Ironmight(2):      dmg += dmg/10 + 1        # ~+10%
if Berserk(atk,11):   dmg += dmg/4             # +25%
if Noble Cause(10) & vs monster: dmg += dmg/5 + 1   # ~+20%
dmg += rand(0..Gallantry/2)                    # skill 28
dmg −= rand(0..Leadership/2)                    # skill 18, only if defender is a PC
if Berserk(def):      dmg += dmg/4 + 1         # defender berserk takes +25%
if Oath of Scrolls(def): dmg += dmg/5 + rand(0..1)   # +20% from weapons
if Guardian Ward(def):   dmg −= dmg/5 + rand(0..1)   # −20%
if Oath of Swords(def):  dmg −= dmg/5 + rand(0..1)   # −20% from weapons
mult = 1 + (Fury 10%→×2, Backstab-vs-unaware +1, rage procs; capped ~×5)
dmg *= mult
```

### Armor & Shield = a **chance to avoid**, not a subtraction  `[C]`
After the hit connects, a **second gate reuses the same `r`**:
```
if (weaponPenetration + hitScore − Armor − Shield) > r:   → damage penetrates (apply full dmg)
else:                                                      → NO damage
        if Shield>0 and (…−Armor) > r:  → reported "shield block"
        else:                           → "armor absorbs"
```
So **Armor Rating lowers the *chance* of taking any damage** from a connected strike (exactly
the manual — it never subtracts from the damage number). **Shield** is folded into the same
avoidance roll but is a **separate field** (`0x628576` vs Armor `0x628574`) — wearing a shield
does **not** add to Armor Rating; it's an extra block chance, and requires a shield equipped
(`Shield>0`). The Shield *skill* → shield-rating scaling is applied when `0x628576` is computed
at equip/refresh (not in the resolver).

### Two-handed weapons  `[C]`
**No damage bonus** — there is no 2H multiplier anywhere in the resolver; a 2H weapon's power
is purely its dice. Its only effect is **slot occupancy**: `GetValidEquipSlots_` (0x57bd08) returns
a slot bitmask by weapon class; a 2H weapon occupies both hands, blocking the accessory/shield
slot (which otherwise holds a shield **or** bow **or** thrown **or** 2nd weapon).

### Dual-wield / second strike  `[C]`
The off-hand strike is a **separate `ExecFight_` call with `secondStrikeFlag=1`**. It takes
a flat **−4 to-hit**, offset by the **Second Weapon skill (index 8)**: `hit += min(SecondWeaponLvl/2, 4)`;
it trains skill 8 (`SkillPlusTest_`) on the swing, and otherwise runs the **same** damage pipeline.
The **DoubleStrike trait (23)** triggers the *automatic* extra swing (posted by the combat
scheduler, not the resolver).

## 5. Spell damage & the Sorcery skill  `[C]`

**Cast path:** `OpUse_` (0x4bd1d4) → `CastSpell_`/`SpellCollide_` (0x4babb0 /
0x4b7bc0) → **`RadialDamage_` (0x4b4994)** per target → `DamageMonster_` (apply).

**`RadialDamage_` pipeline** `[C]`:
1. Base damage/params come from the **spell's data record** (item/spell array, stride
   `0x2a8`); the roll uses `DiceRoll_`/`MyName_`.
2. A floating-point scale is applied (`fld/fsub/fmul/fdivrp` over spell fields at
   `+0x628474`/`+0x62856c`/`+0x628576`) — a **power/level (and/or distance) falloff**:
   effective damage scales with the spell's power level and drops off with range.
3. **Trait modifiers**: 4 `HasTrait_` checks each gated by a `Random_` roll —
   these are the spell-damage traits (e.g. **Spellfire** +20% spell power; and the
   resist/aversion traits). 
4. **Target resistance** via `ResistValue_` (0x4af4b0) — Will-based magic resist +
   school-specific resist reduce/negate the damage.
5. Apply through `DamageMonster_`; message via `NetMsg_COMBMSG_`.

**Sorcery skill = skill index 11** `[C]`: the spell-effect magnitude path
`SpellCollide_` reads it at `0x4b7c9e` (`mov edx,0xB; call SkillLevel_`), then
`mov edx,0x3b(59); call HasTrait_; add ecx,2` — i.e. effective Sorcery = Sorcery level
**+2 if Chi-Master (trait 59)** — and this effective level drives the spell-effect
magnitude. So higher Sorcery = more powerful spell, per the manual. **Spellfire** adds
spell power inside `RadialDamage_`. Distinct from the per-school "craft" skills
(Spiritcraft/Suncraft/Mooncraft/Vinecraft/Stonecraft/Fiendcraft = skill idx 12–17), which
only gate the highest spell **level** you may *learn*.

> **Correction** (was wrong in an earlier draft): it is **not** `OpUse_`/skill-32.
> Skill **32 is Music**, not Sorcery (full skill table in §6). `OpUse_`@0x4bd649 reads
> Music (32) for a spell-*mishap* gate and its `imul esi,esi,5` scales the *spell's own
> power byte*, not the skill. Sorcery is idx 11, read in `SpellCollide_` as above.

## 6. Character skills — what each does  `[M/C]`

**Skill storage index → name** (from `D6STRING.DAT` 32-entry table @file 0x3C3C;
**index = table position + 1**, index 0 reserved; verified by code anchors Gallantry=28,
Leadership=18, Kung Fu=10, craft=12–17). Skill value = word@(rec+0x140+2·idx); level via
`SkillLevel_`. `[C]`

| idx | skill | idx | skill | idx | skill | idx | skill |
|--:|---|--:|---|--:|---|--:|---|
| 1 | Sword | 9 | Shield | 17 | Fiendcraft | 25 | Artifacts |
| 2 | Axe | 10 | Kung Fu | 18 | Leadership | 26 | Enchants |
| 3 | Mace | 11 | **Sorcery** | 19 | **Athletics** | 27 | Blessings |
| 4 | Pole&Staff | 12 | Spiritcraft | 20 | Scout | 28 | Gallantry |
| 5 | Dagger | 13 | Suncraft | 21 | Traps&Locks | 29 | Prowess |
| 6 | Bow | 14 | Mooncraft | 22 | Pickpocket | 30 | Deathstrike |
| 7 | Throwing | 15 | Vinecraft | 23 | Stealth | 31 | Incantation |
| 8 | 2nd Weapon | 16 | Stonecraft | 24 | Forge | 32 | Music |

Effects (from the manual; combat ones code-verified):

Combat: **Sword/Axe/Mace/Dagger/Bow/Pole&Staff/Throwing/Kung Fu** = chance to strike
with that weapon type. **Gallantry** = +hit & +damage with any weapon. **Second Weapon**
= enables a second strike with an accessory weapon (required to dual-wield). **Shield** =
block & fight with a shield. **Prowess** = faster weapon strikes. **Deathstrike** =
chance to one-shot a monster. **Stealth** = hide in shadows, attack undetected.

Utility: **Athletics** = jump/swim/climb/take falls (fall-damage & underwater air).
**It does NOT affect party/run movement speed** — the run/move path (`StartFly_` 0x49d328
just sets a "running" flag bit `0x20`@`0x6285e0`; `SpiritEyeStatus_` 0x48c828, `NewSpokeSegment_`
0x493ee4, and the physics `D6ProcessMoveIO_` 0x48c6e0 which applies FP velocity/position)
reads **no per-PC skill or the Speed stat** — run speed is a fixed engine rate. `[C]`
**Scout** = detect monsters (text message). **Traps&Locks** = disarm/open trapped
chests & locks (Dexterity). **Pickpocket** = steal from monsters/NPCs. **Forge** =
repair weapons/armor (needs Blacksmith trait). **Artifacts** = identify items (needs
Ancient Lore). **Leadership** = reduces monsters' hit chance on you & hand-weapon damage
taken, but you're **targeted more** (code-verified in §4). **Music** = play magic
instruments (needs Musician trait). **Incantation** = cast faster. **Sorcery** = spell
power (§5).

Magic: **Enchants/Blessings** = # of enchantments/blessings you can place (need
Occultist/Cabalist traits). **Fiendcraft/Mooncraft/Spiritcraft/Stonecraft/Suncraft/
Vinecraft** = highest spell level learnable in that school.

## 7. Traits
Full effects: the manual descriptions plus the obtainment census —
[analysis/traits/trait-census.md](analysis/traits/trait-census.md). Traits are a
per-PC bitfield at `PC+0x190`; tested by `_gPCSpellButtI_(rec,N)` (bit N), set by
`GivePCTrait_`.

## 8. Arm of Argus / the Golden Lamp wish
Trait 41 is obtained by INVOKING the Golden Lamp (the Jinni "Argus" wish) — full
mechanism and outcomes in [analysis/traits/argus-lamp-wish.md](analysis/traits/argus-lamp-wish.md).

## Key function addresses (this doc)
| VA | Name | Role |
|---|---|---|
| `0x004b4994` | `RadialDamage_` | per-target spell damage (base×power-falloff, traits, resist) |
| `0x004bd1d4` | `OpUse_` | spell-op dispatcher; reads Music(32) for a mishap gate (NOT Sorcery) |
| `0x004babb0`/`0x004b7bc0` | `CastSpell_`/`SpellCollide_` | spell effect accumulation; **reads Sorcery(11) @0x4b7c9e** (+2 Chi-Master) for spell power |
| `0x004b5164` | `ManaFood_` | spend/restore all 6 schools' current mana (reveals mana fields @0x1d8/0x1e4) |
| `0x00444290` / `0x00446a98` | `ChooseSpell_` / `SpellLevelGain_` | grow max mana (per spell / per level, +Spirituality) |
| `0x0049be84` | `AllySpellAIFindTarget_` | target selection — combat-state metrics + proximity/facing; **no attribute/Presence term** |
| `0x004af4b0` | `ResistValue_` | target magic/school resistance |
| `0x00485500` | `SetSpecOpIcon_` | gates spellcasting |
| `0x004c04ec` | `ExecFight_` | **the melee swing resolver** — to-hit + damage + traits + armor/shield |
| `0x004d85d4` | `ATQCheck_` | combat-message dispatcher; type `0x15` → the resolver |
| `0x004b3674` | `DamageMonster_` | *applies* the final damage (HP subtract, death, retaliation) |
| `0x00410b04` | `DiceRoll_` | the dice roller: `bonus + Σ_count(1..sides)` |
| `0x0057bd08` | `GetValidEquipSlots_` | equip slot bitmask by weapon class (2H = both hands) |
| `0x004aee44` | `SkillPlusTest_` | trains a skill on use (e.g. Second Weapon on off-hand swing) |
| `0x005765a8` | reward-granter `InvokeTheItem_` | item-INVOKE reward → skill/trait/repair |

### Combat-data layout `[C]`
- Combatant "detail" record: base `0x6500f0`, stride `0x27f8` (idx 0–5 = party). Skills `+0x140+idx*2`, traits `+0x190`, per-attack weapon dice `+0x2ba+atkType*0x56`.
- Combat-state block: base `0x628370`, stride `0x2a8`. HP `+0x1fc`, strength `+0x1ca`, and derived **Hit `0x628570` / Parry `0x628572` / Armor `0x628574` / Shield `0x628576`**.
- Weapon-type descriptor table: base `0x66e2ac`, stride `0x11c` (class, subclass melee/bow/thrown, strength-rating `+0x7a`, skill index `+0xea`).

### Symbol notes (combat) `[C]`
`ExecFight_`=swing resolver · `ATQCheck_`=combat dispatcher · `MyName_`
(0x4b4460)=returns a **name/description ptr** (the roll dice are `record+0x2ba`
via `DiceRoll_`) · `OutputFightMsg_`=msg emitter (not
the Leadership skill, which is skill 18) · `AttackString_`/`OpGetItem_`=not block/shield ·
`EncumberClass_`(0x57b810)=item **wear level** 0/1/2 · `MsgDelay_`(0x410b38)=percent helper.
