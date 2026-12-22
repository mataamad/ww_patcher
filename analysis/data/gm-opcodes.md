# GM script opcode table (generated)

Recovered from `GMExecuteCode_` dispatch table at VA `0x54c724` (image deep6-hp-patch-1.00.exe).
`calls` lists the notable primitive(s) each handler invokes. Regenerate: see scripts/dump-analysis-artifacts.py notes.

> **See [`../gm-script-vm/README.md`](../gm-script-vm/README.md) for the full reversed VM model**
> (corrected operand lengths for all 54 main opcodes + 31 GMEvalExpr types, IF/GOTO semantics, the two
> quest-state arrays, the completion-vs-offer split). The per-opcode operand lengths — which this
> table lacks — are derived by `scripts/gm-opcode-lengths.py` and kept in `deep6lib/gmscript.py`.

| op | hex | handler VA | notable calls | meaning |
|---:|---|---|---|---|
| 0 | 0x00 | `0x54eab7` | - |  |
| 1 | 0x01 | `0x54c873` | - | YIELD (stop this eval step; resume next frame) |
| 2 | 0x02 | `0x54eab7` | - |  |
| 3 | 0x03 | `0x54c883` | GMEvalExpr_ | TALK (GMEvalExpr_, variable length, wip) |
| 4 | 0x04 | `0x54c883` | GMEvalExpr_ | TALK variant |
| 5 | 0x05 | `0x54eab7` | - |  |
| 6 | 0x06 | `0x54eab7` | - |  |
| 7 | 0x07 | `0x54c991` | - | GOTO scriptIP=word (jump) |
| 8 | 0x08 | `0x54c9a4` | GMResponseMsg_ | RESPONSE (GMResponseMsg_) |
| 9 | 0x09 | `0x54c9e6` | GMResponseMsg_ | RESPONSE |
| 10 | 0x0a | `0x54ca8f` | - |  |
| 11 | 0x0b | `0x54cb43` | GMEvalExpr_ | SETIDX word<=0x20 |
| 12 | 0x0c | `0x54cc09` | GiveItemToPC_ | GIVE_ITEM_MERGE word |
| 13 | 0x0d | `0x54cc5c` | TakeItemFromPC_ | GIVE_ITEM word -> gmCtxPC |
| 14 | 0x0e | `0x54cc9b` | GivePCGold_ | GIVE_GOLD word -> gmCtxPC  (REWARD) |
| 15 | 0x0f | `0x54ccda` | TakePCGold_ | TAKE_GOLD word (charge) |
| 16 | 0x10 | `0x54cd4a` | - |  |
| 17 | 0x11 | `0x54cd67` | - | byte(<=7)+word |
| 18 | 0x12 | `0x54cddb` | - |  |
| 19 | 0x13 | `0x54ce5e` | - |  |
| 20 | 0x14 | `0x54d020` | - |  |
| 21 | 0x15 | `0x54d0c6` | GMEvalExpr_ |  |
| 22 | 0x16 | `0x54cf33` | - |  |
| 23 | 0x17 | `0x54d3c9` | GMEvalExpr_ |  |
| 24 | 0x18 | `0x54d4e4` | GMEvalExpr_ |  |
| 25 | 0x19 | `0x54d612` | GMFindKey_, toupper_ | MESSAGE (GMFindKey_) |
| 26 | 0x1a | `0x54d72b` | - |  |
| 27 | 0x1b | `0x54d7f6` | - |  |
| 28 | 0x1c | `0x54d8eb` | - |  |
| 29 | 0x1d | `0x54ce52` | - |  |
| 30 | 0x1e | `0x54d909` | GMEvalExpr_ |  |
| 31 | 0x1f | `0x54eab7` | - |  |
| 32 | 0x20 | `0x54d9bc` | GMEvalExpr_ |  |
| 33 | 0x21 | `0x54d9bc` | GMEvalExpr_ |  |
| 34 | 0x22 | `0x54dab6` | GMPurgeMsgQueue_ | RELEASE_LOCK |
| 35 | 0x23 | `0x54dace` | GMEvalExpr_ |  |
| 36 | 0x24 | `0x54dc06` | GMEvalExpr_ |  |
| 37 | 0x25 | `0x54dc06` | GMEvalExpr_ |  |
| 38 | 0x26 | `0x54dd85` | - |  |
| 39 | 0x27 | `0x54dd94` | GMEvalExpr_ |  |
| 40 | 0x28 | `0x54de64` | GMEvalExpr_ |  |
| 41 | 0x29 | `0x54df2c` | GMEvalExpr_ |  |
| 42 | 0x2a | `0x54e4af` | PCJournalEntry_ | JOURNAL (PCJournalEntry_) |
| 43 | 0x2b | `0x54e503` | - |  |
| 44 | 0x2c | `0x54e516` | - |  |
| 45 | 0x2d | `0x54e568` | - |  |
| 46 | 0x2e | `0x54e5c2` | TakeQTYFromPC_ | HAVE_EQUIPPED (cond) |
| 47 | 0x2f | `0x54e612` | - |  |
| 48 | 0x30 | `0x54e636` | - |  |
| 49 | 0x31 | `0x54e715` | - |  |
| 50 | 0x32 | `0x54e7df` | - |  |
| 51 | 0x33 | `0x54e86a` | GMEvalExpr_ |  |
| 52 | 0x34 | `0x54e9c5` | GMEvalExpr_ |  |
| 53 | 0x35 | `0x54ea54` | - |  |
| 54 | 0x36 | `0x54c935` | - |  |
| 55 | 0x37 | `0x54c93c` | - |  |
| 56 | 0x38 | `0x54c943` | - |  |
| 57 | 0x39 | `0x54c94a` | - |  |
| 58 | 0x3a | `0x54d198` | - |  |
| 59 | 0x3b | `0x54d201` | - |  |
| 60 | 0x3c | `0x54d25c` | - |  |
| 61 | 0x3d | `0x54d28d` | - |  |
| 62 | 0x3e | `0x54d2be` | HasPCTrait_, GivePCTrait_ | GIVE_TRAIT |
| 63 | 0x3f | `0x54d2f3` | HasPCTrait_, TakePCTrait_ | HAS_TRAIT (cond) |
