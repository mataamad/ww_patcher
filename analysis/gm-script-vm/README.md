# The DEEP6 dialogue script VM — full reversed reference

Everything reversed about the guildmaster / NPC **dialogue bytecode virtual machine** while
tracking the late-game quest bugs ([../../20-late-game-quest-bugs.md](../../20-late-game-quest-bugs.md)).
This is a **reusable reference for any fix that touches guild/NPC dialogue, quests, journal state,
rewards, or role/class advancement** — not just the quest-order bugs. Two independent analyses
(this pass + a code-review agent) converged on the model below.

Confidence: `[C]` confirmed from disassembly, `[I]` inferred, `[G]` suspected.

## Tools that produce / use this model
- **`deep6lib/gmscript.py`** — the PAK container and both VMs' opcode tables. **`scripts/dump-scripts.py`** prints
  or dumps scripts with it (`--pak GMDATA --block N`); **`scripts/quest-graph.py`** lists quest reads and writes.
- **`scripts/gm-opcode-lengths.py`** — re-derives the operand-length tables below straight from the
  exe VM handlers, so they can be re-checked on any build.
- **`scripts/disasm.py refs`** — every use of an address or struct offset, in code and data. Used to prove the
  quest arrays are touched only by the VM.
- Raw handler disassemblies: `handlers/`.

## 1. Two front-ends, one design `[C]`

| System | Interpreter | Greeter | Loader | Data |
|---|---|---|---|---|
| Town guildmasters/shops | **`GMExecuteCode_`** `0x54c834`, dispatch `0x54c724` (54 ops) | `GMInitGM_` `0x54f480` | `GMLoadCode_` `0x54f1e4` | `GMDATA.PAK` (21 town code+strings blocks) |
| Wild-world NPCs | **`ExecuteCode_`** `0x4aa258`, dispatch `0x4aa100` (72 ops) | `NpcInitNPC_` `0x4ae07c` | `NPCLoadCode_` `0x4ad54c` | **`NPCDATA.PAK`** (203 NPC code+strings blocks) |

`ExecuteCode_` mirrors `GMExecuteCode_` and shares the persistent VM globals + the IF/GOTO/condition
grammar, but the two use **different dispatch tables and operand-length tables**: GM operand-eval is
`GMEvalExpr_` `0x54bc1c` (dispatch `0x54bba0`, 31 types); NPC operand-eval is `0x4a8af4` (dispatch
`0x4a8a60`, 37 types). This reference is the **town / `GMExecuteCode_`** side (where the quest
completion logic lives).

> **Correction (task 3b, see [../scripts-dump/](../scripts-dump/)):** wild-NPC dialogue lives in
> **`NPCDATA.PAK`** decoded by the *second* VM (`ExecuteCode_`), NOT in the `*.nvs` files. The 66 `*.nvs`
> files are **level/area data** — a `0xFFFFFD66` sentinel, entity counts, and float world-coordinates;
> they contain no dialogue bytecode and no text. `D6STRING.DAT` is the general string table (skills
> etc.), not the wild-dialogue container. `NPCDATA.PAK` blocks *do* carry the `03 00 00 …` preamble;
> they are decoded by `scripts/dump-scripts.py` (NPC VM).

### Persistent VM globals `[C]`
| Global | Meaning |
|---|---|
| `0x90803c` | **scriptIP** — instruction pointer into the current code block (persists across frames) |
| `0x908478` | **scriptBase** — base of the current town's code block |
| `0x908054` | **stringBase** — base of the current town's strings block (`RESPONSE`/`MESSAGE` index off it) |
| `0x908048` | **gmCtxPC** — the "current character" of the interaction (mutable mid-dialogue) |
| `0x90825c` | current RESPONSE-slot index (set by op 0x09) |

The VM runs a *batch* of opcodes per call and returns on a yield (op 0x01); the next frame resumes
from the saved scriptIP — so a conversation plays out over many frames.

## 2. Fetch / dispatch `[C]`

`GMExecuteCode_` head `0x54c834`: `op = scriptBase[scriptIP++]; if op>0x35 → error; jmp dispatch[op]`
where dispatch = **`0x54c724`** (54 entries, ops `0x00`–`0x35`). Each handler reads its operands
(advancing scriptIP) and exits to the common tail `0x54ead4` (which re-fetches unless a stop flag is
set).

