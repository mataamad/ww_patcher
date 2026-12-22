# Wizards & Warriors — default keyboard & mouse controls

Stock control scheme (owner-provided, cross-checked against the in-game defaults). Useful
context for any input/hotkey work — **note which keys are already taken before binding a
new hotkey.** The game reads keys as DirectInput scancodes (DIK_*); see
`analysis/save-load/notes/input-and-hotkeys.md` for the input internals.

## Keyboard (default)
| Action | Key(s) |
|---|---|
| Forward | Numpad 8, Up Arrow |
| Back | Numpad 2, Down Arrow |
| Strafe Right | Numpad 1, Right Arrow |
| Strafe Left | Numpad 7, Left Arrow |
| Turn Right | Numpad 6 |
| Turn Left | Numpad 4 |
| Look Up | Page Up, Numpad 9 |
| Look Down | Page Down, Numpad 3 |
| Center View | Numpad 5 |
| Run | Left Shift, Right Shift |
| Jump | Numpad 0 |
| Camera View | C |
| Automap Hotkey | W |
| Real Time Toggle | T |
| Safemode Override | Left Ctrl, Right Ctrl |
| Pass | Space |
| Talk | Return |
| Fight | F1 |
| Magic | F2 |

Runtime-observed (not in the table above): **F3–F5 (and nearby F-keys) cycle the
character action-option icons** (the round icons bottom-left). So the whole F-key row is
effectively in use — do **not** use F-keys for custom hotkeys.

## Mouse (default)
| Action | Input |
|---|---|
| Look Around | Hold Left Mouse Button |
| Move | Hold Right Mouse Button |
| Attack | Left Click on target |
| Pick Up Item | Left click on item |
| Item Details | Right click item in inventory |
| Open Chest | Left click it |
| Cast spell on friendly | Ctrl + Left Click target |
| Attack NPC | Ctrl + Left Click target |
| Bring up Inventory | Right Click on character portrait |

## Keys that appear UNUSED (safe for custom hotkeys)
`-` (DIK_MINUS 0x0C), `=` (DIK_EQUALS 0x0D), `[` `]` (0x1A/0x1B), `\` (0x2B),
`;` `'` `` ` `` (0x27/0x28/0x29), and likely F11/F12 (0x57/0x58) and Insert/Delete/Home/
End/PgUp/PgDn beyond the movement uses. The quicksave patch uses F8 and F9, which are
also unused.
