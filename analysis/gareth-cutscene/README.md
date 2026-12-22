# Gareth's Dream: code reference

[Doc 23](../../23-gareth-cutscene-skip.md) explains the scene and how to skip it. This is the list of functions and
globals behind it, which are useful for any other work on dialogue. [`decompiled/cutscene-driver.c`](decompiled/cutscene-driver.c)
has a readable C version of the main ones. Addresses are for GOG 1.0b hotfix2 / Patch 1.00.

## The loop

`Deep6GarethTown_` (`0x4FF15C`) runs the scene in its own loop. Each frame, in this order:

1. `AnimCheck_`: move Gareth's model
2. `TownBuild_`: draw the town
3. `GMUpdate_`: run the script, `UpdateOps_`
4. mouse and keyboard, `UpdateShopBalls_`
5. `CheckDialogQueue_`: the dialogue tick
6. `CheckSFXQueue_`: voice clips
7. `CheckShopMsgQueue_`: move the next line to the display
8. `DisplayDialogText_`, then `Card_CompleteScene_` to show the frame
9. Esc sets the game state to 2

It repeats until the game state `0x5D21CC` is 2, then stops the voice, closes the dialogue and frees the model.

## Two queues

A line passes through two queues that have to stay in step:

| queue | count | filled by | emptied by |
|---|---|---|---|
| messages from the script | `0x5D9288` | `DisplayLocalMsg_` | `PopNPCMSG_` |
| lines on screen | `0x5F0C5C` | `QueueDialogMsgSHOP_` and similar | `PopDialogQueueMsg_` |

`ShopMsgTerminate_` ends a script line properly and `NpcMsgTerminate_` ends a wild one. Calling `PopNPCMSG_` yourself
leaves the two queues out of step, and the game stops accepting input. To end a line, set the display timer to -1 and
let the game do the rest ([doc 16](../../16-dialogue-skip-patch-and-wild-npc-handoff.md)).

## Functions

| address | name | role |
|---|---|---|
| `0x4FEA10` | `InitGareth_` | loads the scene |
| `0x54F480` | `GMInitGM_` | load a GM script and start it |
| `0x54F3B8` | `GMGreet_` | load the town's normal guildmaster |
| `0x54AD90` | `GMResponseMsg_` | opcode RESPONSE: say a line |
| `0x54AD38` | `GMDisplayResponse_` | the same, one step further |
| `0x4A62DC` | `DisplayLocalMsg_` | add a line to the message queue |
| `0x4A5688` | `PopNPCMSG_` | remove a message, nothing else |
| `0x4A5614` | `MoveNPCMSG_` | copy one queue entry |
| `0x54AB28` | `ShopMsgStartDialog_` | start a script line: voice, gesture, journal, display time |
| `0x54A9B4` | `ShopMsgTerminate_` | end a script line |
| `0x4A6010` | `NpcMsgStartDialog_` | start a wild line |
| `0x4A5C90` | `NpcMsgTerminate_` | end a wild line |
| `0x589A84` | `CheckDialogQueue_` | the dialogue tick |
| `0x589E28` | `InitDialogWindow_` | clear the display queue only |
| `0x4D94E8` | `CheckSFXQueue_` | voice clips |
| `0x4DA640` | `Audio__WaveInit_` | load a clip |
| `0x4DAEF8` | `Audio__WavePlay_Ex_` | play it |
| `0x4DA698` | `Audio__WaveStatus_` | is it still playing? |
| `0x4DA028` | `Audio__WaveFini_` | free it |
| `0x54A89C` | `MakeGMJournalEntry_` | write a journal entry, not a way to end a conversation |
| `0x58E3CC` | `Card_CompleteScene_` | show the frame, called by every screen |

## Globals

| address | meaning |
|---|---|
| `0x5D9288` | messages waiting |
| `0x908C8C` | speaker id per message, `0x15` for Gareth |
| `0x5F0C5C` | lines in the display queue |
| `0x5F0C60` | display timer |
| `0xB074B0` | line type, 5 for this scene |
| `0x90A2A0` | talking-head model, `0x18` only during this scene |
| `0x5D2088` | `_gGarethFlag`: the scene still has to be played. Kept in the config file |
| `0x5D208C` | `_gInitGarethFlag`: play it the next time the town opens |
| `0x5E9A60` | `_gGarethLoadedFlag`: the scene is loaded. Set at the start, cleared at the end |
| `0x5D21CC` | game state, 2 ends the scene |
| `0x5ED42C`, `0x5ED430` | set while a script is writing a journal entry |
