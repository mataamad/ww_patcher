# Wizards & Warriors — the render / present pipeline (how to draw something VISIBLE)

Reverse-engineered while trying to show an on-screen "quick saved" toast. This is the
reusable answer to *"I drew to the screen but nothing shows"* in this engine.

## The canvas
- **Resolution: 640 × 480, 16bpp (RGB565).** (Confirmed independently by the skill-picker
  work — "3rd column spans X 393…532, screen is 640 wide … 15 rows span Y 182…437, 480 tall".)
- 2D drawing goes to the **canvas surface `[0x005D23F0]`**. `D6_Canvas_FillArea16_` (0x447DD0,
  stdcall) fills a rect on it: `push color16; push H; mov eax,[0x5D23F0]; mov edx,X; mov ebx,Y;
  mov ecx,W; call`. Struct: pitch `[eax+0x18]`, base pixel ptr `[eax+0x34]`; fills row by row
  via `memset16_` (0x4395F5).

## The present — `Card_CompleteScene_` @ **0x0058E3CC**
Called once per drawn frame by every screen loop. Structure:
```
Card_CompleteScene_(eax = mode/area):
    D3DTimer_GetState_(edx)                       # 0x5A26E0
    if ([0x5F0C8C] != 0) {          # <-- WORLD-ACTIVE flag (a 3D scene exists)
        BSP_D3DWaterDraw_()          # 0x455210  RE-RENDERS THE ENTIRE 3D VIEWPORT
        Card_TWaterDraw_()     # 0x58FCC4
        Card_UnderwaterDraw_([0x6B73C8]) / sub_58D460
        <COM vtable [edx+0x28]>
        Card_UpdateRects_()        # 0x58DA10
        Card_UpdateOverlays_()         # 0x58DA40   dirty-rect bookkeeping
        Card_BlitSnapshot_([0x5F0CD4])  # 0x58D920  <-- blits the 2D canvas overlay
        Card_PurgeCardRects_()         # 0x58DAEC
        <COM vtable [edx+0x14]>     # Blt/Flip canvas -> primary
    } else {                        # 0x58E4A9  (menu / load screen / world torn down)
        ...blit canvas to primary without the 3D re-render...
    }
    Card_RenderScene_()                # 0x58BC5C
```

## The two facts that decide visibility
1. **The central 3D viewport (~x 100–538, y 10–352 of 640×480) is RE-RENDERED every frame**
   by `BSP_D3DWaterDraw_` while a world is loaded (`[0x5F0C8C] != 0`). Anything you drew to the
   canvas in that region is **painted over before it reaches the screen.** It only becomes
   visible when there is no world to draw (menus, the "…Loading…" screen, mid-teardown) — that
   was the tell-tale "my box only appears if I quick-save then immediately quick-load."
   → **Do not draw feedback over the 3D viewport.** Draw over a **HUD border region** (left
   column, right party-portrait column, or the bottom message/chat frame). Those are not
   touched by the 3D re-render, so a canvas draw there survives to the present.
2. **Presents are gated by the dirty flag `[0x00617974]`.** Each screen loop does
   `if ([0x617974]) { redraw; Card_CompleteScene_(); [0x617974] = 0 }`
   (gate-Deep6Smit 0x4D355D, Deep6Town_ 0x4FF59C, SaveRestore_Display_ 0x583416, …).
   If nothing marks the screen dirty, no present happens and your draw sits unflushed — this is
   the same reason the screen stays black after alt-tab until you hover a button (hovering marks
   that button's rect dirty). **Set `[0x617974] = 1`** after drawing to force the present.

## Draw order caveat
If you draw from a per-frame HUD hook, make sure nothing repaints your region *after* your hook
runs in the same frame. `SetModeButtons_` (0x4857DC) is a late HUD draw (good), but it paints
the **left stone-button grid** — don't overlay that specific region from its own entry-detour
(it would paint over you). The message frame / portrait columns are painted by other code; test
empirically, and if a region flickers, move the draw later (ultimately: just before
`Card_BlitSnapshot_` @0x58E46C inside the present, which is on top of the whole composited frame).

## Drawing TEXT at an explicit (x,y) — `Text_FGSTR_` @ **0x00425114**
The message-frame renderers (`ScribeFormatMsg_` etc.) auto-position via layout globals and are
awkward to aim. For a label at a chosen pixel, use the game's own primitive (RE'd from the
save-screen date draw @0x5828cb and the skill-list draws @0x444f9b/0x445076):
```
Text_FGSTR_(eax = font index,      # 3 = save/UI screen font, 6 = skill-list body font
            edx = char* string,    # null-terminated
            ebx = X,               # pixel; -1 = keep previous
            ecx = Y,               # pixel; -1 = keep previous
            [pushed dword] = colour) # PALETTE INDEX byte (0x0F light, 0x12 = save-date colour…); -1 = keep
    # stdcall, ret 4 (cleans the pushed colour). Internally sets a draw-context
    # (ctx=[0x6B7460]: X->+0x1c, Y->+0x20; fontctx=[eax*4+0x6B7418]: colour->+0x17)
    # then calls Font_DrawString_ (0x424C94). Wrap the call in pushad/popad.
```
(The `ebx = base + 0x72 - textwidth/2` horizontal-centring at the skill site proves ebx = X.)
`Font_StrWidth_` (0x424DCC) returns a string's pixel width — handy for centring.
Emit sequence: `push col; mov eax,font; mov edx,STR; mov ebx,X; mov ecx,Y; call 0x425114`.

