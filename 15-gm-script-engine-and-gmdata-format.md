# The guildmaster/NPC script engine and GMDATA.PAK format

How town guildmaster and wild-NPC dialogue actually works in DEEP6: a bytecode virtual machine (`GMExecuteCode_`) interpreting per-town scripts stored in `GMDATA.PAK`, with rewards delivered as opcodes embedded in the dialogue. This is the layer that makes the reward **non-atomic** (see [14-guild-reward-system-architecture.md](14-guild-reward-system-architecture.md)); reading it is how we'll design a *targeted* fix.

Confidence tags: `[C]` confirmed from disassembly/data, `[I]` inferred, `[G]`/`wip` suspected or not yet pinned. Reproduce with `scripts/dump-scripts.py` and `scripts/disasm.py` (`calls`, `xref`).

## Two front-ends, one VM

The same bytecode interpreter drives both systems, sharing its state globals: `[C]`

- **Town guildmasters/NPCs:** `GMInitGM_` → `GMCodeInit_`/`GMCodeLoop_` → **`GMExecuteCode_`** (VA `0x0054C834`).
- **Wild-world NPCs:** `NpcInitNPC_` → `NPCCodeInit_`/`NPCCodeLoop_` → **`ExecuteCode_`** (VA `0x004AA…`).

Both read/advance the same globals, so the analysis of one transfers to the other. The town side is what matters for the guild reward bug.

### Data files: town vs wild `[C]`

The two front-ends store their data differently (all files in the game root and on the disc images):

| System | Files | Contents |
|---|---|---|
| **Town guildmasters** | `GMDATA.PAK` (single file) | Self-contained: 21 towns' code blocks **and** strings blocks bundled together (this document). |
| **Wild-world NPCs** | `*.nvs` (~66, one per area — `crypta.nvs`, `dragona.nvs`, `minesa.nvs`, `pyrama.nvs`, `ttoada.nvs`, …) | Per-area NPC instances: world position (floats), NPC type/id, flags, and conversation **script bytecode**. Binary, **no inline text** — dialogue is referenced by string ID. |
| | `*.l2n` (~66) | Per-area level data, paired 1:1 with each `.nvs`. |
| | `D6NPC.DAT` (global, ~4,968 B) | NPC type/definition table. |
| | `D6STRING.DAT` (global, ~47,726 B) | Global string pool: `[uint32 count=1866][count × (uint32 id, uint32 offset)][NUL-terminated text]`. Wild-NPC dialogue text lives here, referenced by ID. |
| | `GMDATA.PAK` record[0] | The wild-NPC topic/keyword list ("Hail / Trade / Gael Serran / Crypt / Graveyard / …"). |

The exe references `.nvs` (`0x1ad8dc`), `.l2n` (`0x1ad8e4`), `D6NPC.DAT` (`0x1abd00`), and `GMDATA` (`0x1b2474`). Loader entry points on the wild side are `NPCLoadCode_`/`NpcInitNPC_` → `ExecuteCode_`, mirroring `GMLoadCode_`/`GMInitGM_` → `GMExecuteCode_`.

## The interpreter (`GMExecuteCode_`) — a resumable coroutine

Fetch/dispatch loop (head at `0x54c834`): `[C]`

```
scriptIP   = [0x90803c]      ; persistent instruction pointer (a GLOBAL)
scriptBase = [0x908478]      ; base of the current town's code block (a GLOBAL)
opcode     = scriptBase[scriptIP]
scriptIP  += 1
if opcode > 0x35: error
jmp dispatch[opcode]         ; jump table at 0x54c724 (64 entries)
; each handler reads its operands (advancing scriptIP), does its work, then:
;   common exit 0x54ead4: if !stopFlag goto fetch  else return
```

Key consequences: `[C]`

