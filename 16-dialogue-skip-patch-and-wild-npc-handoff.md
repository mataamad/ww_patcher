# 16: How dialogue lines are timed, and what a skip patch has to touch

The skip patch is [`scripts/apply-dialogue-skip.py`](scripts/apply-dialogue-skip.py); [doc 30](30-patch-review-and-rework-v12.md)
explains its design. This doc covers the shared dialogue code. [Doc 19](19-wild-npc-dialogue-skip.md) covers the wild
side and [doc 23](23-gareth-cutscene-skip.md) the Gareth cutscene. Addresses are for GOG 1.0b hotfix2 / Patch 1.00.

## How a line is shown

`CheckDialogQueue_` (`0x589A84`) runs once per frame in every screen that can show dialogue, in towns and in the wild.
It looks at the line at the front of the display queue and at one timer, `_gDialogQueueTimer` (`0x5F0C60`):

| timer | meaning |
|---|---|
| 0 | the line is about to be printed. This step also writes its text to the message log |
| > 0 | the line is on screen |
| 10,000,000 (`0x989680`) | the line asked the player something and waits for the **answer** |
| < 0 | finished: remove the line and go to the next one |

While a line is on screen:

- **With a voice clip**, it stays until the clip ends. `CheckSFXQueue_` clears the speaker's byte in `_gTalkBit`
  (`0x92B320`), and the dialogue tick then sets the timer to -1. `0xFF` in that byte means there is no clip.
- **Without one**, the timer counts down by the frame time (`_g_frameMS`, `0x5D547C`).

Setting the timer to -1 ends the current line in both cases, and the script carries on in order, so rewards and
journal entries still happen. Two values must be left alone:

- **0**: skipping here drops the line before it is printed, so its text and journal entry are lost.
- **10,000,000**: skipping here jumps past a question.

## Line types

The type of the line on screen is `_gDialogQueueType` (`0xB074B0`).

| type | used for | time on screen without a clip |
|---|---|---|
| 0 to 2 | system messages | none |
| 3 | wild NPCs | `length * 50 + 1000` ms |
| 4 | narrator | `length * 50 + 2000` ms |
| 5 | GM scripts: shops, guilds and Gareth's Dream | `length * 25 + 500` ms (retail: twice that) |

`CheckDialogQueue_` picks its code by type from three jump tables: waiting `0x589A3C`, finishing `0x589A54`, printing
`0x589A6C`.

## Addresses

| address | name | role |
|---|---|---|
| `0x5F0C60` | `_gDialogQueueTimer` | the timer above |
| `0x5F0C5C` | `_gDialogQueueN` | lines in the display queue; > 0 means one is showing |
| `0xB074B0` | `_gDialogQueueType` | type per queued line, entry 0 is the one showing |
| `0x5D9288` | `_npcMsgIDX` | lines waiting in the message queue, shared by town and wild |
| `0x6B7408` | mouse buttons | set for one frame when a button is pressed |
| `0x589A84` | `CheckDialogQueue_` | the per-frame tick |
| `0x5897A0` | `PopDialogQueueMsg_` | removes the front line; stops the game if the queue is empty |
| `0x589E28` / `0x589E7C` | `InitDialogWindow_` / `DoneDialogWindow_` | set up and close the dialogue window |
| `0x4D94E8` | `CheckSFXQueue_` | plays voice clips |
| `0x4D29C8` | `CheckBlockInput_` | ignores clicks in shops and guilds while a line plays (doc 14) |

## Town and wild side by side

| | town | wild |
|---|---|---|
| start of a conversation | `GMInitGM_` `0x54F480` | `NpcInitNPC_` `0x4AE07C` |
| script engine | `GMExecuteCode_` `0x54C834` | `ExecuteCode_` `0x4AA258` |
| scripts | `GMDATA.PAK` | `NPCDATA.PAK` |
| main loop | each shop or guild screen has its own | `InputKeyStr_` `0x485E08` |
| dialogue tick | called directly from each of those loops | through `D6ProcessSpoke_` and `D6ProcessSystem_` |
| start / end of a line | `ShopMsgStartDialog_` `0x54AB28` / `ShopMsgTerminate_` `0x54A9B4` | `NpcMsgStartDialog_` `0x4A6010` / `NpcMsgTerminate_` `0x4A5C90` |

The `.nvs` files are maps, not scripts.

## Traps

1. **The argument of `CheckBlockInput_` is the button under the cursor**, so it is set when the mouse only passes over
   one. For a real press, read `0x6B7408`, or ask Windows with `GetAsyncKeyState`.
2. **The free space at the end of the code section starts later than it looks.** The last import jump is at
   `0x5B4E48` and runs to `0x5B4E4D`. An early patch started at `0x5B4E4D` and crashed the game. The section is also
   read-only and only about 430 bytes are free. Current patches add their own section instead (`deep6lib/pe.py`).
3. **Zero section sizes are normal** in this exe. Windows uses the raw size.
4. **The exe can have any name**, so several patched builds can sit in the game folder.
