# Wizards & Warriors — the in-game HUD "mode-op" buttons (Quit / Config / Save)

Reverse-engineered from `deep6.exe` (HP-1.00 VAs; GOG hotfix2 identical). These are the
three little stone icon buttons in the bottom-left of the adventuring HUD (the cluster
the owner circled: ✕ / monitor / floppy).

## The three buttons
Bitmaps (in the game data, loaded by `InitStuff_` ~0x4118A0 via `Bmp16_MaskLoadFromBMP_`,
handles stored at 0x6002AC/B8/C4): **ICQUIT** (✕), **ICCONF** (monitor), **ICSAVE**
(floppy) — each with U/O/D (up/over/down) states.

They are "mode-op" buttons dispatched by **`ExecSystemOption_(EAX=page, EDX=mode)`**
(0x004859BC). Verified mapping (icon load order + dispatch behaviour agree):

| slot | mode | icon | action | ExecSystemOption_ branch |
|---|---|---|---|---|
| 0 | 0x14 | ICQUIT (✕) | **QUIT**: open save/restore screen, then return to hub (sets `[0x5D21CC]=0xF`) | 0x485A59 (has the confirm MessageWindow) |
| 1 | 0x34 | ICCONF (monitor) | **CONFIG**: in-game options (`ConFig_Display_` 0x575C48) | 0x485A28 |
| 2 | 0x32 | ICSAVE (floppy) | **SAVE**: open save screen, stay in game | 0x485A03 |

Note both QUIT (0x14) and SAVE (0x32) route to the same `SaveRestore_Display_` save/restore
screen (ECX=0 → save mode); they differ only in the post-screen handling — QUIT sets
`[0x5D21CC]=0xF` (→ `ReturnToTown_` → back to hub, i.e. exits), SAVE just returns to play.
CONFIG (0x34) goes to the options screen instead.

## The ops registration + render system
Registered every wilderness frame in `InputKeyStr_` (0x485F7C–0x485FCF):
```
UpdateOps_()                                   ; 0x47FFE0 - advances the per-button reveal anim (array 0x9036C8, 3 entries)
AddOp_(mode=0x14, slot=0, icon=[0xB05848])   ; 0x47FFBC (sets a slot)
AddOp_(mode=0x34, slot=1, icon=[0xB0584C])
AddOp_(mode=0x32, slot=2, icon=[0xB05850])   ; slot 2 disabled (mode=-1) when [0x5D218F]!=0 (network)
```
`AddOp_(eax=mode, edx=slot, ebx=icon)` writes two parallel arrays:
- **mode array `[0x6B5F40 + slot*4]`** (== -1 for an empty slot)
- **icon array `[0x6B5F20 + slot*4]`**

`ClearOps_` (0x47FF7C) initialises **3** slots (mode=-1, icon=0) — `cmp eax,0xC`.

Render/hit-test:
- `OptionMenu_` (0x48016C) — registers each slot's clickable hotspot (via
  `SetMField_`) and calls `DrawOp_` to draw it. **Hard loop count of 3**
  (`cmp edi,3; jl`). Skips slots whose mode==-1. Called from `LPCStatusUpdate_` /
  `PCUpdateCheck_` (and the anim from `DisarmTrapLoop_`/`MovementLoop_`).
- `DrawOp_` (0x480034) draws ONE button. **Auto-position: x = slot*0x20 + 3, y = 0x1BB**
  (0x20 = 32px spacing; no per-button coords). So slot N is at x = 3 + 32N.
- `PressOp_` (0x480134) — click feedback (sound + press anim), calls DrawOp_.

On click, the wilderness loop reads the clicked op's mode from **`[0x6B60C8 + op*4]`**
(kind at `[0x6B60C4 + op*4]`), stores it to a local, and calls
`ExecSystemOption_(page, mode)` (see doc 21 §1.4).

## Adding a 4th button (LOAD) — recipe (needs runtime tuning; NOT shipped)
Auto-positioning means a 4th button would land at x=99,y=443 with no coord work, BUT the
count **3** is hard-coded in several places and must all become 4:
1. `OptionMenu_` @ 0x4801F2 `cmp edi,3` → `cmp edi,4`.
2. `ClearOps_` @ 0x47FFAB `cmp eax,0xC` → `cmp eax,0x10` (init slot 3 to mode=-1,icon=0).
3. The reveal-anim array `0x9036C8` loop in `UpdateOps_` (@ 0x48001C `cmp eax,0xC`) → 0x10.
4. Register slot 3: add `AddOp_(mode=0x33, slot=3, icon=<handle>)` in
   `InputKeyStr_` (needs a detour after 0x485FCF; also ensure slot 4 mode=-1
   so OptionMenu_'s -1-skip stays clean).
5. Add a `mode 0x33` case to `ExecSystemOption_` → `mov [0x5D21CC],9` (open Load).
6. Icon: no ICLOAD.BMP ships — reuse a handle (e.g. ICSAVE 0x6002C4) or add a bitmap.
A simpler experiment turned the Config button into a Load button by changing 14 bytes of its handler. It isn't part of the
merged build, where F9 loads the quicksave and Config still opens the options.
