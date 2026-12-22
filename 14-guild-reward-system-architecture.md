# Guild / shop / reward system architecture

A static-analysis reconstruction of how the guild, shop, quest, reward, and Role-Ascension machinery actually fits together, done to answer one question without a debugger: **when the input lock is removed (Candidate A), can an early click corrupt a reward?**

Short answer, defended below (and **corrected** from an earlier draft of this doc): **the reward is NOT atomic.** Rewards are delivered by a resumable bytecode script whose reward action is an opcode embedded partway through a multi-frame guildmaster dialogue; interrupting it — switching character, aborting, or re-triggering — can misdirect, skip, or repeat the reward. This matches the Patch 1.00 readme ("repeatedly award experience and/or gold"; clicks could "abort quest completion acknowledgment") and the owner's memory of character-switch exploits. So Candidate A is the retail-input/diagnostic fallback, and a *targeted* protection of the reward script is the real fix. The corrected analysis is in "Atomicity analysis" below; the script-language and data format are reversed in [15-gm-script-engine-and-gmdata-format.md](15-gm-script-engine-and-gmdata-format.md).

Confidence tags as elsewhere: `[C]` confirmed by disassembly, `[I]` inferred from recovered symbol names, `[G]` guess/open. Evidence is in `analysis/disassembly/*.asm.txt` and regenerable via `scripts/dump-analysis-artifacts.py` and `scripts/disasm.py` (`xref`, `calls`).

> **Names corrected 2026-12-22** (they were shifted by one symbol). The disassembly facts stand, but every `[I]` conclusion
> here was drawn from a wrong function name and has not been re-examined.

## The big picture

Every town service (bank, smith/mage/dojo/pawn/temple guilds, tavern, shipyard) is a **self-contained modal frame loop** — a `while (!exit) { … DrawMain_(); }` that runs one frame per iteration and falls through to `return` when Exit is pressed. `[C: each handler has back-edges spanning its body]` Using the smith guild as the canonical example, the order *within one iteration* is (addresses from `Deep6BuySellGuild_`):

```
   ┌─ one iteration of the modal loop (Deep6BuySellGuild_, Deep6SMITGUILD_, …) ───────────┐
   │  Set<X>Buttons_ → GMReplyReq_        recompute the reply band                 │
   │        │                                 (g_replyBandBase / g_replyBandSpan)      │
   │        ▼                                                                          │
   │  GMUpdate_ → GMCodeLoop_ → GMExecuteCode_    ◄ DRAIN QUEUE + GRANT REWARD  @0x4cd0e0  │  *** atomic ***
   │        │                                   (runs any pending reply script NOW)    │
   │        ▼                                                                          │
   │  ProcessKeyboardIO_ ;  CheckBlockInput_(request)  ◄ THE INPUT GATE            @0x4cd0ff    │  0=accept, ≠0=discard
   │        │                                   (Candidate A ⇒ always 0)                │
   │        ▼                                                                          │
   │  GMProcessReply_ / buy / sell        accepted click → ENQUEUE a GM action,   │
   │        │                                   or perform a trade                     │
   │        ▼                                                                          │
   │  PoolPCGold_(activePC, -1)           re-pool party gold onto the active PC   │
   │        ▼                                                                          │
   │  DrawMain_()                             render this frame                       │
   │        └── back-edge to top, unless Exit set ⇒ fall through to return ───────────┘
```

The key ordering fact, confirmed by address: **the GM queue is drained (and any pending reward script run) at `GMUpdate_ @0x4cd0e0`, *before* the input gate and input handling at `@0x4cd0ff`.** So a reward queued by a click on one iteration is granted at the top of the *next* iteration, before that iteration's input (including a possible Exit) is even sampled. `[C]`

Two subsystems do the real work: a **GM action queue** and a **GM script engine**. Rewards are data-driven scripts, not hardcoded per guild.

## Component 1 — Gold is inventory, and it is always synchronous

Gold is not an integer field; it is stored as **inventory items of type `0x32` (50)**. Each PC has 56 inventory slots of 0x56 (86) bytes; a slot's item-type word is at `+0x298` and its quantity dword at `+0x29e`; the PC's running gold total is cached at `+0x108`. (See `analysis/disassembly/gold-*.asm.txt`.) The primitives are:

| Symbol | Real meaning | [C] |
|---|---|---|
| `GivePCGold_` | PC **receives** gold — merges a gold item stack in (`GiveItemToPC_`) | C |
| `RemoveAllPCGold_` | PC **surrenders** gold — zeroes its gold slots and total | C |
| `TakePCGold_` | deduct a specific amount (payment); scans the 56 slots | C |
| `RemovePCGold_` | low-level slot/total decrement helper | C |
| `PoolPCGold_(pc, -1)` | **pool ALL party gold onto `pc`** — surrender from every PC, sum, then that PC receives the total | C |

