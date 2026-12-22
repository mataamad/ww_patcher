# Corpus-wide quest/flag dependency audit — findings

Generated cross-reference: [quest-graph.md](quest-graph.md) (re-run `python scripts/quest-graph.py
--md analysis/quests/quest-graph.md`). This note is the hand-written reading of it.

The audit scans all GM town scripts for every quest-state **read** (IF/IFNOT over a GMEvalExpr query)
and **write** (the state-set opcodes), using the handlers' own range checks as validity filters so it
also catches the reply-dispatch accept handlers the control-flow walker can't reach. Four state
systems: `journal[key]` (per-PC byte), `PCflag[idx].bit` (per-PC bit), `world[w1][w2]` (GLOBAL byte),
`story[bit]` (GLOBAL bit). Writer opcodes: journal `0x23/24/25`, PCflag `0x13`, world `0x14`, story
`0x35`.

## Headline results

1. **The two broken quests.** Of all guild quests, only journal keys `0x2e` (Leprechaun, `dir[15]`) and `0x34` (Aegis,
   `dir[19]`) are accepted somewhere and never finished anywhere: the hand-in marks the previous quest instead. Cause and
   fix are in [quest-order-fix.md](quest-order-fix.md).

2. **~~A second Talon-like candidate — the Warrior/SMIT guild (dir2, "Sir Elgar").~~ CHECKED: NOT a
   bug — an intended sequential job chain.** `journal[0x17]`=Job One, `[0x18]`=Job Two, `[0x3c]`=Troll
   Job. The offer chain (`+0x30f`) reads: no job started → offer Job One; Job One done (`0x17!=0`) +
   Job Two not (`0x18==0`) → offer Job Two `+0x3b8`; Job Two done → offer Troll `+0x3f9`. Every branch
   advances to the correct next offer — no dead-end, unlike Talon (where a *sibling* quest blocked
   another with no recovery). The audit's mutual-gate heuristic false-positives on ordinary
   sequential chains; this was one.

3. **Barrenhawk (dir9) runs a 4-quest chain** `journal[0x0]/[0x23]/[0x24]/[0x42]`, each accept gated
   on the later ones being `==0`. Looks like intended sequencing (offer next only if later not taken);
   flagged for completeness, no obvious bug.

4. **World flags are set OUTSIDE GMDATA.** Every `world[w1][w2]` a town reads has **no GMDATA writer**
   — they're set by the exe / world events (combat kills, item pickups, area triggers). This is the
   key structural fact when a quest depends on something that happens in the world, like the opened shrine
   (`world[0xb][0x19]`).

5. **Story flags:** `story[0x0]` is the only cross-town one (written by towns 13/14/18, read by 14);
   `story[1..0x1f]` are each a single town's progression flag (e.g. `story[N]` = "guild N intro done").

## Tooling caveat surfaced by the audit
"town N" in this file means `dir[N+3]`. The older town readers started at `dir[3]` but took the N-th strings
block, so they showed each town its neighbour's text; that is how `dir[16]` (Town Hall) came to be read as the
Rogue guild. They were removed on 2026-12-22. Use directory numbers: `analysis/scripts-dump/INDEX.md`.
