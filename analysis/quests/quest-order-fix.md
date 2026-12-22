# Talon's Fang and Shrine of Anephas: cause and fix (2026-12-22)

`scripts/apply-quest-fix.py` writes a corrected `GMDATA.PAK`; `python tests/quest_sim.py` runs the real script
bytes before and after. Checked in simulation only, not yet played.

Journal states: 1 accepted, 2 objective reached, 3 finished. `SET_JRNL` = `23 | pcSel w | key w | 00 | value w`.

| guild | script | quest keys |
|---|---|---|
| Miruth, Rogue | `dir[15]` @0x589d | Talrik's Hook 0x2d, Leprechaun 0x2e, Talon's Fang 0x4b |
| Sabastio, Wizard | `dir[19]` @0x746c | Living Seed 0x33, Aegis 0x34, Mada Mabbig 0x47 |

**Talon's Fang.** Handing in the Leprechaun quest marks *Talrik's Hook* (0x2d) finished instead of the Leprechaun
(0x2e). The Leprechaun stays "accepted" for good, so the script at +0x5f9 thinks a job is still running and
offers nothing more. It also pays the 5000 XP again on every visit. Fix: key 0x2d -> 0x2e at file 0x5945 and
0x597a (there are two hand-in branches). This is why declining the Leprechaun quest was a workaround.

**Aegis.** Two mistakes. The hand-in at +0x14f marks the *Seed* finished instead of the Aegis (same repeat
payout): 0x33 -> 0x34 at file 0x75bb. The offer at +0x638 is refused once the shrine is open
(`world[0xb][0x19]`), but the Seed quest makes you open it first: `077406` -> `073b06` at file 0x7aa4, so the
offer is made either way. With the shrine already open the quest can be handed in straight away.

Saves already stuck repair themselves: the next visit to the guild pays once and marks the right quest.
Of all guild quests, only keys 0x2e and 0x34 were accepted somewhere and never finished anywhere.

## What an earlier attempt got wrong
* Talon's Fang: edited `dir[16]`, which is Duke Brinsly's Town Hall (keys 0x45 Hydra, 0x46 Gineleng), because the
  notes' "town 13" index was off by one. Effect: the Gineleng job could be offered again.
* Aegis: treated `world[8][0xc8]` as a story step. It means "Mada Mabbig is dead", so the Aegis was never offered
  after that quest. Worse than the original.