`RemoveAllPCGold_` (the only gold-*adding-to-pool* path) is called by nothing except `PoolPCGold_`. That is why every request handler calls `PoolPCGold_`: on entering/refreshing a shop it **pools the party's gold onto the active character** so purchases and rewards act on one balance. **All of these are synchronous, in-memory array edits that complete within one call** — there is no multi-frame gold transaction to interrupt. `[C]`

## Component 2 — The GM action queue

`GMProcessButton_(pc, msgId)` (called from 89 sites) does **not** play speech. It **appends a record to a queue** at `g_gmActionQueue` (`0x00ABD0D0`): count at `+0x160` (max 16), fixed-size 14-byte records at `+0x164`, fields `{pc, type=6 (talk), msgId, …}`, then returns. `[C]` `GMOpReply_` appends to the **same** queue with `type=3` (reply button). So guild handlers *enqueue* "say this line" and "offer this reply" actions; nothing blocks.

`GMUpdate_` snapshots a few GM context globals and calls `GMCodeLoop_`, the **per-frame queue processor** (`analysis/disassembly/gmqueue-GMCodeLoop.asm.txt`). `GMCodeLoop_`:

1. walks the queue records in order (`ebp` = index, stride 14); `[C]`
2. dispatches each by its `type` word through a jump table (`jmp [ebx*4 + 0x54eedc]`); `[C]`
3. for reply/script record types, calls **`GMExecuteCode_`** (the script engine); `[C]`
4. when a record is consumed, **compacts the queue** by shifting later records down (`movsd×3 + movsw` = 14 bytes) and decrementing the count. `[C]`

So the queue is drained a bit each frame while you are in the guild.

## Component 3 — The GM script engine (`GMExecuteCode_`) is the reward engine

`GMExecuteCode_` (VA `0x0054C834`, **8904 bytes**, internal loops, 127 distinct callees) is a guildmaster-script bytecode interpreter. Its callee set **is** the reward/effect vocabulary: `[C]`

- gold: `GivePCGold_` (give reward), `TakePCGold_` (charge);
- items: `TakeItemFromPC_`, `PCHaveItem_`, `PCHaveQTY_`, `GiveItemToPC_`, `RemoveAllRestrictedItems_`;
- character: `ForgetSpell_`, `GivePCTrait_`, `CurrentPCLevel_`, `XSkillLevel_`, `GetPCRoleTrait_`;
- journal/dialogue: `PCJournalEntry_`, `GMFindKey_`, `GMResponseMsg_`, `GMTalkFromPC_`, `GMPurgeMsgQueue_`.

It is invoked once per relevant queue record from `GMCodeLoop_`, and the trivial `GMCodeInit_` (16 bytes) also just calls it once — i.e. **`GMExecuteCode_` contains its own loop over the script and runs it to completion in a single call.** `[C for the call structure; I that it is run-to-completion]` Rewards therefore live in the guildmaster **script data** (Speech/lexicon/GM data), not in the C handlers. That is why `MonsterUpdate_` has a single caller in *combat* (`D6ProcessSystem_`) and none in the guild code: guild rewards are gold/items/spells/traits/level granted by the script, and XP is a separate combat path. `[C]`

## Component 4 — Quest turn-in

