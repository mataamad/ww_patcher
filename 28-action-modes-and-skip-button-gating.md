# 28: Action modes, and when the skip buttons show

The selected character always has an action mode: fight, cast, talk and so on. The wild SKIP button only shows in Talk
mode. The patch is [`scripts/apply-dialogue-skip.py`](scripts/apply-dialogue-skip.py). There is a C version of this code
in [analysis/action-mode/](analysis/action-mode/README.md).

## Action modes

- `_gPCReadyMode`, `0x6B50C0 + character * 4`: the mode of each character.
- `_gPCaop`, `0x6B72AC`: the selected character. This is not the same as `0x6B72B4`.
- Only `SetPCReadyMode_` (`0x482334`) writes the mode. The balls on the panel reach it through `ProcessModeOp_`
  (`0x49116C`), the hotkeys through `CheckHOTMODE_` (`0x482414`).

| mode | meaning |
|---|---|
| `0x10` | cast a spell |
| `0x11`, `0x1F` | use an item or scroll |
| `0x15` | fight |
| `0x21` | **talk** |
| `0x22` | steal |
| `0x23` | use |
| `0x24` | traps, switches, mounts |
| `0x46` | special action |
| `0x47` | give |

`MovementLoop_` (`0x493134`) confirms `0x21`: it shows the list of keywords, and accepts clicks in it, exactly in that
mode or while a reply is expected.

## Telling conversations apart

Three globals look like a "conversation is running" test, and only one says which kind:

| global | what it counts | trap |
|---|---|---|
| `_npcMsgIDX` `0x5D9288` | waiting messages | shared by town and wild, although it looks town-only |
| `_gDialogQueueN` `0x5F0C5C` | lines being displayed | also counts the narrator and enemies shouting |
| `_gDialogQueueType` `0xB074B0` | type of the line on screen | 3 = wild NPC, 4 = narrator, 5 = script |

Early versions used the first two, so town buttons appeared in the wild and the wild button appeared during enemy
shouts. The current test is:

| buttons | condition |
|---|---|
| shop and guild: SKIP LINE, SKIP ALL | type 5 and `0x90A2A0` is not `0x18` |
| Gareth's Dream: SKIP ALL | type 5 and `0x90A2A0` is `0x18` |
| wild: SKIP | type 3 and the selected character's mode is `0x21` |

## Fighting while someone talks

Fighting can feel blocked while a voice line plays. No patch code takes clicks outside its own buttons, so this is
probably the game's own behaviour. It hasn't been looked into further.
