# W&W 2D compositing / dirty-rect / present — deep dive + the skill-scroll flicker case study

_Consolidated 2026-07-19 from multiple disassembly passes (see also `render-module-reference.md`,
`../../save-load/notes/render-present-pipeline.md`, `../../../24-render-glitch-black-screen-buffering.md`,
`../../../26-skill-and-trait-scrollbars.md`).
All VAs for `exe_variants/deep6-gog-1.0b-hotfix2.exe`; file offset = VA − 0x40FC00._

> **Why this exists:** trying to draw two on-screen scroll arrows on the skill screen produced a
> flicker that survived **8 builds** (v6–v15). This documents everything reversed about how the 2D
> HUD reaches the screen, so the next attempt (or a fresh context) starts from knowledge, not guesses.
> **Status: FLICKER SOLVED in v16 (owner-confirmed).** v15's mechanism (register the exact rect via
> `Card_OverlayArea_` count=2 early) was necessary but flickered until v16 made one structural
> change: **separate the `Card_OverlayArea_` rect-registers from the `SetMField_`
> (REGHOT) hotspot calls** — do both MAKERECT (inside the `[0x5f0cd0]=1` window), set `[0x5f0cd0]=0`,
> THEN both REGHOT. v15 interleaved them (FillArea/MAKERECT/REGHOT per arrow), and REGHOT running
> between/inside the count=2 registrations disturbed them (SetMField_ doesn't write
> `[0x5f0cd0]`, so it evidently dirties/re-registers its own overlapping area or reorders the list).
> Exact root cause not 100% pinned, but the fix is empirically solid. See §6.

## 1. The per-frame present — `Card_CompleteScene_` (0x0058E3CC)

- 2D UI is drawn to a **CPU canvas surface `[0x005D23F0]`** (RGB565, 640×480). Primitives:
  `D6_Canvas_FillArea16_` (0x447DD0), `D6_Bitmap_Draw16_` opaque 0x44B660 / transparent 0x44B734
  (keys black 0x0000, NOT green), `Text_FGSTR_` (0x425114).
- **Exactly ONE effective present per frame.** `Card_InitScene_` (0x58BBD0) sets world-active
  `[0x005F0C8C]=1` at loop top (write @0x58BC39). The present branches on `[0x5F0C8C]` @0x58E3FF and
  **clears it to 0 @0x58E4F2** on the way out. So the first present taken clears the flag; any later
  present call that frame sees 0 and takes the **dead else-branch (0x58E4A9) = no-op**.
  - In `ChooseSkill_`: the real present is either `D6StatusUpdateWorldView_` (0x48D3A4) @0x445BA5 on
    dirty frames, or `Card_CompleteScene_(0)` @0x445C0F. Whichever runs first clears
    `[0x5F0C8C]`; **the one at 0x445C0F is then a no-op** (this is why the v10 hook at 0x445C04 missed).
- **World-active branch (0x58E40A…):** `BSP_D3DWaterDraw_` (0x455210, re-renders the small 3D panel
  into the back buffer) → `Card_UpdateRects_` (0x58DA10; its first act @0x58DA11 = panel→rect
  conversion `sub_58DDA4`) → **`Card_UpdateOverlays_` (0x58DA40)** → `Card_BlitSnapshot_` (0x58D920) →
  optional full back→front Blt gated `[0x5F0CE0]` (@0x58E476) → **`Card_RenderScene_` (0x58BC5C)**.
- `Card_RenderScene_`: **fullscreen (`[0x61D824]!=0`) → DirectDraw Flip on a 2-buffer chain**; windowed
  (`[0x61D824]==0`) → full-frame Blt back→front (inherently flicker-safe). The 2-buffer flip is the
  root of the whole flicker class.

## 2. The dirty-rect list — the real carrier of 2D pixels to the buffer

- **`Card_UpdateOverlays_` (0x58DA40) → `sub_58D800`** walks the list head **`[0x005F0C80]`**; for each
  **type-1 node with count>0** it blits that node's rect **canvas `[0x5D23F0]` → back buffer**
  (scaled by `[0x5F0CA4]`), then **`count -= 1`**. This runs **unconditionally** in the world-active
  present (only `Card_UpdateRects_` is gated, by `[0x5F0C94]`).
