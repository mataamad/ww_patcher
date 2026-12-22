# 21: Saving, loading, quicksave and quickload

The patch is [`scripts/apply-quicksave-quickload.py`](scripts/apply-quicksave-quickload.py), feature `quicksave` in the
merged build. More detail is in [analysis/save-load/](analysis/save-load/README.md). Addresses are for GOG 1.0b hotfix2 /
Patch 1.00.

- **F8** saves to the last slot (`game06.sav`), plays a sound and shows "QUICKSAVED" at the bottom right.
- **F9** loads that slot.

Both work outside towns and in dungeons, in single player only. The Config button still opens the options.

## 1. How the game saves

### Files

Slots are `save\game00.sav` to `game06.sav`, seven in all. The running game lives in working files such as
`D6WORLD.DAT`, and a slot is a packed copy of them.

| function | address | job |
|---|---|---|
| `SaveCurrentGame_` | `0x526F08` | write the world, then pack everything into a slot. `eax`=file name, `edx`=slot info + 4, `ebx`=slot info + 0x54 |
| `RestoreArchive_` | `0x5269E0` | unpack a slot into the working files |
| `RestoreCurrentGame_` | `0x527D68` | read a working file into memory |
| `SaveWorldGameData_` | `0x528CE0` | write `D6WORLD.DAT` |
| `LoadWorldGameData_` | `0x528E10` | read `D6WORLD.DAT` |

Slot info is at `0xACBF74 + slot * 0x8284`. It holds the name, date and picture for the list, and no game data. The
selected slot is `0x5EFDBC`.

### The save and load screen

`SaveRestore_Display_` (`0x5832C8`) draws both. Its mode is `0x5EFD50`: 0 = save, 1 = load. `SR_HandleSave_` (`0x582E5C`)
does the actual save.

In the game, `ExecSystemOption_` (`0x4859BC`) handles the three stone buttons at the bottom left: Quit (`0x14`), Config
(`0x34`) and Save (`0x32`). It only ever opens the screen in save mode, which is why the unpatched game makes you quit to
the menu to load. See [hud-mode-op-buttons.md](analysis/save-load/notes/hud-mode-op-buttons.md).

### Game state

`_gGameState` (`0x5D21CC`) decides what runs next. `PlayDeep6_` (`0x413528`) reads it at the menu.

| value | meaning |
|---|---|
| 4 | in the world |
| 9 | open the load screen, then enter the loaded world |
| 0xE | quit |
| 0xF | leave the world cleanly and go back to the menu |
| 2 | menu or town |

The world runs inside `Deep6Spoke_` (`0x494454`) as long as the state is 4. That function also loads a save: it takes
the file name in `eax`, normally from the buffer at `0x6B7248`.

## 2. Quicksave

The key check hooks `CheckPartyWipe_` (`0x4943B0`), which runs every frame in the world whatever mode the character is
in. `InputKeyStr_` does not.

On F8 it does what the save screen does: set the slot, fill in the name and date (`0x582758` writes the date), call
`SaveCurrentGame_`, mark the slot as used, and play a sound.

## 3. Quickload

A load has to take the world down first, and setting state 9 from inside the world does not do that: the game froze
without showing a load window. So F9 uses the same way out as the Quit button:

1. Set a flag and state `0xF`. The world closes and the game returns to the menu code.
2. There, a hook at `0x4135C0` sees the flag and changes the state to 9.
3. A hook at `0x413985` skips the load screen, puts the quicksave's name in the buffer and lets the game load it.

## 4. Reading keys

Use `GetAsyncKeyState`, through `cs:[0xD8032C]`. The game's own key arrays are filled and cleared at fixed points in the
frame, so a hook elsewhere can miss presses. F8 and F9 are free; the game uses F1 to F6.
[input-and-hotkeys.md](analysis/save-load/notes/input-and-hotkeys.md) describes the game's own input code.

## 5. The "QUICKSAVED" text

It is drawn for 90 frames after a save, from a hook on `SetModeButtons_` (`0x4857DC`). It sits at x 509, y 425 on the
640x480 canvas because the 3D view covers anything drawn in the middle of the screen. `Font_StrWidth_` (`0x424DCC`)
measures the text so it can be right-aligned.
[render-present-pipeline.md](analysis/save-load/notes/render-present-pipeline.md) explains the drawing rules.

## 6. Running the script on its own

```powershell
python scripts/apply-quicksave-quickload.py exe_variants/deep6-gog-1.0b-hotfix2.exe --apply --output deep6-qs.exe
```

On its own it uses slot 1 and shows no text by default. `--slot N` and `--savemsg text` change that. This version puts
its code at the end of the game's code section, which has room for little else. The merged build has no such limit.
