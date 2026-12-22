# analysis/save-load — Wizards & Warriors save/load reverse-engineering

Notes on the save system behind quicksave and quickload. Companion to the top-level design doc
[`21-save-load-system-and-quicksave-load.md`](../../21-save-load-system-and-quicksave-load.md).

Everything here is derived from `deep6.exe` (HP-1.00 VAs; the GOG/no-CD hotfix2 build is
byte-identical at every site used).

## Contents
- `notes/save-file-format.md` — on-disk files, the slot archives (`save\game%02d.sav`,
  7 slots, 0-indexed), the in-memory per-slot metadata struct (base 0xACBF74, stride
  0x8284, field map), and the save-commit / load sequences.
- `notes/hud-mode-op-buttons.md` — the three HUD buttons (QUIT ✕ / CONFIG monitor /
  SAVE floppy), their modes (0x14/0x34/0x32), icons, the AddOp_/DrawOp_/OptionMenu_
  op system, auto-positioning, and the "add a 4th button" recipe.
- `notes/input-and-hotkeys.md` — the two keyboard paths (the DirectInput key-state array
  0xA43680 + `IO_KeyDown_`/IsKeyDown for hotkeys; the ASCII queue for text), DIK scancodes,
  the rebinding system, and a recipe for adding a fixed in-game hotkey.
## Names and direction
The names match the behaviour (verified by each function's `fopen_` mode string; notes from before
2026-12-22 call them inverted because our symbol names were shifted by one). `SaveCurrentGame_` writes a slot, `RestoreArchive_`
reads one; `SaveWorldGameData_` writes D6WORLD.DAT, `LoadWorldGameData_` reads it.

## The patch
`scripts/apply-quicksave-quickload.py`: F8 saves, F9 loads. See the design doc.