### Main-opcode operand lengths `[C]` (bytes AFTER the opcode byte; `+GMT` = also embeds a GMEvalExpr operand → variable)
```
00:0  01:0(YIELD) 02:0  03:1+GMT(IF)  04:1+GMT(IFNOT)  05:0  06:0  07:2(GOTO,abs target)
08:2(RESPONSE word=stridx)  09:1(RESPONSE9 byte=slot<=0x10)  0a:3  0b:4+GMT(SETIDX)
0c:2(MERGE_ITEM) 0d:2(GIVE_ITEM) 0e:2(GIVE_GOLD) 0f:2(TAKE_GOLD) 10:4  11:3(OP11 reply-register)
12:4  13:6(SET PC-FLAG [idx,bit,val])  14:6  15:6+GMT  16:8  17:4+GMT  18:8+GMT  19:2(MESSAGE word=stridx)
1a:2  1b:6  1c:0  1d:0  1e:2+GMT  1f:0  20:4+GMT  21:4+GMT  22:0(RELEASE)  23:6+GMT(SET_JRNL)
24:8+GMT(JRNL +=)  25:8+GMT(JRNL -=)  26:0  27:4+GMT  28:6+GMT  29:2+GMT  2a:2(JOURNAL log, word=stridx)
2b:0(RWD commit)  2c:2  2d:2  2e:4(HAVE_EQUIPPED cond)  2f:2(SET_RWD word)  30:4  31:4  32:4
33:6+GMT  34:4+GMT  35:4
```

### The load-bearing opcodes `[C]`
- **IF `0x03` / IFNOT `0x04`.** Encoding: `op | a1(GMEvalExpr type byte) | a1-operand(per type) |
  sel(0/1/2/3 = `==` `!=` `<` `>`) | c(0 = inline signed word | 1 = a2 GMEvalExpr type byte + its operand)`.
  **Semantics: condition TRUE ⇒ `scriptIP += 3` (skip the *next* instruction, which is always a
  3-byte GOTO); FALSE ⇒ execute it.** IFNOT (op 4) negates. So the idiom `IF cond / GOTO A / GOTO B`
  means "if cond goto B, else goto A". This is what the decoder follows.
- **GOTO `0x07`** = `scriptIP = word` (absolute offset into the block).
- **RESPONSE `0x08`** = display `stringBase[word]` (a spoken/reply line). `0x09` takes a *byte* slot
  index (≤0x10), not a string.
- **SETIDX `0x0b`** = `op | index word(≤0x20) | value(same c-substructure as IF's RHS)`.
- **OP11 `0x11`** = `byte selector + word` — registers a reply/topic target (the word is a jump
  offset the VM goes to when that reply is chosen).
- **JOURNAL `0x2a`** = add a quest-log entry (operand = a string index; `PCJournalEntry_`).
- **Reward set** `0x0c`–`0x0f` (give/take item & gold, → `gmCtxPC`), `0x13` (set PC-flag bit),
  `0x23/24/25` (journal state set/add/sub), `0x2b/0x2f` (reward-amount commit), `0x3e` (give trait).

## 3. GMEvalExpr_ — the operand / condition evaluator `[C]`

`GMEvalExpr_` `0x54bc1c`, dispatch **`0x54bba0`** (31 types `0x00`–`0x1e`). An IF/SETIDX/etc. passes a
type byte; the handler reads that many operand bytes and returns a value.

### Operand lengths `[C]` (bytes consumed)
```
00:2 01:2 02:2 03:2 04:2 05:2 06:2 07:2 08:4 09:4 0a:4 0b:2 0c:2 0d:2 0e:0 0f:0
10:6 11:2 12:4 13:0 14:0 15:2 16:0 17:4 18:2 19:2 1a:2 1b:2 1c:4 1d:2 1e:2
```
> **Gotcha that broke the earlier model:** several handlers range-check their first word and call a
> *debug-assert* (`sprintf_ 0x5ab186` / `D6Err_ 0x438d40` / `D6Debug_ 0x59d1b0`) on a
> bad value, then read *more* operand words on the normal path. A "stop at first call" derivation
> under-counts (types `0x08 0x09 0x0a 0x10 0x1c 0x1d` especially). `gm-opcode-lengths.py` treats
> those three calls as no-ops — that is why type `0x09`=4 and `0x1c`=4, not 2.

### The load-bearing types `[C]`
| Type | Bytes | Meaning |
|---|---|---|
| `0x00` | 2 | script/reply variable (indexes `[0xabd0cc]`) |
| `0x09` | 4 | **`PCflag[idx].bit`** for `gmCtxPC` — per-PC quest bitfield read (see §4) |
| `0x0a` | 4 | world-flag byte `[(w1<<8)+w2 + 0x9692a0]` (global quest/item progress table) |
| `0x10` | 6 | PC-flag with an explicit PC selector |
| `0x1c` | 4 | **`journal[key]==val`** across the party — per-PC journal byte query (see §4) |
| `0x1e` | 2 | global story-flag bit `[0x5d2090] & (1<<N)` |

## 4. Quest state — two per-PC arrays `[C]`

