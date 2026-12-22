# GM journal writes (op 0x23/0x24/0x25) — confirmed layout + a quest-bug correction

> **2026-12-22:** the "town 13 (Rogue/Miruth)" example below is really Duke Brinsly's Town Hall (dir[16]; 0x45 Hydra,
> 0x46 Gineleng). Miruth is dir[15]. See [../../quests/quest-order-fix.md](../../quests/quest-order-fix.md).

## Instruction layout `[C]` (from `GMExecuteCode_` handler 0x54dace; 0x24/0x25 share handler 0x54dc06)
```
0x23 | pcSel : word | key : word (<0x100) | c-sel : byte | value : (c==0 ? inline word : GMEvalExpr operand)
```
- **pcSel** — `-1` = `gmCtxPC` (the PC in the interaction), `-2` = **whole party** (loops the party
  count at `0x6b72b8`), else a specific PC index (checked `<6`).
- **key** — the journal byte index; the write is `PCjournal[pc*0x27f8 + key + 0x660f06] = (byte)value`.
- **value** — the value-substructure (same `c`-selector grammar as IF's RHS): usually a small inline
  state, occasionally a computed GMEvalExpr expression.

Minimum length (inline value) = **8 bytes**, so this is a `+T` opcode with a **4-byte prefix**
(pcSel + key). The earlier fixed length (7) truncated by one and silently desynced the decode after
every journal write; `dump-scripts.py` now models it correctly (GMDATA coverage 70→73%).

## The values are small positive states — NOT −1/−2
Across GMDATA the only journal-write values are **1, 2, 3**. The `-1/-2` an earlier model reported
were the **pcSel word** read as the value (`23 ff ff …` = pcSel −1). Corrected:
- `:= 1` — quest **accepted / active**
- `:= 2` — objective reached
- `:= 3` — completed / turned in

## Quest offer + accept ARE in the town scripts (corrects doc 20 / gm-script-vm §5)
The prior conclusion — *"the story-quest offer+accept is NOT in any script; no opcode writes
journal[0x45/0x46/0x47] to a positive/active value, so the exe must activate via a computed pointer"* —
was **entirely an artifact of the SET_JRNL misparse**. With the correct decode, town 13 (Rogue/Miruth)
contains, reached via the reply "Yes" branch:
```
+0x37c  journal[0x45] := 1 (party)   ; Talon's Fang / Talrik — ACCEPT
        RESPONSE "Oh, what a brave champion you are! … the Hydra is protected by dark magic…"
+0x323  journal[0x46] := 1 (party)   ; Leprechaun — ACCEPT
        RESPONSE "Very well… track him down… Good luck!"
```
and the completion writes `journal[0x45/0x46] := 3` (reachable in the greeting). So the **entire quest
lifecycle (accept=1 / objective=2 / complete=3) is script-side in GMDATA** — which means the late-game
quest-order bugs are very likely fixable with a **GMDATA data patch**, not the runtime write-breakpoint
the old plan required. Worth re-opening [../../quests/](../../quests/) / doc 20 with this.

> Decoder note: these accept-handlers are entered through the reply-dispatch (picking "Yes"), not a
> static GOTO/OP11, so the recursive walker doesn't seed them (they show as "data-tail"); `scripts/
> quest-graph.py --block N` (raw scan) surfaces every journal write.
> Seeding the reply-word/topic table is a future dumper improvement that would fold them into coverage.
