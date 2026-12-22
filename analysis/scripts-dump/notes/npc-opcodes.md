# NPC dialogue VM (ExecuteCode_) — opcode semantics

Reversed from the `ExecuteCode_` handlers (dispatch `0x4aa100`, 72 opcodes `0x00`–`0x47`); full
annotated handler disassembly in ../disasm/npc-vm.asm.txt, regenerable
via `python scripts/dump-vm-asm.py`. Confidence `[C]` confirmed / `[I]` inferred from handler logic.

The NPC VM shares the GM VM's control grammar — `0x01` YIELD, `0x03/0x04` IF/IFNOT, `0x07` GOTO,
`0x08` RESPONSE, `0x0b` SETIDX all keep their GM meaning — but adds a **wild-NPC keyword/reply
conversation system** on top (the Ultima-style "type a keyword" dialogue). Persistent state lives in
the reply-var block `[0x908040]` (call it `RV`) and per-entity state arrays keyed by `[0x908038]`
(entity index, stride `0x2a8`, bases `0x62837d/0x62837e/0x628418`).

## The conversation / reply system
| Op | Name | Bytes | Meaning |
|---|---|---|---|
| `0x18` | **REPLY** | 3 | `[C]` register a reply/topic branch: `type byte + word target`. The word is a **code offset** the VM jumps to when that reply is chosen (the walker follows it). Analogue of GM `OP11 0x11`. |
| `0x20` | **KEYWORD** | 2 | `[I]` match player-typed input against string `stringTable[word]` (loops char-by-char via `toupper`-style `0x5acaad`; handles `&`-delimited markup). The keyword-dialogue matcher. |
| `0x21` | **ADD_REPLY** | 2 | `[C]` push a reply option into `RV[+0x2ec]` (0x12-byte records), incrementing the count `RV[+0x2e8]`; caps at 16. |
| `0x24` | **CLEAR_REPLIES** | 0 | `[C]` reset the reply list: `RV[+0x2e8] = 0`. Pairs with `0x21`. |
| `0x14` | **CONV_INIT** | 0 | `[I]` begin/refresh conversation: `RV[+0x65] = gmCtxPC`, clears per-entity bit `0x20` at `0x62837d`, zeroes `0x628418`, calls entity-state helper `0x4a85a8`. |

## Per-entity / per-conversation state
| Op | Name | Bytes | Meaning |
|---|---|---|---|
| `0x28` | **SET_EBIT** | 2 | `[C]` set (`\|=4`) or clear (`&=~4`) bit 2 of the current entity's state byte `0x62837e[idx*0x2a8]`, per operand `!=0`. The single most common NPC opcode (~2200×). |
| `0x26` | **ENTITY_ACT** | 2 | `[I]` set NPC mode/animation via `SetNPCMode_ 0x4a85a8(entityIdx, word)` — the same helper `CONV_INIT` uses. |
| `0x3a` | **SET_V66** | 2 | `[I]` `RV[+0x66] = (byte)word` — a per-conversation parameter. |
| `0x47` | **SET_GBIT** | 4 | `[I]` set/clear bit `n` (`n` in 0..0x1f) of a global flag dword via `[0x908030]`, per the second word. Global story/quest flag write. |
| `0x1b` | **REG2** | 6 | `[I]` register a 2-word entry at a slot `<0x10` (range-checked) into `RV`. |

## +T (embedded value/operand) opcodes — structure note
`IF/IFNOT`, `SETIDX`, and several state opcodes end in the shared **value substructure**:
`c-selector(1)` then `inline signed word(2)` if `c==0`, or `operand-type byte + its operand` if
`c==1` (operand length from the NPC operand table, `0x4a8a60`). The exe length-derivation folds the
value bytes into the opcode's "fixed" length, so the true prefix-before-value is shorter:
- `0x43` = `op | word(2) | value-sub` (fixed prefix 2, not the derived 4) — journal/flag write. `[C]`
- `0x1c` = `op | pcSel(word, -1⇒gmCtxPC) | key(word) | value-sub` (fixed prefix 4, not 8) — per-PC
  journal/flag write with an explicit PC selector. `[C]`

`dump-scripts.py` models these; the other `+T` opcodes (`0x1e 0x1f 0x2d 0x2f 0x30 0x37 0x38 0x39
0x44`) still use the raw derived length and may need the same prefix correction — see the residual
gaps below.

