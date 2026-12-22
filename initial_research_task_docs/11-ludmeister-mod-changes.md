# Ludmeister mod: characterization of changes

This document characterizes what the Ludmeister gameplay mod changes, sourced from the
author's own release notes (patch notes) held locally. It fulfils the "Characterise exactly
what Ludmeister changes" research task. It is documentation only: none of the mod is used in this repo.

## Identity and provenance

- Author: **Jeff Ludwig — "Ludmeister"**, `http://jeffludwig.com/`. This is the same site that
  hosts the Heuristic Park Patch 1.00, the Town AVI XP fix, and the Ross Ridge graphics-patch
  mirror. "His
  website" in the task note is `jeffludwig.com`.
- Version: **v1.1, rev. 1**. Readme dated 3 May 2012; payload files dated 29 April – 1 May 2012.
- Includes **SoftBeard's No-CD fix**, credited in the readme.
- The mod **layers on top of** HP Patch 1.00 + the Town AVI XP pack + the Ross graphics patch
  (per the readme's install steps). The modded `deep6.exe` is therefore an HP-1.00-derived build
  (not retail-derived) that additionally carries the No-CD change. This matches
  [01-patch-lineage.md](01-patch-lineage.md) §5.

### Local artifacts (primary source and payload)

Location: `<local>\Wizards and Warriors\`
(ZIP + loose readme at that root; payload under `Wizards-and-Warriors_Ludmeister-Mod-v1.1\`).

| File | Bytes | SHA-256 | Role |
|---|---:|---|---|
| `Wizards-and-Warriors_Ludmeister-Mod-v1.1.zip` | 1,108,398 | `df439980dd3e854ed0d95e57ce0fa8a4f2ab3da612abda928ad9aaf814f65171` | Distribution archive |
| `WnW-Ludmeister-mod-v1.1-readme.txt` | 7,593 | `f73c1e970ebc4765396872517cd959e8ad47db8b8a7ecba3210c772d58db4d84` | **Patch notes (primary source)** |
| `deep6.exe` | 2,304,147 | `497525af39b222e162de0a0b626fc124995d5b7eea4d5d3fe11e0f567778b3a4` | Modded executable (HP 1.00 + rules + No-CD) |
| `D6ITEM.dat` | 243,672 | `d9a1a28a669fcd9ce559a5dc57ee733218c9c7a8d45d4d474565b3df07d75bb0` | Item database |
| `D6MONS.DAT` | 126,820 | `9c68a6d42e830b3ce7e44b76f9c8de81c3426f677677ce2aeb9098ba78d2fd5f` | Monster database |
| `D6TRLIST.DAT` | 3,780 | `8324e6ffa7b0414067b1e904f565c877afb48251755ee34ebb04c63fb7be3adc` | Treasure-drop list |

The loose root `WnW-Ludmeister-mod-v1.1-readme.txt` is byte-identical to the extracted copy
(same SHA-256). The mod ships **exactly four payload files** (one exe + three `.DAT`) plus the
readme — this matters for locating changes (see below).

### Download provenance (jeffludwig.com)

Confirmed against the site on 18 July 2026 (downloads index:
`https://jeffludwig.com/wizardswarriors/download.php`):

- **Download page (v1.1 rev. 1):** `https://jeffludwig.com/downloads/thank-you.php?tag=ww-mod-v1.1`
- **Exact archive URL:** `https://jeffludwig.com/downloads/Wizards-and-Warriors_Ludmeister-Mod-v1.1.zip`
  — listed as 1.05 MB, released 30 April 2012, updated 4 May 2012. The archive filename and size
  match the locally held copy, so the local zip is this distribution.
- The readme internally calls its own archive `Wizards_and_Warriors-Jeff_Mod.zip` (install step
  6); that is stale internal text — the actual distributed and locally held archive is
  `Wizards-and-Warriors_Ludmeister-Mod-v1.1.zip`.
- A separate **v1.0** is still offered on the site
  (`https://jeffludwig.com/downloads/thank-you.php?tag=ww-mod` →
  `https://jeffludwig.com/downloads/Wizards_and_Warriors-Jeff_Mod.zip`, 1.05 MB, dated 13 March
  2009). It was **downloaded on 18 July 2026** and saved locally — renamed to flag it as the
  superseded release — as `downloads/Wizards_and_Warriors-Jeff_Mod (old version v1.0).zip`
  (upstream filename `Wizards_and_Warriors-Jeff_Mod.zip`); 1,105,768 bytes, SHA-256
  `bbeb0783a2c47a7f092a871d3163473bc5ec0a99d0fe32e82238961b26117c43`.
  Its payload mirrors the v1.1 four-file layout — `deep6.exe` (2,304,147 B), `D6ITEM.dat`
  (243,672 B), `D6MONS.DAT` (126,820 B), `D6TRLIST.DAT` (3,780 B) — plus a shorter
  `WnW-Ludmeister-mod-v1.0-readme.txt` (2,471 B). Every payload file is the same size as its v1.1
  and pre-mod baseline counterpart, so retail/HP → v1.0 → v1.1 can be diffed on the same layout.
- Sibling downloads confirm the URL pattern already recorded elsewhere in the dossier: HP patch
  `?tag=ww-hp-patch-v1.0`, Town AVI `?tag=ww-townavi`, Ross `?tag=ww-ross-ridge`
 . The page's own
  changelog excerpts (skill points, spawn rates, wand reclassification) match the local readme,
  confirming the readme is the published patch-notes text.

## Correction to earlier docs: three data files, not two

[FUTURE-PLANS.md](../FUTURE-PLANS.md) and [01-patch-lineage.md](01-patch-lineage.md) §5 name
`D6ITEM.DAT` and `D6MONS.DAT` as "the main Ludmeister data files." The mod actually ships
**three** data files. The readme's install step 5 is explicit: "Backup your deep6.exe,
d6trlist.dat, d6item.dat, and d6mons.dat files." The third is **`D6TRLIST.DAT`** (the
treasure-drop list), which carries the "modified treasure drops" change.