- **Node** (pool `0xB22F10`, stride 0x24): `+0x00` next, `+0x04` prev, **`+0x08` blit-count**
  ("frames left to blit"), `+0x0C` type(1=rect), **`+0x14/18/1C/20` = X/Y/W/H**.
- **`[0x005F0CD0]` = blit-count selector.** `Card_MakeCardOverlayRects_` (0x58DEA8) sets a new node's count =
  `([0x5F0CD0]!=0)+1` → **1 or 2**.
- **2-buffer coherence:** a rect is stable across the Flip only if it lands on **both** VRAM surfaces:
  either **count=2** (blits this-frame's back AND next-frame's back) **or** re-registered **every
  frame** (count=1 alternates buffers; identical content ⇒ looks stable).
- **`Card_OverlayArea_` (0x0058DEF4) → `Card_MakeCardOverlayRects_` (0x0058DEA8):** add a raw type-1
  node with an EXACT (X,Y,W,H) — `__stdcall(X,Y,W,H)`, `ret 0x10` (callee cleans 4 args), preserves
  ebx/ecx/edx/esi, clobbers eax; NULL-safe (pool-full → skips, no crash). **This is the only way to
  register an arbitrary rectangle.**

## 3. ⚠ `Screen_UpdateArea_` (0x00424160) is PANEL/CLIP based — NOT an arbitrary rect

This burned four builds. `Screen_UpdateArea_(X,Y,W,H)` (stdcall, ret 0x10) does one of two things
depending on `[0x5D27CC]`/`[0x5D23FC]`/`[0x5D2400]`:
- **Panel path** → `Card_MakeCardRects_` (0x58DE78) → `sub_58DCC0`: AABB-tests the rect against **4
  predefined panels** at `0xB0AB00` (stride 0x10, defined once @init caller 0x58A1E3) and only sets
  per-panel dirty flags `[0x5F0D20 + i*4]`. In the present `sub_58DDA4` turns each flagged panel into a
  **whole-panel count=2 rect** (@0x58DDC5 `mov [eax+8],2`). The panels tile the screen:
  **P0=(0,0,100,480) P1=(100,374,540,480) P2=(540,0,640,480) P3=(100,0,540,374)**.
- **Clip path** → `Screen_PartitionArea_` (0x423E64): **clips** the rect against a per-screen partition table
  `[0x5D2408 + idx*0x10]` (populated by `Screen_Update_` 0x423A48) and blits only the clipped remainder.
- **Consequence:** calling it for an arrow in a gap/margin is frequently a **NO-OP** — the clip path
  clips it to nothing (the gap lies outside every partition entry), or the panel path just flags a
  panel the screen isn't reblitting. That is why v11/v13/v14 arrows never actually reached the buffer.

## 4. Force-full-present levers

- `[0x00617974]=1`: forces the present to RUN; it does NOT change which buffer gets a rect. On the
  skill screen the present already runs each frame → this alone fixes nothing there. (It DOES fix
  idle/alt-tab black screens — doc 24.)