## Full opcode census (all 72; low range mirrors the GM VM)
Reversed from the handlers; the engine helpers each opcode calls were then identified by name from the
Ghidra corpus (`analysis/decompiled/auto/` + `analysis/auto-corpus-INDEX.tsv`; the GOG build's VAs align
with hp-patch). **The NPC VM is largely a front-end that emits `ProcMsg*` messages** — the game has a
150-entry `ProcMsg*` message-handler family, and most NPC opcodes just marshal operands into one.
Confidence `[C]` clear / `[I]` inferred / `[G]` guess. "RV" = reply-var block `[0x908040]`; "ent" =
per-entity state keyed by `[0x908038]` stride `0x2a8` (bases `0x62837c/d/e`, `0x628418`). A **per-party
NPC-register bit array lives at `0x651f98`** (written via `NetMsg_NPCREGS_` 0x43058c) — distinct from
the journal bytes `0x660f06` and the PC-flag bits `0x6610c8`.

| op | name | semantics | helper | conf |
|---|---|---|---|---|
| 0x00,0x02,0x05,0x06 | BAD | shared error/stop handler (0x00 also = end-of-branch / padding) | | C |
| 0x09 | RESP_SLOT | set current response slot `[0x90825c]` = byte (≤0x10) | | C |
| 0x0a | SET_G6618 | write a word into global table `0x906618` | | G |
| 0x0c | GIVE_ITEM | give item (word) to gmCtxPC | NetMsg_GIVEITEMTOPC_ | C |
| 0x0f | PC_GOLD | adjust PC gold / NPC inventory | NetMsg_PCGOLD_ + NetMsg_NPCINV_ | C |
| 0x10 | NOP | reads two words, no effect | | C |
| 0x14 | CONV_INIT | begin conversation: RV[+0x65]=gmCtxPC, clear ent bit | SetNPCMode_ | I |
| 0x15 / 0x22 | SET_V64 | RV[+0x64] := 1 (0x15) / 2 (0x22) | SetNPCMode_ | I |
| 0x16 | NOP | maps to the dispatch tail (no operand) | | I |
| 0x18 | REPLY | register reply/topic: type + word **code target** | | C |
| 0x1b | REG2 | register a 2-word entry at RV slot <0x10 | | I |
| 0x1c | PCJRNL_WR | journal write with PC selector: pcSel\|key\|value-sub | | C |
| 0x1a,0x1d,0x23,0x35,0x40,0x41 | NPC_REGS | set/clear a per-party NPC-register bit (index ≤0x20) in `0x651f98`; variants read 1–4 words | NetMsg_NPCREGS_ | C |
| 0x20 | KEYWORD | match typed input vs keyword-string[word] | | I |
| 0x21 / 0x24 | ADD_REPLY / CLEAR_REPLIES | push / reset the reply list (RV[+0x2ec], count RV[+0x2e8]) | | C |
| 0x25 | NPC_MOVE | set NPC destination / nav (clear ent bit 0x40, write ent[+0x62842c/430/434]) | GetNavPntIdx_ | I |
| 0x26 | ENTITY_ACT | set NPC mode/animation `(entIdx, word)` | SetNPCMode_ | I |
| 0x27 | ENT_SETB | set ent bit 0x20 @ `0x62837d` | | C |
| 0x28 | SET_EBIT | set/clear ent bit 0x04 @ `0x62837e` per operand (most common op) | | C |
| 0x29 | CLR_TGT | RV[+0x65]=0xff, ent[+0x628460]=-1, ent[+0x62845c]=0 (clear speaker/target) | | I |
| 0x2a | NPC_CASTFX | NPC spell/anim FX using an item/spell name | SetNPCMode_ + ItemSpell_ + OpSpell_ | I |
| 0x2b | NPC_GAG | NPC "gag"/mode check, set ent[+0x62845c]=1 | SetNPCMode_ + OpFight_ | I |
| 0x2c | NPC_FINDTGT | read two words, locate an NPC target | NPCFindMavinTarget_ | C |
| 0x2d | SET_IDXV | index-byte(≤0x20) + value-substructure | | I |
| 0x2f / 0x30 | ADD_V24 | add a value-substructure result into RV[+0x24] (accumulator) | | I |
| 0x31 | GIVE_ITEM2 | give item from NPC inventory (clears RV slot fields first) | NetMsg_GIVEITEMTOPC_ + NetMsg_NPCINV_ | I |
| 0x32 | ENT_SETB | set ent bit 0x08 @ `0x62837e` | | C |
| 0x33 | KILLMSGQ | flush the NPC message queue | NetMsg_NPCKILLMSGQ_ | C |
| 0x34 | DMG_MONS | damage a monster | MonsterSuicide_ | C |
| 0x3a | SET_V66 | RV[+0x66] := byte | | I |
| 0x3b | NPC_TRADE | open/drive an NPC trade | NetMsg_NPCTRADE_ | C |
| 0x3c | CLR_V9C | read two words, clear RV[+0x9c] | | I |
| 0x3d / 0x3e | SET_VE8 / SET_VEC | RV[+0xe8] / RV[+0xec] := word | | I |
| 0x3f | CHK_PCLIST | is gmCtxPC in the RV PC-list (count RV[+0xf4], entries RV[+0xf8])? party gate | | I |
| 0x42 | TAKE_ITEM | take an item from the PC | PCHaveItem_ + NetMsg_TAKEITEMFROMPC_ | C |
| 0x43 | JRNL_WR | journal write: key + value-sub | | C |
| 0x45 | ENT_SETB | set ent bit 0x04 @ `0x62837c` | | C |
| 0x46 | PC_GOLD2 | adjust PC gold / NPC inventory (branchy) | NetMsg_PCGOLD_ + NetMsg_NPCINV_ | I |
| 0x47 | SET_GBIT | set/clear global bit n of a dword via `0x908030` | | I |
| 0x0d,0x0e,0x11–0x13,0x17,0x19,0x1e,0x1f,0x2e,0x36–0x39,0x44 | (unused) | never appear in the corpus | | – |