1. **`scriptIP` and `scriptBase` are globals**, so a script's execution state survives between calls. The VM runs a *batch* of opcodes per call and **returns on a yield opcode**; the next frame's call (via `GMCodeInit_`/`GMCodeLoop_`) **resumes from the saved IP**. A guildmaster dialogue therefore plays out over many frames — "talking for a minute" — with the script suspended between lines while the player reads/advances.
2. `GMInitGM_` starts an interaction by setting `scriptBase = town code block`, the string base, and `scriptIP = 0`, then calling `GMExecuteCode_`. `[C]`
3. The interaction's "current character" is `gmCtxPC (0x908048)`, set by `GMInitGM_`/`GMCodeLoop_` — **mutable during the dialogue**, not pinned. `[C]`

## Opcode table

The 64-entry dispatch table is at `0x54c724`. Full listing with handler addresses and the primitive each calls: [analysis/data/gm-opcodes.md](analysis/data/gm-opcodes.md). The load-bearing ones (**corrected** from an earlier draft — op 3 is a *condition*, not "talk"):

| Opcode | Name | Operand len | Effect |
|---:|---|---|---|
| `0x01` | YIELD | 0 | stop this eval step (return; resume next frame) |
| `0x03`,`0x04` | **IF** (condition) | variable `[C]` | evaluate `GMEvalExpr_(a)`, compare to a second operand; sub-selector picks `==`/`!=`/`<`/`>` |
| `0x07` | GOTO | word | `scriptIP = word` (unconditional jump — dialogue flow) |
| `0x08`,`0x09` | RESPONSE | word | `GMResponseMsg_`: present a dialogue line / reply option; **operand = string index** `[C]` |
| `0x0B` | SETIDX | ≥2 (**wip**) | index ≤0x20; consumes more after a branch |
| `0x0C` | GIVE_ITEM_MERGE | 0 | `GiveItemToPC_` a stack into `gmCtxPC` |
| `0x0D` | GIVE_ITEM | word | `TakeItemFromPC_(gmCtxPC, item)` |
| **`0x0E`** | **GIVE_GOLD** | word | **`GivePCGold_(gmCtxPC, amount)` — the reward** |
| `0x0F` | TAKE_GOLD | word | `TakePCGold_(gmCtxPC, …)` (charge) |
| `0x11` | OP11 | byte+word | selector ≤7 then word |
| `0x19` | MESSAGE | word | `GMFindKey_`: display a dialogue line; operand = string index |
| `0x2A` | JOURNAL | word | `PCJournalEntry_` (quest/journal state) |
| `0x3E` | GIVE_TRAIT | wip | `GivePCTrait_` |

The **state-changing / reward set** is `0x0C–0x0F`, `0x2A`, `0x3E`. All target `gmCtxPC`. `[C]`

### VM semantics (corrected)

The script is **not** a linear line-reader; it is a small expression/condition VM: `[C]`

- **`GMEvalExpr_`** (VA `0x54bc1c`, despite the name) is the **operand/expression evaluator** — its own 31-way dispatch (`0x54bba0`) fetches a value that is a literal (2-byte word), a variable/quest-flag/PC-stat, or a constant. Most operand types consume a 2-byte word; a handful are 0-byte stateful reads; type `0x0A` is 4 bytes.
- **`IF` (op 3/4)** evaluates one `GMEvalExpr_` operand, then compares it (`==`/`!=`/`<`/`>`, chosen by a sub-selector) against a second operand, producing a branch decision.
- **`GOTO` (op 7)** and the conditions build the dialogue as a **graph**: pick a reply / check a quest flag → jump to the matching line block → run `RESPONSE`/`MESSAGE` (text) and, on a reward branch, the `GIVE_*`/`JOURNAL` opcodes.

So a reward path is: `IF quest-state` → `RESPONSE` reward lines → `GIVE_GOLD`/`GIVE_ITEM` → `JOURNAL` (update state). The reward opcodes are reached only by taking the right branch through this graph, over several frames — the non-atomic window.