`Deep6GUILDSpecial_` is the **shared** quest turn-in for all five guilds (called by `Deep6SMITGUILD_`, `Deep6TEMPLEGUILD_`, `Deep6MAGEGUILD_`, `Deep6DOJOGUILD_`, `Deep6PAWNGUILD_`). `[C]` It asks `CreateGuildSpecials_` whether the current PC holds a qualifying "guild special" (a wanted quest item — `ConvertPCInventoryToSmit_` builds these, `CreateGuildSpecials_` scans the PC's inventory and a quest-definition table of 0x14-byte entries at `0x5D9FEC`). `[C/I]` Then:

- qualifying ⇒ `GMProcessButton_(pc, 0x335)` (reward line) + enter the gated buy/sell loop; `[C]`
- not ⇒ `GMProcessButton_(pc, 0x336)` — the "no reward" spiel the player waits through. `[C]`

The actual reward is delivered by the script the guildmaster line runs (`GMExecuteCode_`), not by `Deep6GUILDSpecial_` itself. `[I]`

## Component 5 — Role Ascension

`Deep6SMITGUILDRole_` → `SMITGUILDNewRole_` checks eligibility (a per-role config dword at `role*4 + 0x6BA500`: `==1` eligible, `==3` maxed), prices it via the shared cost calculator `GetGUILDRolePrice_` (a jump-table on role type over the PC's level), refuses with message `0x384` if unaffordable, else calls `TakePCGold_` (the irreversible charge). `[C]` The rank/role increment itself is applied through the script path / `GuildTrainRole_`, not visibly inline — the one place a static read is genuinely incomplete. `[G]` See `analysis/decompiled/reward-paths.c`.

## Component 6 — What the input gate actually protects

`CheckBlockInput_` blocks input while a guildmaster script/message is active (`analysis/decompiled/input-gate.c`). Given the interpreter below, its real job is to **stop the player from interfering with a reward script while it is mid-execution** — specifically from switching the active character, aborting, or re-triggering the dialogue before the script finishes. `[C/I]`

## Atomicity analysis — CORRECTED: the reward is NOT atomic

> An earlier draft of this section claimed the reward was atomic and Candidate A was safe. **That was wrong.** It is contradicted by the patch notes (Patch 1.00 fixed quests that would *"repeatedly award experience and/or gold"* and stopped clicks from *"abort[ing] quest completion acknowledgment"*) and by the owner's recollection of switching characters mid-reward to get odd behaviour. The corrected mechanism, verified in the disassembly, is below.

The guildmaster/NPC dialogue is a **bytecode script run by a resumable interpreter**, not a single atomic call:

1. The interpreter (`GMExecuteCode_`) fetches one opcode at a time from a **persistent global instruction pointer** `scriptIP (0x90803c)` against a global `scriptBase (0x908478)`, dispatches through the 64-entry table at `0x54c724`, and loops until a *yield* opcode sets its stop flag (`0x54ead4 → je back to fetch`, else `ret`). `[C]`
2. Because `scriptIP`/`scriptBase` are **globals**, execution **suspends and resumes across frames** — `GMInitGM_` sets them at dialogue start; `GMCodeInit_`/`GMCodeLoop_` re-enter the interpreter each frame; talk opcodes (`GMEvalExpr_`) show a line and the script pauses for the player to read/advance. `[C]`
3. The reward is an **opcode embedded in the middle of the script**: opcode **14** gives gold (`GivePCGold_`), 13 gives an item, 12 merges a stack, 42 touches the journal, 62 gives a trait. It executes only when the persistent IP *reaches* it — partway through the minute of talking. `[C]` (Concretely, the Town Hall bounty script in `GMDATA.PAK` reads "…let's see how much I can pay you…" → give-gold/give-exp opcodes → "Here's 50 gold and 50 experience for 5 Skulls…".)
4. Opcode 14 pays **`gmCtxPC (0x908048)`**, a *mutable* context PC set by `GMInitGM_` and `GMCodeLoop_` — **not** pinned for the duration of the script. `[C]`

So there **is** a multi-frame window, spanning the reward opcode, during which the player's input matters. Without the lock (retail behaviour), that window is exploitable:

- **switch character** mid-script → `gmCtxPC` can be re-pointed, so the pending reward opcode pays or affects the wrong PC; `[C mechanism; I that the char-switch path re-sets it]`
- **abort / leave** before a later "clear the quest flag / advance state" opcode runs → the quest stays flagged complete → **re-award on the next visit** (the Jathil-scroll / Grue-Morde repeated-reward bug the notes call out); `[I]`
- **re-trigger** the reply before the state settles → the reward opcode runs again. `[I]`

This is exactly the non-atomicity the patch fixed by suppressing input during quest-completion, quest-assignment, and Role Ascension (readme §"Guild/shop input suppression").

## What this means for a patch

- **Don't remove the input lock.** That brings back the interruptible reward described above. `[C]`
- **Shorten the talking instead.** The skip buttons ([doc 16](16-dialogue-skip-patch-and-wild-npc-handoff.md)) finish each
  line early, but every line is still printed and every script step still runs in order, with the lock in place. Shop chatter
  also runs three times faster. That gives quick visits without touching the reward logic.
- A lock that only applies while a script pays out or changes a quest would also be possible, because pure chatter has none
  of those opcodes. It turned out not to be needed.

## Evidence map

| Claim | Where to check |
|---|---|
| Gold = inventory items, sync | `analysis/disassembly/gold-*.asm.txt` |
| `PoolPCGold_` pools party gold | `gold-PoolPCGold.asm.txt` (calls `RemoveAllPCGold_` then `GivePCGold_`) |
| `GMProcessButton_` enqueues, non-blocking | `gmqueue-GMProcessButton.asm.txt` |
| `GMCodeLoop_` processes + compacts queue | `gmqueue-GMCodeLoop.asm.txt` |
| `GMExecuteCode_` is the reward engine | `python scripts/disasm.py calls GMExecuteCode_` (127 callees incl. reward primitives) |
| Quest turn-in is shared across guilds | `python scripts/disasm.py xref Deep6GUILDSpecial_` (5 guild callers) |
| Reward triggers via queue, per-frame | `python scripts/disasm.py xref GMExecuteCode_ GMProcessButton_` |