## Practical recipe (what the quick-save toast uses)
Per-frame detour on `SetModeButtons_` → while a countdown timer > 0: `FillArea` a box (or call
a text renderer) in a **HUD region**, then `mov dword[0x617974], 1`, then `dec` the timer. See
`scripts/apply-quicksave-quickload.py` (`--savemsg rect --region {msgframe,portrait,leftpanel}`).

## TOWN-HUB screen is different — 2D, no 3D re-render, draw ANYWHERE (doc 23)
**⚠ Scope (runtime-corrected):** this applies to the **2D town-HUB screen** (`Deep6Town_`,
clickable buildings). It does **NOT** apply to the **"Gareth's Dream" intro cutscene**, which — despite
the name — renders on the **3D EXPLORATION HUD** (owner runtime: central 3D area occludes canvas draws;
only HUD borders survive), so for THAT the field rule above holds: draw via `SetModeButtons_` into a
HUD border (not the centre). The 2D-anywhere rule below is for the town-hub menu screen only.

The occlusion rule above is a **field/world** rule. In the **town-hub screen** (a 2D screen), the
present takes the **2D branch** (`g_worldActive
[0x5F0C8C]==0` → `Card_CompleteScene_` @`0x58E4A9`, a full-canvas blit with **no**
`BSP_D3DWaterDraw_`). Proof-by-behaviour: the town background is itself a canvas draw and is fully
visible including its centre. **So a canvas draw survives anywhere on a town screen — not just HUD
borders.**

- **Town per-frame loop + present:** `Deep6Town_` (0x4FF3A8). It redraws via `TownBuild_`
  (0x4FEF64) behind the dirty gate at `0x4FF59C`, and **presents at `0x50052B`** (`call
  Card_CompleteScene_`, the last op before the blit).
- **The dialogue box/line is drawn INSIDE `TownBuild_`** (`DrawScrollGold_ 0x4CA45C` →
  `Text_FGSTR_ 0x4CA4C5`, font 8, Y≈340). Nothing repaints after `TownBuild_` in the loop.
- **Best town-draw hook = detour the present call at `0x50052B`** (town-scoped: it exists only in
  `Deep6Town_`; the shared present has ~130 other callers you leave alone). Stub: draw to the
  canvas, `mov [0x617974],1`, then `xor eax,eax; jmp 0x58E3CC` (its `ret` → `0x500530`). Preserve
  `edx` (present arg). Gate a cutscene-only draw on `g_dialogueActive [0x5D9288]!=0` (nonzero for the
  whole conversation). Worked example: the shop buttons in `scripts/apply-dialogue-skip.py`, which hook the present itself.
- `SetModeButtons_` (the field draw hook) does **not** run in towns — don't use it for a town draw.

## Drawing during a MODAL CUTSCENE / any arbitrary on-screen state (doc 23)
Some states (e.g. the "Gareth's Dream" intro cutscene, rendered over the 3D town) run
**neither** the field HUD loop (`SetModeButtons_`) **nor** the town-hub loop
(`Deep6Town_`), so both of those draw hooks miss them. The one per-frame event
EVERY visible frame passes through is **the present, `Card_CompleteScene_`
(0x58E3CC)** — so entry-detour IT to draw universally:
- Prologue `53 51 52 57 55` (push ebx;ecx;edx;edi;ebp); body at `0x58E3D1` (`mov edx,eax`);
  only arg is `eax` (mode). Stub: (gated) draw into a HUD border, `mov [0x617974],1`, then
  replay the 5-byte prologue + `jmp 0x58E3D1`. Preserve `eax` and don't clobber
  ebx/ecx/edx/edi/ebp before the prologue replay (the present preserves them for its caller).
- It fires in EVERY screen (menus, combat, …) — gate HARD. For "voiced dialogue is playing"
  a robust gate that needs no dialogue-count global is a **heartbeat byte** set by the
  `CheckSFXQueue_`/`Audio__WaveStatus_` voice hook and cleared each present.
- Still a HUD-border rule: the 3D viewport is re-rendered inside the present, so a centre
  draw is occluded; borders survive. Worked example: `scripts/apply-dialogue-skip.py`.