So the wild-NPC VM does: the keyword-reply UI (RESPONSE/REPLY/KEYWORD/ADD_REPLY/CLEAR_REPLIES), NPC
animation/mode + movement (`SetNPCMode_`/`GetNavPntIdx_`), inventory & economy
(give/take item, gold), combat (`MonsterSuicide_`), trade, and three flavours of persistent flag/state:
per-entity status bits (`ENT_*`), per-party NPC registers (`NPC_REGS` @ 0x651f98), and the per-PC
journal (`0x1c`/`0x43`). The only remaining unknowns are `0x0a` (writes global `0x906618`) and the
exact bit meanings of the `ENT_*`/`NPC_REGS` flags.

## Code ↔ strings pairing (from `NPCLoadCode_` 0x4ad54c)
`NPCLoadCode_` reads the NPC id `edi = [entity+0x1c]` and indexes **three parallel id-tables**
(stride 8): `0x906664` → the **code** block (→ scriptBase `0x908478`), `0x906b64` → the **RESPONSE
strings** block (→ stringBase `0x908054`), `0x907064` → the **KEYWORD strings** block (→ `0x908050`,
read by op `0x20`). `0x4fb13c(key)` resolves each to a PAK block pointer.

In dir-index terms that resolves to fixed offsets, verified against the corpus:
- **RESPONSE strings block dir = code block dir + 160** (RESPONSE indices in range for 127/128 blocks
  with RESPONSEs — the one miss is dir[53]'s own decode desync, not a pairing error).
- **KEYWORD strings block dir = code block dir + 320** (keyword indices in range for 78/78 blocks
  that use `0x20`; e.g. dir[2] → kw dir[322] = `Hail / Goodbye / Gael Serran / Village / …`).

`dump-scripts.py` uses these offsets (`str_off=160`, `str2_off=320`), so RESPONSE lines and typed
keywords both resolve. The earlier ordinal heuristic was right only ~half the time (it mispaired
dir[2] to a 3-line block whose greet coincidentally read sensibly).

## Length corrections that closed the gaps (13 → 2)
The gaps were downstream desyncs from a few mis-lengthed opcodes upstream. Traced by finding the
sequential predecessor of each failing IF, then verified by a corpus-wide gap-minimization sweep:

- **`0x09` = fixed 2 (len 3), not the derived 5.** The exe length-derivation over-counts the
  RESPONSE-slot opcode (the *same* over-count it makes for GM `0x09`); len 3 decodes all 46 sites
  cleanly and removed 9 of the 13 gaps.
- **`0x2d` +T prefix = 1, not 2** — `op | index-byte(≤0x20) | value-substructure`.
- (from the earlier pass) **`0x1c` prefix = 4** (was 8), **`0x43` prefix = 2** (was 4).

After these, **201/203 NPC blocks decode with zero genuine gaps.** The 2 remaining:
- `dir[0]` — the ~10 KB **topic/index block**, not a dialogue script (decoding it as bytecode
  naturally hits a non-opcode). Expected.
- `dir[136] +0x128` — one SETIDX reached via a reply-jump target that lands on a data byte
  (selector `c=12`). A lone edge; likely that block's reply table points somewhere we mis-model.