PC record base `0x65f220`, stride `0x27f8`, 6-char party. Two quest arrays inside each record:

| Array | Abs base | PC-rel | Read by | Written by |
|---|---|---|---|---|
| **journal bytes** | `0x660f06` | `+0x1ce6` | GMEvalExpr `0x1c` (`journal[key]==val`) | ops `0x23`(set) `0x24`(+=) `0x25`(−=) — **all inside `GMExecuteCode_`** |
| **PC-flag bits** | `0x6610c8` | `+0x1ea8` | GMEvalExpr `0x09` (`PCflag[idx].bit`) | op `0x13` (set bit) |

Also: global story flags `0x5d2090` (GMEvalExpr `0x1e`); global world/item-progress table `0x9692a0`
(GMEvalExpr `0x0a`); per-PC guild rank byte `0x6619b4` (= PC+0x2794) and guild-special "obtained"
bitfield `0x6619e8` (both used by the shop-special system, §6).

**Proven with `disasm.py refs`:** the journal array `0x660f06` has exactly 9 code refs, *all*
inside the VM (`0x54c42d`–`0x54dd7a`); PC-relative `0x1ce6` has only 2, both in `LoadPCToNetPC_`
(save/net serialization). **No compiled guild/shop function touches quest state via either literal.**

## 5. Quest lifecycle — the WHOLE lifecycle is script-side `[C]` (corrected)

> **Correction (2026-07, see [../scripts-dump/notes/gm-journal-writes.md](../scripts-dump/notes/gm-journal-writes.md)).**
> The earlier "offer/accept is exe-side" conclusion below was an artifact of a **SET_JRNL misparse**.
> Op `0x23` is `0x23 | pcSel(word) | key(word) | c-sel | value` — the `−1/−2` the old scan reported
> were the **pcSel word** (−1=gmCtxPC, −2=whole party), *not* the value. With the correct decode the
> only journal-write values are **1/2/3**, and the accept writes are right there in the town scripts.

- **Completion** (detect return-with-item → speak reward → mark done) is the greeting bytecode.
  States: **1=accepted, 2=objective, 3=completed** (op `0x23` writes `:= 3` on turn-in, to `gmCtxPC` and the
  `party`). Miruth, Rogue guild, `dir[15]`: Talrik `0x2d`, Leprechaun `0x2e`, Talon's Fang `0x4b`. Sabastio,
  Wizard guild, `dir[19]`: Living Seed `0x33`, Aegis `0x34`, Mada Mabbig `0x47`.
- **The story-quest offer + accept ARE in the town scripts** — reached through the reply "Yes"
  branch of the reply-dispatch tree (so a purely static GOTO/OP11 walk doesn't seed them; a raw
  `op 0x23` scan does). Example, the Town Hall `dir[16]` (Duke Brinsly): `journal[0x45] := 1
  (party)` at `+0x37c` (Hydra) and `journal[0x46] := 1 (party)` at `+0x323` (Gineleng).
  `scripts/quest-graph.py --block 16` lists them.
  *(Corrected 2026-12-22: these two keys used to be called Talrik and Leprechaun here.)*

**The guild "Quest" button is a red herring:** `…GUILDReq_` → shared `Deep6GUILDSpecial_`
`0x4cf22c` → `CreateGuildSpecials_` `0x4d3980` drives the **shop special-ITEMS** table (§6), not story
quests.

## 6. Guild shop-special item table `0x5d9fec` (DGROUP, file `0x1bf3ec`) `[C]`

0x14-byte records, terminated by a zero record: `[+0x00 item id][+0x04 guild 0–4]
[+0x08 slot=-1 wildcard][+0x0c rank/order][+0x10 completion-bit → per-PC bitfield 0x6619e8]`.
`CreateGuildSpecials_` returns how many specials the PC can still get (guild match, rank ≥ required via
`0x6619b4`, not already obtained, doesn't already hold the item). Guild ids: 0=Warrior/SMIT,
1=Wizard/MAGE, 2=Priest/TEMPLE, 3=Rogue/PAWN, 4=Bushi/DOJO. Items are weapons/armor/spellbooks —
rank-gated *merchandise*.

## 7. The quest-order fix — no longer walled `[C]` (corrected)

The old "wall" (below) assumed the accept write lived in the exe behind a register-indexed pointer.
It does not: the `journal[key] := 1` accept writes are **in the town bytecode** (§5), reached via the
reply "Yes" branch. Both quest-order bugs turned out to be wrong journal keys in the scripts, fixed as a data
patch: [../quests/quest-order-fix.md](../quests/quest-order-fix.md).

*(Superseded premise, kept for history: both earlier analyses believed the offer decision lived in
the exe via a computed pointer no constant/displacement scan could surface — that followed from the
SET_JRNL misparse and is wrong.)*