## What the mod changes (from the author's release notes)

Evidence tag: **Stated** = written in the author's readme (primary source, held locally). The
readme describes *intent and behavior*, not implementation. Which file each change lives in, and
the exact numeric deltas, are **not yet diffed** — that is the deferred byte-level work below.

Because the mod ships exactly four payload files, every change must live in one of them:

- item stats → `D6ITEM.dat`;
- monster stats / equipment / attacks / EXP → `D6MONS.DAT`;
- treasure tables → `D6TRLIST.DAT`;
- everything else (class/skill/magic rules, formulas, spawn rates, XP curves, No-CD) has no
  other data file to live in, so it must be in **`deep6.exe`** — "(by elimination)" below.

| # | Ver | Change (as stated) | Category | Likely location |
|---|---|---|---|---|
| 1 | 1.1 | Item rebalance pass 2: increased weapon **range** for many longswords, larger axes, greatswords, staves, spears; minor v1.0 item fixes | Balance/content | `D6ITEM.dat` |
| 2 | 1.1 | New monster equipment: many monsters throw **darts**; some strong monsters monkey-grip a 2-handed weapon **and** wield a primary in the off-hand | Balance/content | `D6MONS.DAT` |
| 3 | 1.1 | **Class skill-access** edits (per-class open/close list, reproduced below) | Balance/content | `deep6.exe` (by elimination) |
| 4 | 1.1 | **Wands reclassified as daggers** (item weapon-class change) | Balance/content | `D6ITEM.dat` (item class field) |
| 4b | 1.1 | Priests & Monks can gain **Dagger** skill (so, with #4, they can use wands) | Balance/content | `deep6.exe` (by elimination) — part of #3 |
| 5 | 1.1 | Off-affinity spell learning threshold changed from `floor(skill / 2)` to `skill − 2` | Balance/content | `deep6.exe` (formula) |
| 6 | 1.1 | **New spell disciplines opened per class** (affinity / no-affinity, reproduced below) | Balance/content | `deep6.exe` (by elimination) |
| 7 | 1.1 | **Skill points per level** changed to `(Int / 4) + (CurLevel / 2)`, min 1; halved (min 1) if the current class is not the character's highest level | Balance/content | `deep6.exe` (formula) |
| 8 | 1.1 | **Monster spawn rates** increased: "Seldom" ≈ old "Average", "Average" ≈ old "Often", "Often" > old "Often" (denser and more frequent) | Balance/content | `deep6.exe` (by elimination) |
| 9 | 1.0 | Amazoni Mantraps & Jungle Lilies: **removed** the long-range poison-gas "smite party now" attack; they keep a long-range melee lash (can poison/paralyze/kill) | Balance/content | `D6MONS.DAT` |
| 10 | 1.0 | Items "exhaustively rebalanced": new **class restrictions**; some power tweaks; more items **enchantable** at Temple & Magic Shop | Balance/content | `D6ITEM.dat` |
| 11 | 1.0 | More non-combat items **stackable** + **auto-pickup** when a carrier is selected | QoL / convenience | `D6ITEM.dat` flags (+ maybe `deep6.exe` for auto-pickup behavior) |
| 12 | 1.0 | Early "Damned Bats" EXP increased (Worgurs, Night Bats, Piranhas, etc.) | Balance | `D6MONS.DAT` |
| 13 | 1.0 | Per-class **experience progression** tweaked | Balance | `deep6.exe` (by elimination) |
| 14 | 1.0 | Many monsters bring new equipment; some **treasure drops** modified | Balance/content | `D6MONS.DAT` + `D6TRLIST.DAT` |
| 15 | 1.0 | **No-CD check removed** (SoftBeard's fix) — play without the CD after a full install | Compatibility / copy-protection | `deep6.exe` |

### Class skill-access changes (readme, verbatim intent)

- Warrior: no changes
- Rogue: opens Vinecraft; does **not** open Axe
- Priest: opens Dagger, Bow, Fiendcraft
- Wizard: opens Mooncraft
- Ranger: opens 2nd Weapon, Stealth
- Bard: opens Spiritcraft, Fiendcraft, Stealth, Artifacts; does **not** open Axe, Mace
- Samurai: opens 2nd Weapon, Stonecraft; does **not** open Axe, Mace
- Paladin: no changes
- Barbarian: opens Forge
- Monk: opens Dagger, Vinecraft, Stonecraft, Artifacts; does **not** open Mace, Shield
- Ninja: opens 2nd Weapon, Vinecraft, Scout, Stealth; does **not** open Axe, Mace, Shield
- Warlock: opens Shield, all Craft skills, Artifacts
- Assassin: opens 2nd Weapon, Suncraft, Scout, Stealth, Deathstrike
- Zenmaster: no changes
- Valkyrie: opens Suncraft

### Spell disciplines opened per class (affinity / no-affinity)

| Class | Affinity | No affinity |
|---|---|---|
| Rogue | — | Vine |
| Priest | Spirit, Vine | Fiend |
| Wizard | Sun, Stone | Moon |
| Ranger | Vine | — |
| Bard | Moon | Spirit, Fiend |
| Samurai | Sun | Stone |
| Paladin | Spirit | — |
| Monk | Spirit | Vine, Stone |
| Ninja | Moon | Vine |
| Warlock | All | — |
| Assassin | Moon, Fiend | Sun |
| Zenmaster | All | — |
| Valkyrie | Spirit, Stone | Sun |

"Affinity" spells are learnable to the class's full skill level; "no affinity" spells are capped
by the changed `skill − 2` rule (#5).

## Cosmetic / QoL vs balance/content (the FUTURE-PLANS split)

The FUTURE-PLANS task asks to separate cosmetic/QoL from balance/content. The result is stark:

- **Balance/content:** items 1–10, 12–14 — i.e. almost the entire mod. These change the game's
  difficulty, class design, magic system, economy, and monster behavior.
- **QoL / convenience:** only item 11 (stackable non-combat items + auto-pickup), and even that
  is entangled in the D6ITEM.dat item rebalance.
- **Compatibility / copy-protection:** item 15 (No-CD). Not a balance change, but it defeats copy
  protection and diverges the exe from the clean baseline.
- **Purely cosmetic:** none described.

Conclusion: there is essentially nothing here that can be cherry-picked as a safe cosmetic/QoL
tweak. This supports the existing decision to keep the mod out of the default clean build. Any
future adoption would have to be a deliberate, opt-in, per-change data/exe patch — not a wholesale
merge — as already framed in [FUTURE-PLANS.md](../FUTURE-PLANS.md).

## Making this "exact": deferred byte-level diff

The readme gives the author's intent, not exact deltas. To characterize the mod *exactly*, diff
each modded file against its correct pre-mod baseline. All baselines are held locally and are the
**same size** as the modded files (fixed-record databases / same-layout exe), so a same-layout
byte comparison is valid — use [scripts/compare-deep6.py](../scripts/compare-deep6.py) for the
`.DAT` files and for a first-pass exe compare, then function-aware work (as in Phase 1) to read
the exe rule changes.

| File | Modded (Ludmeister v1.1) | Baseline | Baseline source | Bytes |
|---|---|---|---|---:|
| `deep6.exe` | `497525af…` | HP Patch 1.00 `0bd07696…` | [exe_variants](../exe_variants), provenance doc | 2,304,147 |
| `D6ITEM.dat` | `d9a1a28a…` | HP-patch item file `7bf208bf…` **(verified identical to the HP archive's own `D6ITEM.DAT`)** | `WizardsWarriors_old\backups\`, `WwpatchV1_0\`, `waw10b_unofficial\` | 243,672 |
| `D6MONS.DAT` | `9c68a6d4…` | retail-era `82e87588…` | `WizardsWarriors_old\backups\` | 126,820 |
| `D6TRLIST.DAT` | `8324e6ff…` | retail-era `e290096e…` | `WizardsWarriors_old\backups\` | 3,780 |

Baseline caveats:

- The HP patch shipped only `D6ITEM.DAT` among these three, so its baseline is the HP-patch file
  (dated 7 Dec 2000, hash-confirmed above). `D6MONS.DAT` and `D6TRLIST.DAT` were never in the HP
  patch, so their baselines are the **retail-era** files (dated 25 Aug 2000) preserved in
  `WizardsWarriors_old\backups\`. Freeze these into an evidence set before diffing.
- The modded `deep6.exe` contains **both** the gameplay-rule changes **and** the No-CD change, so
  an exe diff against clean HP 1.00 will show both. The collection's crack payload
  (`waw10b_crack\deep6_crk.exe` + `waw11b.crk`) can help localize the No-CD bytes so they can be
  separated from the rule changes.
- The `CheckBlockInput_` input lock is byte for byte the same in this exe.

## Cross-references

- Version lineage: [01-patch-lineage.md](01-patch-lineage.md) §5.
- Ideas for using parts of the mod: [FUTURE-PLANS.md](../FUTURE-PLANS.md).