- **`[0x005F0CE0]=1`:** fires a full back→front Blt @0x58E476 inside the present (before EndScene) —
  copies the whole composited back buffer to the front, so after the Flip both surfaces match.
  **Works fullscreen** (it's inside the present, not in EndScene). But **insufficient alone**: the
  arrow still needs a canvas→back blit (a rect node) to be ON the back buffer first.
- **Do NOT register a full-canvas (0,0,640,480) rect on a world-active screen** — `Card_UpdateOverlays_`
  runs AFTER `BSP_D3DWaterDraw_`, so a full-canvas blit overwrites the live 3D with the stale canvas
  (frozen/black 3D). Full-canvas rects are safe only on 2D-only screens.

## 5. How the skill panel renders (the thing that does NOT flicker)

- `ChooseSkillReq_` (0x00444DDC), called every frame from `ChooseSkill_` @0x445328, draws straight to
  the canvas and **registers NO dirty rect itself** (verified — no partition/MakeRects call in it):
  backdrop opaque blit `[0x6BA4BC]` (cached by `InnOvlydrop_` 0x44068C) ≈(100,136); per-cell FillArea
  highlight + `Text_FGSTR_` (font 6) name + meter bitmap + level FillArea/`Font_StrWidth_`; one
  `SetMField_` (0x43A830) click hotspot per cell. Geometry: cols X=0x73(115)/0xFE(254),
  each 0x7B(123) wide (col right edges 238 / 377); rows Y=row·0x11+0xB6 (182…349). Count cap patched
  0x14→0x20 @0x35297/0x352C7.
- Stat fields (`SetPcstBookFields_` 0x43B67C @0x44530B) DO register every frame via
  `Screen_UpdateArea_` @0x43B720 (count=1), Y≈88, X 108…278.
- So the cells' carrier is NOT in `ChooseSkillReq_`; it's external (panel/persistence), bounded to the
  drawn columns — and it does NOT extend to the inter-column gap (X238–254) or right margin (X377+).

## 6. The flicker case study — every build and why it failed

| Build | Approach | Result / why |
|---|---|---|
| v6 | FillArea in ChooseSkillReq_ tail (Cave C), no register, [0x617974]=1 on scroll | flicker — reaches a buffer only on incidental broad repaints |
| v9 | late-draw @0x445C04, no register | flicker — same, and 0x445C04 precedes the no-op present |
| v10 | late-draw + `Card_OverlayArea_` count=2 | flicker — right call, but @0x445C04 the following present is the **no-op** one |
| v11 | early (Cave C) + `Screen_UpdateArea_`, right margin X380 | flicker — `Screen_UpdateArea_` clips/no-ops at the margin |
| v13 | v11 narrow bars X380 | flicker — same no-op |
| v14 | v11 in inter-column gap X242 (inside panel) | flicker — same no-op; DISPROVED "position/gap" theory |
| **v15** | **early (Cave C) + `Card_OverlayArea_` count=2**, right edge | **STILL FLICKERS** — the "correct" mechanism per the trace, yet no good |
| **v16** | v15, but both rectangles are registered first and both hotspots after | **no flicker** |

Why the order matters was never fully explained, but it holds. Register all the rectangles while `[0x5F0CD0]` is 1, set it back
to 0, and only then call `SetMField_`.

## 8. Address reference
present `Card_CompleteScene_` 0x58E3CC; world-active flag `[0x5F0C8C]` set 0x58BC39 / clr
0x58E4F2; `Card_InitScene_` 0x58BBD0; `BSP_D3DWaterDraw_` 0x455210; `Card_UpdateRects_` 0x58DA10;
`Card_UpdateOverlays_` 0x58DA40 → blit `sub_58D800`; `Card_BlitSnapshot_` 0x58D920; `Card_RenderScene_`
0x58BC5C; full-blit gate `[0x5F0CE0]` @0x58E476; scale `[0x5F0CA4]`. dirty list head `[0x5F0C80]`;
node pool 0xB22F10; count sel `[0x5F0CD0]`; `Card_MakeCardOverlayRects_` 0x58DEA8 / `Card_OverlayArea_`
0x58DEF4. `Screen_UpdateArea_` 0x424160 → panel `Card_MakeCardRects_` 0x58DE78 / `sub_58DCC0`
(panels @0xB0AB00, flags @0x5F0D20, panel→count2 @0x58DDA4/0x58DDC5) or clip `Screen_PartitionArea_` 0x423E64
(table @0x5D2408). canvas `[0x5D23F0]`; FillArea 0x447DD0; blit 0x44B660/0x44B734; Text_FGSTR_ 0x425114;
fullscreen flag `[0x61D824]`. `ChooseSkillReq_` 0x444DDC; `ChooseSkill_` 0x445124 (ChooseSkillReq_ call
0x445328); `SetPcstBookFields_` 0x43B67C (partition 0x43B720); `D6StatusUpdateWorldView_` 0x48D3A4
(partition 0x48D432 / present 0x48D445). ecx=1 review callers of ChooseSkillReq_: `PCCRDrawScreen_` 0x43D1FC
(call 0x43D3AD), `PCLevelUpBuild_` 0x446488 (call 0x4466CE); interactive `ChooseSkill_` (0x445328,
ecx=stack ptr). BMP loader (config path fails mid-frame) `LoadBMP` 0x44E470; adown strings
"config/adown_up.BMP" 0x5C3878 / "config/adown_dn.BMP" 0x5C3864.
