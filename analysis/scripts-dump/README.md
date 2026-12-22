# Dialogue scripts

[`scripts/dump-scripts.py`](../../scripts/dump-scripts.py) turns **every** dialogue script in the game into readable text. The
output is not in this repo. Make it from your own game files with:

```
python scripts/dump-scripts.py --dump --out analysis/scripts-dump   # writes gmdata/ npcdata/ + index
python scripts/dump-scripts.py --measure                            # coverage + opcode stats
python scripts/dump-scripts.py --pak GMDATA --block 22              # one block to stdout
```

- `INDEX.md` — one row per script (file, dir index, paired strings, coverage %, greet).
- `index.json` — same, machine-readable.
- `gmdata/dirNNN.txt`, `npcdata/dirNNN.txt` — the per-block annotated disassembly.
- `disasm/gm-vm.asm.txt`, `disasm/npc-vm.asm.txt` —
  per-opcode **annotated interpreter** disassembly (both VMs), via `scripts/dump-vm-asm.py`.
- Notes: [vm-comparison.md](notes/vm-comparison.md) (dispatch + length tables),
  [npc-opcodes.md](notes/npc-opcodes.md) (NPC opcode semantics + pairing),
  [gm-journal-writes.md](notes/gm-journal-writes.md) (SET_JRNL layout + the quest-accept correction),
  [reply-dispatch.md](notes/reply-dispatch.md) (how a picked reply becomes the next scriptIP),
  [container-census.md](notes/container-census.md) (proof these are the only two script files).

## Headline finding: there are TWO dialogue VMs, not one

The project model had only the town/guild VM (`GMExecuteCode_`) documented, and believed wild-NPC
dialogue lived in the `*.nvs` files. Dumping the whole corpus disproved both:

| Container | Loader | VM interpreter | Opcodes | Operand-eval | Content |
|---|---|---|---|---|---|
| **GMDATA.PAK** | `GMLoadCode_` 0x54f1e4 | `GMExecuteCode_` 0x54c834, dispatch **0x54c724** | 0x00–0x35 (54) | `GMEvalExpr_` 0x54bc1c, dispatch **0x54bba0** (types 0x00–0x1e) | 21 town guild/shop scripts |
| **NPCDATA.PAK** | `NPCLoadCode_` 0x4ad54c | `ExecuteCode_` 0x4aa258, dispatch **0x4aa100** | 0x00–0x47 (**72**) | eval 0x4a8af4, dispatch **0x4a8a60** (types 0x00–0x24, **37**) | 203 wild-world NPC scripts |
| `*.nvs` (66 files) | field/town build (~0x4f946a) | — (not bytecode) | — | — | **level/area data** (0xFFFFFD66 sentinel + entity counts + float world-coords). No text, no bytecode. |

Proof: the literal `"NPCDATA.PAK"` is referenced only from inside `NPCLoadCode_`
(VAs 0x4ad558/0x4aea89/0x4aec6b); `"GMDATA.PAK"` only from inside `GMLoadCode_`
(0x54f1f0/0x54f7bd/0x54f99a). `ExecuteCode_`'s fetch (`cmp ecx,0x47; ja err; jmp [ecx*4+0x4aa100]`)
and its operand evaluator (`cmp eax,0x24; ja err; jmp [eax*4+0x4a8a60]`) are strictly larger dispatch
tables than the GM VM's. See [notes/vm-comparison.md](notes/vm-comparison.md).

The two VMs share the **container format** (a `{off,len}` directory; code and strings blocks) and the
**IF / GOTO / condition grammar** (`ExecuteCode_` mirrors `GMExecuteCode_`) — which is why NPCDATA blocks
carry the same `03 00 00 00 00 00 01 00 07 …` preamble as town scripts and *looked* GM-decodable.
But the opcode→handler map and the operand-length tables differ, so decoding NPCDATA with the GM
tables desyncs almost immediately (6.7% coverage). With the correct NPC tables it jumps to ~66%.

## Coverage (current)

| PAK | code blocks | blocks w/ no genuine gap | reachable byte coverage | genuine gaps | data-tail hits |
|---|---|---|---|---|---|
| GMDATA.PAK | 43 (21 towns + topic list + 21 per-town data blobs) | 42 / 43 | 80.0% | 1 | 147 |
| NPCDATA.PAK | 203 (+ 1 topic/index block dir[0]) | 201 / 203 | 71.0% | 2 | 236 |

