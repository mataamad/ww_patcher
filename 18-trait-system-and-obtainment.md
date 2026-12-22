# 18 — The trait/ability system and how traits are obtained

Reverse-engineering of DEEP6's **trait** system (the "special abilities" incl.
Heroic Legacy, Lucky Charm, Quick Learner, the class signatures, …), prompted by
"how does a character get Heroic Legacy?". Complements the guild-script work in
[15-gm-script-engine-and-gmdata-format.md](15-gm-script-engine-and-gmdata-format.md)
and the level-up formulae in [17-levelup-formulae.md](17-levelup-formulae.md).

Addresses are for `deep6-hp-patch-1.00.exe` (image base `0x00400000`). Read-only.
Confidence: `[C]` confirmed / `[I]` inferred. Names of traits/races/classes come
from the WnW Roster Editor, cross-checked against behaviour — see
[analysis/levelup/data/names-from-roster-editor.md](analysis/levelup/data/names-from-roster-editor.md).
Reusable tool: `python scripts/trait-info.py [bit]`. **Full 66-trait census (how
each is obtained, and the 21 that aren't):**
[analysis/traits/trait-census.md](analysis/traits/trait-census.md).

## Direct answer: Heroic Legacy (trait 57) is **unobtainable in normal play** `[C]`

**No guild sells it, at any rank, and nothing else grants it.** Every trait-grant
mechanism in the exe was mapped; trait 57 is in none of them:

- **Not racial** — `GetPCClanTrait_` gives each of the 10 races one trait; none is 57.
  (Lucky Charm=52 is the Gnome's — confirmed.)
- **Not a class signature** — `GetPCRoleTrait_` gives each advanced class one
  signature; none is 57.
- **Not granted by any guildmaster script** — the give-trait action (op `0x15`
  sub-op 5 → `0x54d2be` → `GivePCTrait_`) is **absent from all 21 town scripts**.
- **Not trainable at any guild** — `GetTrainFlags_` (`0x52d798`) builds each guild's
  training menu; the full offering map is below (`analysis/traits/guild-training-offerings.txt`).
  **Trait 57 (`0x39`) is referenced nowhere in `GetTrainFlags_`** — no guild button
  is ever created for it, so `GUILDTrainTrait_` can never be invoked with it.

The training **price table** `0x5ed018` does list trait 57 at 25,000 gold, but that
is a complete 66-entry lookup; a price with no menu button is dead data. **Earlier
draft wrongly inferred "buyable" from the price alone — corrected here: no guild
offers it.**

So Heroic Legacy is a fully-implemented, manual-documented trait (the `+1
attribute point/level` in `PCLevelUp_` works if bit 57 is set) whose **grant
was never wired into the shipped data** — cut/unfinished content. The only ways to
get it are the **roster editor** (toggle bit 57) or a save-game edit.

> Scope: this covers the town/guild side (race, class, guild scripts, guild
> training, role ascension) — the domain of a Role/level-up trait like this one.
> The wild-NPC VM (`ExecuteCode_`, `.nvs` files) and item/spell effects were not
> exhaustively scanned; they grant quest/combat traits (e.g. Regeneration,
> Vampyrism are also absent town-side), but a Role progression bonus would not
> live there. `[I]`

## Guild training offering map (`GetTrainFlags_`, all 5 guilds) `[C]`

`GetTrainFlags_(pc, guildType)` — guildType **0=SMIT 1=MAGE 2=TEMPLE 3=PAWN 4=DOJO**;
gate `edi = PC+0x2794[guildType]` = the PC's rank in that guild. A trait is offered
when `rank > N`:

| Guild | Trait (rank gate) |
|---|---|
| **SMIT** | Blacksmith(>2), Double Strike(>3), Ironmight/Stun Blow/Fletchery(>4), Oath of Swords(>5) |
| **MAGE** | Ancient Lore(>2), Occultist(>3), Scroll Lore/Quickspeak(>4), Oath of Scrolls(>5) |
| **TEMPLE** | Ancient Lore(>2), Cabalist(>3), Healer/Crusade/Quickspeak(>4), Oath of Scrolls(>5) |
| **PAWN** | Sneak/Musician(>1), Ancient Lore/Merchant(>2), Trickery/Deadfall(>3), Iron Lung/Cloak of Night(>4), Backstab(>5) |
| **DOJO** | Spirit Shield/Lethal Fist/Cloak of Night/Deadfall/Tiger Strike(>2), Double Strike(>3), Backstab/Chi-Master(>4), Enlightnment(>5) |

27 distinct traits are guild-trainable. **Heroic Legacy is not among them.**

## How traits are stored and tested `[C]`

A per-PC **bitfield at `PC+0x190`** (≥2 dwords, 66 traits). Helpers in module `0xae`:

| Function | VA | Role (names are misleading) |
|---|---|---|
| `HasPCTrait_(pc,N)` | `0x580e60` | **test** bit N: `[pc + (N/32)*4 + 0x190] & (1<<(N%32))` |
| `GivePCTrait_` | `0x580f98`/`…fab` | **set** bit (`or`) — grants a trait |
| `TakePCTrait_` | `0x580f78`/`…8d` | **clear** bit (`and ~`) — removes a trait |
| `MakeTraitList_` | `0x580fb8` | **enumerate** active traits into a list |

Trait numbering (bit N) is fixed; full name map in the names doc. The level-up code
tests 16=Enlightnment (+2 skill lvl), 35=Quick Learner (+25 skill raise),
52=Lucky Charm & 57=Heroic Legacy (attribute-point bonuses).

## The five ways a trait bit gets set (`GivePCTrait_` callers) `[C]`

| Source | Site | What it grants |
|---|---|---|
| **Race** (at creation) | `CreateChar_` @`0x44193d` via `GetPCClanTrait_` | the race's trait (table below) |
| **Class signature** (guild script) | `GMExecuteCode_` @`0x54e026` via `GetPCRoleTrait_` | the advanced class's signature ability |
| **Arbitrary give-trait** (guild script) | `GMExecuteCode_` op `0x15`/5 @`0x54d2be` | any trait — **unused in shipped scripts** |
| **Guild training** (buy) | `GUILDTrainTrait_` @`0x52ea9c` | the trained trait; price from `0x5ed018[trait]` |
| Misc | `ExecuteCode_` (wild NPC VM), `ApplyPolymorph_`, `ReversePolymorph_`, `ExecuteEventCode_` | special-case |

### Race → trait  (`GetPCClanTrait_` `0x00440074`, applied at creation) `[C]`
Human→Nat.Leader · Elf→Quick Learner · Dwarf→War Cry · **Gnome→Lucky Charm** ·
Pixie→Dodge · Oomphaz→Mana Seed · Whiskah→Night Vision · Gourk→Bloodscent ·
Ratling→Gold Digger · Lizzord→Snakeskin.

### Class → signature trait  (`GetPCRoleTrait_` `0x00440104`) `[C]`
Ranger→Hawks Brow · Bard→Musician · Samurai→Anc.Guide · Paladin→Noble Cause ·
Barbarian→Fury · Monk→Nature Keeper · Ninja→Cloak of Night · Warlock→Ancient Lore ·
Assassin→Backstab · Valkyrie→Invinc.Will · Zenmaster→Grave Bind.
(Basic classes 0–3 Warrior/Wizard/Priest/Rogue: no signature.)

## Guild training economy `[C]`

- **Price table** `0x5ed018` — one dword per trait (gold), all 66 populated
  (500–50,000). But a price is only reachable if a guild **offers** the trait
  (creates its button in `GetTrainFlags_`); the map above is the real set. Trait 57
  has a price (25,000) but no button → not buyable.
- `GUILDTrainTrait_` (`0x52ea9c`): checks the "already-owned" bit in `PC+0x27bc`
  (abs `0x6619dc`), checks gold `PC+0x328`, `TakePCGold_(price)`, marks
  `PC+0x27bc`, `GivePCTrait_`. `GUILDTrainSkill_` (`0x52e944`) is the parallel path
  for **skills** (writes `skill[]` at `PC+0x140`), not traits.
- Whether a trait is *offered* by a given guild is decided in `GetTrainFlags_`
  (`0x52d798`) from the per-PC role array `PC+0x2794` (abs `0x6619b4`) — set by
  guild-join/role code (`SmitGuildJoin_`, `SmitGuildEligible_`, GM-script op 39 @`0x54de59`).

## GMDATA.PAK give-trait encoding (for completeness) `[C]`

Give-trait is **op `0x15` sub-op 5**, not a bare opcode (`0x3E`'s handler
`0x54d2be` is only reachable through op `0x15`'s dispatch; the main fetch rejects
opcodes > `0x35`). Byte layout when present:
`15 <targetPC:word (FFFF=current)> 05 00 <mode> <operand>` — mode 0 = immediate
word, mode 1 = nested `GMEvalExpr_` expression. A "give trait 57 to current PC"
would be `15 FF FF 05 00 00 39 00`. **No such sequence exists in GMDATA.PAK.**

## Open items

- **Resolved:** the guild→offered-traits map is fully decoded (`GetTrainFlags_`,
  table above). Heroic Legacy is offered by no guild.
- The wild-NPC VM (`ExecuteCode_`) trait grants (`.nvs` files) and item/spell effects
  weren't exhaustively scanned. They grant quest/combat traits, not Role
  progression bonuses, so they don't affect the Heroic Legacy conclusion — but a
  full trait-grant census would confirm the other 21 "granted by nothing" traits.

## Tooling

- `scripts/trait-info.py` — name + grant sources + training price per trait.
- `scripts/dump-scripts.py` — GMDATA.PAK / NPCDATA.PAK scripts.
- `scripts/disasm.py`, `scripts/read-data.py` — general RE.