**Open item — experience.** Town Hall lines say "50 experience"/"200 experience points", but `GMExecuteCode_` does not call the combat XP path `MonsterUpdate_` (whose only caller is `D6ProcessSystem_`). So guild XP is granted by one of the still-`wip` opcodes or a direct field write — not yet pinned. `[G]` A promising lead (owner's suggestion): quest XP may route through the party **divvy** mechanism (`UpdateDivvy_`/`DivvyItem_` exist) — i.e. XP/loot divided among party members vs. given to one vs. all getting full — and the split may even vary per quest. When hunting the XP opcode, check for a divvy/split call rather than a plain add-exp.

## GMDATA.PAK container format `[C]`

```
offset 0x000:  directory — pairs of (uint32 dataOffset, uint32 length); null pairs skipped.
               dir size = first dataOffset (0x308 here → 97 slots, ~64 used).
data:          each record is a CODE block or a STRINGS block.
```

- **CODE block** — raw bytecode for one town's dialogue; all main ones share the header prefix `03 00 00 00 00 00 01 00 07 …`.
- **STRINGS block** — `[uint32 count][count × uint32 offsets, ascending, block-relative][NUL-terminated latin-1 text]`. `scripts/dump-scripts.py --block N --strings` prints them.

In this GMDATA.PAK (HP Patch 1.00 payload): **21 town code blocks** (dir[3..21] region) pair 1:1 with **21 strings blocks** (dir[34..54]); plus a topic/keyword list (dir[0]) and 21 tiny `0x54`-byte aux blocks (dir[66..86]). `[C]`

`GMLoadCode_` loads a town's three blocks from the PAK into the GM context (`+0x60` code, `+0x64` strings, `+0x68` aux), indexing per-town tables at `0xABCDCC`/`0xABCECC`; `GMInitGM_` then points `scriptBase`/string-base at them. `[C]`

## Worked example — Town Hall (Sir Elgar), dir[2]

`python scripts/dump-scripts.py --pak GMDATA --block 2 --strings` dumps all 115 lines. The reward-relevant ones show the structure plainly: `[C]`

```
[ 2] 'Sir Elgar First Job Complete'          <- quest-state LABEL (not spoken)
[ 3] "Why yes, let's see how much I can pay you for these skulls..."
[ 4] "Here's 50 gold and 50 experience for 5 Skulls..."   <- reward line
[11] 'Sir Elgar Troll Job Complete'          <- label
[14] 'Someone else has already collected the 200 gold reward...'   <- quest-state branch (see note)
[15] "Here's your reward of 200 gold pieces..."
[16] "I'm awarding you 200 experience points..."
[17] 'Sir Elgar Second Job Complete'
```

So a reward is a **script path**: check the quest state → if the reward is available, speak the reward line(s) and run the give-gold/give-item/journal opcodes → update the quest state; otherwise speak an alternate line. The give-reward opcodes sit *in the middle* of this multi-line, multi-frame sequence. `[C/I]`

> Note on line `[14]`: this is a quest-state branch, but its exact condition is **general quest logic**, not necessarily an atomicity guard — e.g. the reward may be for killing a specific NPC and is refused if *this* character didn't complete it, or if another party member already claimed it. Do not over-read it as "anti-double-collect for the interruption bug." `[G]` The repeated-award bug itself is separately attested by the readme (Jathil scroll / Grue Morde) regardless of what `[14]` means.

## Why this is non-atomic (bytecode level)

The reward opcode (`0x0E` give-gold, etc.) executes only when the persistent `scriptIP` reaches it, part-way through the dialogue that plays over many frames. Between frames, without the input lock, the player can: `[C mechanism; I for the exact exploit paths]`

- **switch character** → `gmCtxPC` can be re-pointed, so the not-yet-run reward opcode affects the wrong PC;
- **abort/leave** before the quest-state-update opcode (a journal `0x2A` or similar) runs → the state stays "reward available" → **re-award next visit** (exactly the "repeatedly award experience and/or gold" the readme fixes);
- **re-trigger** the reply before state settles → run the reward path again.

This is precisely what Patch 1.00's input suppression prevents, and it confirms the corrected (non-atomic) conclusion in doc 14.

## Tools

- `scripts/dump-scripts.py`: text and bytecode of any script. `scripts/quest-graph.py` lists only the quest reads and writes.
- `deep6lib/gmscript.py`: the decoder behind both, with the length of every opcode for the town and the wild engine.
- [analysis/gm-script-vm/README.md](analysis/gm-script-vm/README.md): the full opcode reference.
- `python tests/quest_sim.py`: runs real scripts outside the game.
