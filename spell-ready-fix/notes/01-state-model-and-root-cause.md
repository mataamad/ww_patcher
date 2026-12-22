# Readied-spell persistence — state model & root cause

Working notes for the "magic button forgets my spell" fix. Image base `0x00400000`;
analysis exe `exe_variants/deep6-hp-patch-1.00.exe` (byte-identical to the GOG/no-CD
hotfix2 at every site touched here — verified). File offset = VA − `0x40FC00`.

## Symptoms in the unpatched game
1. Click the **magic** ball with no spell readied → you're dumped into a spell picker.
2. After you *have* readied a spell, **quit-to-menu + reload** → have to re-pick.
3. **Entering town** resets the readied spell.
4. You can sometimes still **scroll to previous spells** (history) even after a reset.
5. Switching to physical / map and back seemed OK; **switching characters was fine**.

## The state (all per-PC)

| Global | Stride | Meaning | Saved to disk? | Wiped on transition? |
|---|---|---|---|---|
| `0x6b50c0` | 4 | action / "ball" mode ID. `0x10`=spell, `0x11`/`0x1f`=use/item, `0x15`=idle, `0x21/22/23/24`, `0x46/47`=specop, … | **yes** | **yes → 0x15** |
| `0x6b44a8` | 4 | action operand (armed spell/item; set by `SetPCReadyMode_`) | **yes** | **yes → 0** |
| `0x6b4448` | 4 | **"quick spell"** — the last-armed spell the magic button re-arms | **no** | **yes → -1** |
| `0x6b3dc8` | 0x14 (5 dwords) | spell-memory **ring** (recent spell IDs) — the scroll history | **yes** | **yes → -1** |
| `0x628468` | 0x2A8 | readied **spellbook index** (`OpUse_` casts `book[idx]`); AOP block | derived on load | cleared by `MovementLoop_` when not in spell mode |
| `0x628464` | 0x2A8 | displayed armed spell (action cursor) | derived on load | — |
| `0x62857a` | 0x2A8 | ready-mode byte in AOP block | yes (AOP block) | — |
| record `0x27F8` @ `0x65f220`(roster)/`0x6500f0`(live) | 0x27F8 | **the character**: spellbook (86-byte records @ +0x296.., known-bits), stats, inventory. `PartyToLocal_` copies live→roster. | **yes** | **no** (survives everything) |

Two representations coexist:
- **Global spell ID** (0..~104): index into the global spell table `0x5d7d9e` (stride
  `0x30`). This is what `0x6b4448` (quick) and the ring `0x6b3dc8` store. **Bounded/safe.**
- **Spellbook index**: per-PC slot into the 86-byte spellbook records. This is what
  `0x628468` stores and `OpUse_` casts. Rebuilt per-open into the option list `0x903818`
  by `MakeUseItemList_`/`CondenseSpellMemory_` (count `0x5d7c14`, scroll pos `0x5d7c10`).

## How the magic button works (vanilla)
- Click magic ball → `MovementLoop_` (0x493134, per-frame hub) → `ProcessModeOp_(pc,1)`
  (0x49116c, mode 1 = spell) → **`GetSpellOption_(pc)`** (0x48de64).
- `GetSpellOption_` reads **quick `0x6b4448`**:
  - valid → arms it (`SetPCReadyMode_(pc,0x10,operand=spell)`), no picker.
  - `-1` → the "empty" path → you get the picker / empty ready slot.
- So **`0x6b4448` is the game's own within-session "remember my spell"**: it survives
  while you play, so re-clicking magic re-arms the same spell. `OpUse_` (0x4bd1d4) then
  casts `book[0x628468]` when you target.
- The scroll arrows (`0x11`→`ScrollUseOption_`, `0x10`→`AdvanceSpellMemory_`, `0x23`→
  `ScrollShopOption_`) change the selection; `ScrollUseOption_(pc,0)` auto-selects the first
  castable spell when nothing is selected.

## Root cause (confirmed by disassembly + two independent traces)

`Deep6Spoke_` (0x494454, the **walkable-area loader**) →
**`InitSpoke_` (0x483ec4)** runs on every major transition and, per PC, does:
- `SetPCReadyMode_(pc, mode=0x15, operand=0)` @0x484133 → `0x6b50c0`=0x15, `0x6b44a8`=0
- `0x6b4448 = -1` @0x484081 (quick slot)
- ring `0x6b3dc8` → -1 (loop @0x4840ec)
- record ready bytes `0x652849/4a/4b` reset @0x484101

`InitSpoke_` is called from:
- `Deep6Spoke_` @0x4946fd, when you enter a town or another area.
- `RestoreCurrentGame_` (the loader) @0x52806a, which wipes first and reads the save afterwards.

**The save system DOES persist the readied state** (Agent-verified via fopen "rb"/"wb" +
FILE-flag prologues):
- **Saver** = `SaveCurrentGame_` (0x526f08, opens "wb"): fwrites `0x6b50c0`, `0x6b44a8`,
  `0x6b52d8/f0/…`, ring `0x6b3dc8`, the AOP block `0x628370` (stride 0x2A8) and the record
  `0x6500f0` — contiguous block @0x5274a0.
- **Loader** = `RestoreCurrentGame_` (0x527d68, opens "rb"): freads the mirror block @0x528154,
  and re-derives `0x628464/468` from the restored operand @0x528afa.

**What is lost when:**
- **Entering a town or another area:** the history, the quick slot and the mode are all wiped.
- **Loading a save:** the wipe comes *before* the save is read, so the history and the mode do come back. The quick slot
  `0x6b4448` is not in the save, so it stays empty, and the magic button opens the list even though the history is there.
- You can still scroll to spells after a wipe, because the list is rebuilt from the spellbook.

Not responsible (ruled out): `PartyToLocal_`/`ResetAffli_` (clears affliction timers
`0x650290+`, not the spell), the AOP/`SetPCAOP_` PC-switch path (only clears the
aim *target* `0x628460/45c`), and the `SEGLOAD`/`UnloadSpokeSegment_` mid-adventure segment
crossings (no `SetPCReadyMode_`) — which is why walking between dungeon segments keeps
your spell but entering town doesn't.

## Gotchas discovered
- `LearnSpell_` (0x43f790) **GRANTS a spell** (sets the known-bit; callers are
  `ChooseSpell_`/`GMExecuteCode_` learn paths). Do **not** call it to "check" — it mutates.
- `RestoreCurrentGame_`=loader, `SaveCurrentGame_`=saver.
