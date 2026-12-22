# The reply/topic dispatch — how a picked reply becomes the next scriptIP

The town scripts are structured as reply/topic handlers: the greeting registers buttons, the VM
yields, the player clicks one, and the VM resumes at that button's handler. Two registration paths
feed one consumer.

## 1. Top-level topics — OP11 (`0x11`)
Handler `0x54cd67`. Encoding `11 sel(byte ≤7) target(word)`. It stores the target into the reply
context: `word[ [0xabd0cc] + sel*2 + 0x6c ] = target` — an 8-slot table of scriptIP offsets. These
are the persistent topic buttons a guild always shows (e.g. town-13 registers sel0/sel4 → +0x429,
sel6 → +0x3ae at ip=0). The corpus walker already follows the OP11 word target.

## 2. Inline menus — RESPONSE9 (`0x09`)
Handler `0x54c9e6`. A **variable-length** opcode: `09 count(byte) …words…`, where the words are the
menu's button-label **string indices** and reply **target offsets** (e.g. the town-13 Talon offer at
`+0x36e`: label strings `0x5f/0x60/0x61` then targets `+0x37c`/`+0x337`, and `+0x37c` = the
`journal[0x45]:=1` accept). This is why the intro-cutscene/quest **accept** handlers sit right after a
RESPONSE9 and are reached by the reply UI setting scriptIP — not by fall-through or a GOTO.

## 3. The consumer — `GMCodeLoop_` (`0x54ef00`+)
Reads the reply context `[0xabd0cc]` (`g_gmQueueCur`), dispatches on the queue/reply action
(`jmp [ebx*4 + 0x54eedc]`), then **`mov [0x90803c], <target>; call GMExecuteCode_`** (`0x54c834`) — i.e.
it sets scriptIP to the picked button's target and resumes the VM there. So the whole conversation is
a trampoline: register buttons → yield → GMCodeLoop_ re-enters `GMExecuteCode_` at the chosen target.

## Effect on the corpus dump
`scripts/dump-scripts.py`'s walker now does a **validated reply-seed** pass (`reply_seed=True`): for
each reached RESPONSE9 it scans the menu's embedded target words and seeds any that **decode cleanly**
(`_decodes_clean` — ≥4 instrs ending at GOTO/YIELD/RELEASE/stop). Because a candidate is only seeded
if it decodes without error, this can never introduce a gap. Result: GMDATA reachable coverage
**73% → 80%**, and the reply-branch handlers (quest accepts, shop topics) now appear in the per-town
dumps instead of only in the raw-scan tools. (NPC scripts use REPLY `0x18`, whose word target the
walker already follows, so no separate menu-seed is needed there.)
