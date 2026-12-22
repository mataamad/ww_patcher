# Wizards & Warriors — keyboard/input system (reusable for any hotkey fix)

Reverse-engineered from `deep6.exe` (HP-1.00 VAs; GOG hotfix2 identical). Written up
while adding quick-save/-load hotkeys (doc 21) but broadly useful for any future
key-driven feature. There are **two independent keyboard paths**: a raw per-key state
array (for hotkeys/held-keys) and an ASCII character queue (for typed text).

## 1. Raw key state — the DirectInput array `0xA43680`  (use this for hotkeys)
A 256-byte array indexed by **DIK scancode**, one byte per key:
- **bit 7 (0x80)** = key is currently held down.
- **bit 0 (0x01)** = key was freshly pressed since last checked ("edge").
The array is filled each frame from DirectInput:
- `DI_InitKeyboard_` (0x4F98A8) — buffered `GetDeviceData` (vtbl+0x28) on the
  keyboard device `[0x5E902C]`; re-acquires on lost focus (0x8007001E / 0x8007000C).
- `DI_FillKeyboardBuffer_` (0x4F9804) — same, sets `|= 0x81` (held+edge) on events.
- `DI_FlushKeyboardBuffer_` (0x4F9794) — the per-frame poll wrapper (called from
  `ClearKeyStates_`).

**Query one key = `IO_KeyDown_(EAX = DIK scancode)` @ 0x004F9768** (reads and
consumes the edge):
```
if scancode not in 0..255: return 0
al = keystate[scancode]           ; [scancode + 0xA43680]
keystate[scancode] &= 0xFE        ; consume the edge (clear bit0)
return al                          ; original byte; (al & 1) == fresh press
```
So `IO_KeyDown_(sc); test al,1; jnz ...` is a **debounced one-shot** (fires once per press,
self-consuming). `test al,0x80` would test "held". This is exactly what the quick-save
hooks use.

**Live examples of per-frame polling** (good templates):
- `Levelmap_MapViewHandleKeys_` (~0x555CC1) polls the arrow DIKs to pan the automap.
- `RunKeyPressLoop_`/`ConFig_HandleKeys_` (0x573FB4 / 0x574018) — the options "press a key
  to bind" capture loop.
- `Deep6GarethTown_`, `BinkVid_Play_` (skip a Bink video).

### DIK scancodes (confirmed via KeyBind_Input_ 0x4F9DCC arrow-key checks)
Standard DirectInput `DIK_*`. Handy ones:
`F1..F10 = 0x3B..0x44` (F5=0x3F, F6=0x40, F7=0x41, F8=0x42, F9=0x43),
`ESC=0x01`, `LEFT=0xCB RIGHT=0xCD UP=0xC8 DOWN=0xD0`, `HOME=0xC7 END=0xCF`,
`ENTER=0x1C`, `SPACE=0x39`, `TAB=0x0F`, letters `A=0x1E ... Z=0x2C` (scan order, not ASCII).

## 2. ASCII typed-character queue  (use this for text entry, NOT hotkeys)
Separate ring/queue for typed characters (chat, save names, etc.):
- `MyKBHit_` (0x44795C) — returns >0 if a char is waiting (`[0x6BA640] > 0`).
- `MyKBGet_` (0x44796C) — pops/returns the next ASCII char (`al`); count `[0x6BA640]`,
  buffer base `[0x6BA5B8]`.
- `MyKBClear_` (0x4479AC), `MyClip_` (0x4479BC), `SetKeyStrokeEnable_` (0x4478C4),
  `ProcessKeyStroke_` (0x4478D4).
The wilderness loop's text handler (InputKeyStr_ ~0x485FE9) consumes this
queue into the buffer at `0x909094` (Enter=0xD / Esc=0x1B / Backspace=8 / else append).
Do NOT hook this for game hotkeys — it is text-entry and only active in that context.

## 3. Rebindable action bindings
The game has a full key-rebinding system (Options → Keyboard):
- `KeyBind_Input_` (0x4F9DCC), `HandleKeyPress_` (0x573F14) — binding table around
  `[0x5E9040]`/`[0x5E9044]`; rejects reserved keys (arrows/home/end).
- UI: `KeyboardOptions_SetToCurrent_/SetToCurrent_/WavePlayVolPan_/SetDefaults_` (0x571E54/0x571FF8/
  0x5720D8/0x5722A4), `KeyboardOptions_Init_`/`GetKeyField_` (0x571694/0x571344),
  `WipeKeyAssignment_` (0x573EA8).
To add a *rebindable* action you would extend this table; for a fixed hotkey it is far
simpler to poll `IO_KeyDown_(scancode)` directly in the relevant per-frame loop (what the
quick-save patch does).

## Recipe: add a fixed in-game hotkey
1. Pick a per-frame loop for the context you want (wilderness = `InputKeyStr_`
   0x485E08; automap = Levelmap_MapViewHandleKeys_; town = Deep6GarethTown_).
2. Detour a stable point (e.g. the function entry, replaying displaced bytes) into a cave.
3. In the cave: `mov eax,<DIK>; call 0x4F9768; test al,1; jz skip; <action>; skip:`.
   (Optionally gate on `[0x5D218F]==0` for single-player only.)
4. Keep the action self-contained / reg-safe (pushad/popad around it if unsure).
See `scripts/apply-quicksave-quickload.py` for a worked, byte-verified example.
