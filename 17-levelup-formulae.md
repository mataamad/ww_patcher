# 17 — Level-up formulae (HP, attributes, skill points)

A separate disassembly path from the guild input-lock work, answering: **what
exactly does a character gain when it levels up, and how is that computed?**

All addresses are for `deep6-hp-patch-1.00.exe` (GOG hotfix2 is byte-identical
across this code); image base `0x00400000`. Read-only. Confidence tags `[C]`
confirmed / `[I]` inferred / `[G]` guess, as in the rest of `analysis/`.

Supporting artifacts:
- Reconstruction: [`analysis/levelup/decompiled/levelup.c`](analysis/levelup/decompiled/levelup.c)
- Listings: `analysis/levelup/disassembly/`
- Data tables: [`analysis/levelup/data/`](analysis/levelup/data/)
- Names (races/classes/attributes/skills/**traits**): [`analysis/levelup/data/names-from-roster-editor.md`](analysis/levelup/data/names-from-roster-editor.md)
- Tools added: `scripts/disasm.py`, `scripts/read-data.py`, `scripts/dump-levelup-tables.py`

---

## TL;DR

On each level gained, `PCLevelUp_` (`0x00446e28`, the real "gain a level"
routine — the name is misleading) does, in order:

| Gain | How much | Notes |
|---|---|---|
| **Hit points** | re-roll total from a per-class die + Vitality; apply `max(1, new−old)` | uses a **free-running global RNG**, so not reproducible; maxHP is monotonic |
| **Attribute points** | `1` + trait/pool bonuses, then **capped by Σ(18−attribᵢ)** | spent 1-per-point on chosen attributes; each attribute hard-capped at **18** |
| **Skill points** | `clamp(min(level−1, attrib[1]÷4), 1, …)` | spent as **+100 raw per point** on chosen skills; each skill capped at **level 12** |
| Spells / derived stats | recomputed from attributes + level | mana-ish `@0xfa`, combat-ish `@0x102` |

Primary attributes are **not auto-incremented** on level-up — you get *points*
to place. XP to reach a level is a per-class `×1.5` geometric series.

One class of level-ups is "catch-up" (XP level behind the character's
role-based *effective level*); those grant fewer points (see §5).

---

## 0. PC record fields used (offsets from record base) `[C]`

Confirmed from `AssignAbilRolls_`, `RollHpMax_`, `CurrentPCLevel_`,
`ButtABReq_`. Many 16-bit fields are read as `dword[X] >> 16` = word at `X+2`.

| Offset | Field |
|---|---|
| `0x18` | gender (indexes gender-mod table `0x5d490c`) |
| `0x1a` | race (0 Human,1 Elf,2 Dwarf,3 Gnome,4 Pixie,5 Oomphaz,6 Whiskah,7 Gourk,8 Ratling,9 Lizzord) — frail {1,4,8}=Elf/Pixie/Ratling |
| `0x1c` | class (0 Warrior…8 Barbarian…14 Zenmaster) — indexes XP table `0x5d4858`, HP-die table `0x5d4c58` |
| `0x1e … 0x2c` | **8 attributes**, word each, **hard cap 18**: `[0]`Intelligence `[1]`Spirituality `[2]`Will `[3]`Presence `[4]`Strength `[5]`Dexterity `[6]`Agility `[7]`Fortitude. HP bonus keys off `[5]`(@`0x28`); skill-point count off `[1]`(@`0x20`) |
| `0x190 … 0x194` | **trait bitfield** (`HasPCTrait_(pc,N)` = bit N); see [`data/names-from-roster-editor.md`](analysis/levelup/data/names-from-roster-editor.md) |
| `0xf0` | `bonusPool` — hidden potential, `Random(0..89)` at creation, drawn down for extra attribute points |
| `0xf6` / `0xf8` | current HP / max HP |
| `0xfa`, `0x102` | derived stats recomputed on level-up |
| `0xfe` | a 0–255 stat, neutral band 125–175, nudges level-1 HP by ±(Δ/40) |
| `0x110` / `0x114` / `0x118` | XP / next-level XP threshold / **character level** |
| `0x140 … 0x15e` | **16 skills**, raw points, word each |

Attribute/trait/race/class names are not plain strings in the exe (they live in a
data file); the names above come from the WnW Roster Editor and are cross-checked
against behaviour — see [`data/names-from-roster-editor.md`](analysis/levelup/data/names-from-roster-editor.md).
The attribute slot↔name mapping is `[I]` (editor display order, corroborated by
the derived-stat formulas placing Strength at `attrib[4]`/`@0x26`).

---

## 1. XP required per level — `CurrentPCLevel_` `0x004466e4` `[C]`

Per-class table at `0x5d4858` (stride 12): `{base, num=3, den=2}`. `num/den` is
`3/2` for **every** class; only `base` differs (900–1500). Integer recurrence:

```
threshold = base ;  delta = base ;  level = 1
if XP < base: level 1
loop:  delta = (3*delta)/2   (capped at 250000 per step)
       level++ ;  threshold += delta
       repeat while XP >= threshold
```

So cumulative XP to **reach** level `L` ≈ `base × 2 × (1.5^(L−1) − 1)` (exact
values are the floored recurrence; increments cap at 250000, making the top end
linear). Sample (full table: `data/xp-thresholds-by-class.tsv`):

| class (base) | L2 | L3 | L4 | L5 | L8 | L15 | L20 |
|---|--:|--:|--:|--:|--:|--:|--:|
| 3 (900) | 900 | 2 250 | 4 275 | 7 312 | 28 947 | 523 489 | 1 773 489 |
| 0 (1000) | 1 000 | 2 500 | 4 750 | 8 125 | 32 169 | 581 749 | 1 831 749 |
| 12 (1500) | 1 500 | 3 750 | 7 125 | 12 187 | 48 252 | 830 749 | 2 080 749 |

XP is awarded by `MonsterUpdate_` (`0x004a2e64`) / split across the party by
`TreasureDivvyExp_`/`CombatEffect_`; leveling is checked and applied by
`PCLevelUp_`, which loops so one big award can raise several levels at once.

---

## 2. Hit points — `GainHitPoints_` `0x004468f0` → `RollHpMax_` `0x00446774` `[C]`

`RollHpMax_` rolls **total max HP** for the character
at its current level. Per-class die table at `0x5d4c58` (stride 8):
`{die, vitDivisor}` (`data/hp-dice-by-class.tsv`). Dice range **d5** (classes
1, 11 — casters) to **d14** (class 8).

**Level 1:**
```
hp = floor(die/2) + (1 .. ceil(die/2)) + 5
     ± (stat@0xfe outside 125–175) / 40            // +above 175, −below 125
     + Vitality/vitDivisor      (if Vit > 6)        // deterministic bonus
     − (6 − Vitality)/2         (if Vit < 6)
     − 1                        (if race ∈ {1,4,8}) // frail races
hp = max(3, hp)
```

**Each subsequent level (2 … level):**
```
gain = (1 .. die)
       + Random(0 .. Vit/6 − 1)   (if Vit ≥ 6)
       − Random(0 .. (6−Vit) − 1) (if Vit < 6)
       − 1                        (if race ∈ {1,4,8})
gain = max(1, gain)
```

`GainHitPoints_` then computes `newTotal = RollHpMax_()` and applies
`applied = max(1, newTotal − oldMaxHP)` to both max and current HP (current only
if `>0`). So **you always gain ≥ 1 HP** and max HP is monotonic; the expected
gain per level is ≈ `(die+1)/2` plus the small Vitality term.

> **Caveat — HP is genuinely random, not per-character-deterministic.** `Random`
> (`Random_` `0x0044cc76`) is a global LCG (multiplier 31415821, seed
> `0x005D5484`). `disasm.py refs 0x5d5484` shows the seed's only writer is the
> LCG itself — there is **no per-PC reseed** around the HP roll. Because
> `GainHitPoints_` re-rolls the whole total and takes the positive difference, HP
> stays monotonic but the exact per-level amount varies run to run.

`SpellLevelTest_` (`0x004469bc`) is a *different* thing (a skill-gated value
capped at 7, keyed off skills 12–17); it is **not** on the level-up path.

---

## 3. Attribute points — pool `g_allocPts` (`0x006ba454`), spent via `ButtABReq_` `0x0043f348` `[C]`

`g_allocPts` is the shared "points to allocate" counter (same one char-creation
uses; `disasm.py refs 0x6ba454`). On level-up `PCLevelUp_` computes it:

```
ap = 1                                             // base: 1 per level
if   Heroic Legacy (trait 57): ap += 1
elif Lucky Charm   (trait 52): ap += Random(0..1)
if Random(100) < bonusPool + 25:  bonusPool −= (10..19);  ap += 1   // pool draw 1
if Random(200) < bonusPool:       bonusPool −= (5..9);    ap += 1   // pool draw 2
if level < effLevel:               // "catch-up" path — RESET and recompute
    ap = 0
    if Random(100) < bonusPool:   bonusPool −= (10..19);  ap += 1
    if Heroic Legacy and Random(100) < 25: ap += 1
room = Σ over 8 attributes of max(0, 18 − attribᵢ)
ap = min(ap, room)                                 // capped by remaining headroom
```

Each point is then spent interactively (`ButtABReq_`): **+1 to a chosen
attribute**, which does `inc word[attrib_i]` only while `< 18` and decrements
`g_allocPts` (the "−" button refunds). So a typical level yields **1–2 attribute
points**; near-maxed characters get fewer (room cap), and a low-XP-vs-role
character in catch-up gets 0–2 from the pool only.

`trait N` = `HasPCTrait_(pc, N)`, a test of bit N in the per-PC trait bitfield
at `PC+0x190`. The two here (confirmed via the roster editor's trait list, see
[`data/names-from-roster-editor.md`](analysis/levelup/data/names-from-roster-editor.md)):
- **trait 57 = Heroic Legacy** → a guaranteed extra attribute point each level;
- **trait 52 = Lucky Charm** → a 50% chance of one extra (only if Heroic Legacy is absent).

**`bonusPool` (word@`0xf0`) is a hidden "potential" stat rolled `Random(0..89)`
once at character creation** (`CreateChar_` @`0x00441958`: `Random(90)`) and
persisted in `ROSTER.DAT`/saves. It only pays *attribute* points and is drawn
down 5–19 per payout, so a lucky high roll funds a burst of extra attribute
points across roughly the first handful of level-ups, then runs dry.

---

## 4. Skill points — count `sp`, spent via `ChooseSkill_` `0x00445124` `[C]`

Separate budget from attributes. In `PCLevelUp_`:

```
if level >= effLevel:                       // normal
    sp = level − 1
    sp = min(sp, attrib[1] / 4)             // governed by attribute #1 (@0x20)
    sp = max(sp, 1)
else:                                        // catch-up
    sp = 1
```

Each point is spent by clicking a skill in `ChooseSkill_`, which does:
```
if XSkillLevel(skill) >= 12: reject      // skill cap = level 12
skill.raw += 100                                    // one point ≈ +1 level early on
if trait 35 (Quick Learner): skill.raw += 25
```

### Skill ladder — `SkillLevel_`/`SkillAtLevel_` (`0x00444d54`/`0x00444db0`)

A skill's *level* is how many times you can subtract a growing threshold from its
raw value; threshold starts at 100 and grows `×1.5` (floored). So a point (+100
raw) is a full level early, less later (`data/skill-level-thresholds.tsv`):

| skill level | raw needed | increment |
|--:|--:|--:|
| 1 | 100 | 100 |
| 2 | 250 | 150 |
| 3 | 475 | 225 |
| 5 | 1 317 | 505 |
| 8 | 4 911 | 1 702 |
| 12 (cap) | 25 650 | 8 614 |

`SkillLevel_` adds **+2** effective levels if trait 16 (**Enlightnment**)
applies. Skills also rise through **use** in play (`SkillPlusTest_` `0x004aee44`,
called from combat/steal code), independent of level-up.

---

## 5. How it fits together — `PCLevelUp_` flow `[C]`

```
while (CurrentPCLevel(pc) > pc.level) {     // one pass per level
    effLevel = EffLevel(pc)                 // role-rank based target level*
    pc.level++
    <attribute points>  → ButtABReq_      // §3
    GainHitPoints(pc)                           // §2
    <status/mana attrition rolls>           // trims bonusPool / mana
    <skill points>      → ChooseSkill_   // §4
    SpellLevelGain(pc)                       // new spells
    SetRampUp(pc); SetClanResist(pc)         // to-hit, refresh 16 skill caps
    // recompute derived stats @0xfa, @0x102 from attributes + level
}
```

\*`EffLevel` is the function the tools label `ClassExpLevel_` (`0x0043fd38`) — a
mis-aliased symbol. With selector 0 it returns a role/guild-rank–based level
(≤ `pc.level`, bytes at `0x279c–0x27a8`). When the XP level is *behind* it, the
character is in "catch-up" and both point budgets shrink (§3, §4). This is the
hook into W&W's multi-role progression; fully mapping it is follow-up work.

`SetClanResist_` (`0x00440004`) refreshes the 16 per-skill **caps** at
`pc+0x2e` each level = race skill-base table (`0x5d4ec0`, per-race row of 16
words) **+ level**.

---

## Evidence index

| Function | VA | Role |
|---|---|---|
| `PCLevelUp_` | `0x00446e28` | master "gain a level" routine |
| `CurrentPCLevel_` | `0x004466e4` | XP → level (capped ×1.5 series) |
| `RollHpMax_` | `0x00446774` | rolls total max HP |
| `GainHitPoints_` | `0x004468f0` | applies `max(1, new−old)` HP |
| `ButtABReq_` | `0x0043f348` | spend 1 attribute point (cap 18) |
| `ChooseSkill_` | `0x00445124` | spend 1 skill point (+100 raw, cap L12) |
| `XSkillLevel_` / `SkillLevel_` / `SkillAtLevel_` | `0x00444d20` / `…d54` / `…db0` | skill ladder |
| `AssignAbilRolls_` | `0x00440ab4` | creation attributes (context) |
| `SetClanResist_` | `0x00440004` | refresh 16 skill caps |
| `Random_` | `0x0044cc76` | global LCG (HP/point randomness) |
| `EffLevel_` (aliased `ClassExpLevel_`) | `0x0043fd38` | role-rank effective level |

Data tables: `0x5d4858` XP, `0x5d4c58` HP dice, `0x5d4ec0` race skill-base,
`0x5d494c` class attribute-priority, `0x5d4b40` class attribute minimums,
`0x5d49c4`/`0x5d490c` race/gender attribute modifiers.