**Why "so many blocks have errors" is misleading.** A recursive-descent decoder can't know where code
ends and a block's trailing **data / reply-jump tables** begin, so it eventually walks off into that
data and errors. Those hits (`op > max_opcode`) are the **code↔data boundary**, not decode failures —
they are counted as `tail` and suppressed from the listings. The number that matters is **genuine
gaps** (an in-range opcode we can't length): just **2** in each PAK. Of NPCDATA's 2, one is `dir[0]`
(the topic/index block, not a script) and one is a lone jump-landing in `dir[136]` — see
[notes/npc-opcodes.md](notes/npc-opcodes.md).

Coverage rose from the first pass (GM 62→**80**%, NPC 6.7→71%) via: the correct per-container VM; the
two GMEvalExpr length fixes; following **REPLY/OP11 reply-jump targets** as real control flow; correcting
the `+T` value-substructure for NPC `0x1c`/`0x43`/`0x2d`; fixing NPC `0x09`'s over-counted length
(5→2), which alone closed 9 gaps; and a **validated reply-seed** that folds RESPONSE9 inline-menu
handlers (quest accepts, shop topics) into coverage without adding gaps (GM 73→80%; see
[notes/reply-dispatch.md](notes/reply-dispatch.md)). Spot-checks confirm quality: Gareth's-Dream
(`gmdata/dir022.txt`) decodes 100% clean as the exact monologue; NPC scripts resolve both their
RESPONSE lines and their typed **keyword** menus (`Hail`, `Gael Serran`, `Village`, …).

## What still isn't fully understood ("work from there")

The VMs' opcode **sets** are now fully enumerated with exe-derived lengths. The residual gaps:

1. **13 downstream desyncs in ~10 NPC blocks.** Not new opcodes — a rare upstream `+T` opcode whose
   value-substructure prefix isn't verified yet (`0x1c`/`0x43` are done; `0x1e 0x1f 0x2d 0x2f 0x30
   0x37 0x38 0x39 0x44` still use the raw derived length) shifts alignment, so a later byte mis-reads
   as an IF. Fix = verify those prefixes against their handlers, per block. See
   [notes/npc-opcodes.md](notes/npc-opcodes.md).
2. **NPC opcode semantics — done.** All 72 opcodes are characterized in a full census
   ([notes/npc-opcodes.md](notes/npc-opcodes.md)) and named in the dumper: the keyword-reply UI
   (REPLY/KEYWORD/ADD_REPLY/CLEAR_REPLIES), per-entity status bits (`ENT_*`/SET_EBIT), a per-party
   NPC-flag array `0x651f98` (`NPCFLAG`), per-conversation RV setters (`SET_V*`), journal writes, and
   item/entity engine-helper calls. Remaining `[G]` items are a handful of helper subs whose exact
   effect (give/remove item, spawn, portrait, move) needs those subs read — neutral `CALL_xxxx`/`ENT_nn`
   names flag them honestly rather than guessing.
3. ~~**NPCDATA code↔strings pairing.**~~ **Done.** From `NPCLoadCode_` (0x4ad54c): strings dir =
   code dir **+ 160** (RESPONSE) and code dir **+ 320** (KEYWORD). Validated on the corpus (127/128
   and 78/78) and wired into the dumper — RESPONSE lines and typed keywords (`Hail`, `Gael Serran`,
   `Village`, …) now both resolve. See [notes/npc-opcodes.md](notes/npc-opcodes.md).
4. **GM SET_JRNL family exact fields.** The exe makes `0x23/0x24/0x25` longer than the earlier
   `23 val key` (5-byte) model assumed (derivation says 6+operand). Decoding is length-consistent
   (`journal[key] := -1` turn-in writes show a uniform `ff ff <key> 00 02` shape), but which bytes
   are key vs value vs expression wants confirming against the handler.
5. **The 21 tiny GMDATA blocks** `dir[66..86]` (0x54 bytes each, one per town) are **not bytecode** —
   they are small per-town data records (`0a … 06 4a … 06 4b …`), likely the guild shop-special /
   inventory tables. Flagged as ~6% "coverage" in the index; they should be parsed as data, not code.

## Opcode length tables (exe-derived)

Both tables come from `scripts/gm-opcode-lengths.py` (GM) generalized to the NPC dispatch/operand
addresses; see [notes/vm-comparison.md](notes/vm-comparison.md) for the raw dumps. They
live in `deep6lib/gmscript.py`, the one decoder every script tool uses.
