# 20: Quest bugs

Two guild quests in Brimloch Roon, the last town, can't be obtained in normal play. The cause and the fix are in
[analysis/quests/quest-order-fix.md](analysis/quests/quest-order-fix.md), and `scripts/apply-quest-fix.py` writes a
corrected `GMDATA.PAK`. The fix has been checked by running the real script bytes in a simulator
(`python tests/quest_sim.py`), **not in the game yet**.

This doc has the symptoms, the bugs that are still open, and what the official patches fixed.

## 1. The two quests

### Talon's Fang (Rogue guild, Miruth)

| # | quest | reward | guild level |
|---|---|---|---|
| 1 | Deliver a hook to the pirate Talrik | 2500 XP | 5 |
| 2 | Prove the Leprechaun exists (bring the Stone of Clover) | 5000 XP | 6 |
| 3 | **Bring the Talon's Fang from Collasium** | 5000 XP, 5000 gold | 7 |

**Symptom:** once you accept quest 2, quest 3 is never offered. Players worked around it by having one thief decline
the Leprechaun quest.

**Cause:** handing in the Leprechaun quest marks Talrik's Hook as finished instead. The Leprechaun quest stays open
for good, so the guild thinks you still have a job.

### Shrine of Anephas, also called the Aegis (Wizard guild, Sabastio)

| # | quest | reward |
|---|---|---|
| 1 | Kill the vampire Mada Mabbig | 2500 XP, guild level 7 |
| 2 | Bring a seed from the Living Tree | 5000 XP |
| 3 | **Break the ward and open Anephas' Shrine** | 5000 XP |

**Symptom:** the trees that drop the seed are past the shrine, so quest 2 makes you open it. After that, quest 3 is no
longer offered.

**Cause:** there are two mistakes. The offer is refused once the shrine is open, and handing the quest in marks the
Living Seed as finished instead of the Aegis.

## 2. Other bugs that are still open

From player guides and forums. None of these is fixed by Patch 1.00, GOG or this repo, except the last one.

| bug | where | notes |
|---|---|---|
| Leprechaun's Charm crashes the game when equipped | item | Patch 1.00 fixed the same crash for the Vampire's Ring |
| The dragon never gives you the sword Elseramavin | Erathsmedor | happens if you type the word; picking it from the Talk list works |
| Scanthril's burrow quest can't be finished | Ratling assassin | the burrow is not in the game |
| The NPC's inventory fills up | arrow delivery for the Bushi guild | only if enough of the party carry the arrow |
| More than 20 skills or 10 traits don't fit | level-up, character sheet | **fixed here**, [doc 26](26-skill-and-trait-scrollbars.md) |

Not a bug: the Leprechaun himself is a red herring. The Stone of Clover is in his treasure, in the shrine area.

## 3. What the official patches fixed

**Patch 1.00** (December 2000, included in the GOG version):

- shops and guilds ignore clicks while a quest is handed in or assigned
- the Eye of the Serpent no longer disappears after killing the Colanth
- meeting Scabban outside the lab counts
- clearer credit for the Toad Village quest
- Jathil's scroll and Grue Morde no longer pay out repeatedly
- the elevator in the Anephas shrine keeps working after you leave
- the Pyramid of Cet teleporter no longer traps you after the ending
- the Vampire's Ring no longer crashes the game

**GOG** added less mouse lag, a fix for entering buildings and a fix for Gareth not appearing.

## 4. Where quest state lives

Offers, acceptance and hand-ins are all in the scripts in `GMDATA.PAK`. Each character has two arrays:

| array | address | written by |
|---|---|---|
| journal bytes, one per quest (1 accepted, 2 objective reached, 3 finished) | `0x660F06` (character + `0x1CE6`) | opcodes `0x23` to `0x25` |
| flag bits | `0x6610C8` (character + `0x1EA8`) | opcode `0x13` |

There are also global story bits (`0x5D2090`) and world flags (`0x9692A0`). The game itself sets the world flags, for
example when something dies or opens.

The "Quests" button in a guild has nothing to do with these. It lists special shop items, limited by guild rank.

## 5. Reading the scripts

```powershell
python scripts/dump-scripts.py --pak GMDATA --block 15     # Miruth
python scripts/dump-scripts.py --pak GMDATA --block 19     # Sabastio
python scripts/quest-graph.py --block 15                   # only the quest reads and writes
```

`IF` works backwards from what you might expect: when the condition is **true** it skips the next instruction, which is
always a `GOTO`. Opcode `0x03` is IF and `0x04` is IF NOT. They are encoded as
`op | operand type | operand | compare (0 ==, 1 !=, 2 <, 3 >) | 0 | value`, or with `1` and an operand in place of
`0 | value`. The full reference is [analysis/gm-script-vm/README.md](analysis/gm-script-vm/README.md).
