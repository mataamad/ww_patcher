# Render glitch / black-screen / section-buffering — root-cause evidence

Reverse-engineered addresses (HP-1.00 VAs; GOG hotfix2 is byte-identical at these
sites per prior work). Companion to `analysis/save-load/notes/render-present-pipeline.md`,
which first mapped the present. This note adds the **fullscreen Flip path**, the
**dirty-rect buffer-count model**, and the **bundled DirectDraw→D3D9 wrapper**, which
together explain the artifacts. **A full address/function/global/struct/vtable table lives in
`render-module-reference.md` (same dir) — consult it for anything named here.**

## The surface model (3 surfaces + a scaled 640×480 canvas)
- `[0x005D23F0]` **canvas** — CPU-drawn 2D surface, RGB565, 640×480 (the HUD/UI/text).
- `[0x00B2AD2C]` **back buffer** — video surface; 3D renders here, 2D overlay composited here.
- `[0x00B2AD28]` **front / primary** — the visible surface (flip chain front).
- `[0x00B2AD1C]` **the Direct3D device** object (`+4` = the COM interface); used by every
  `Card_*` 3D draw, `Card_InitScene_`, fog, etc.
- `[0x005F0CA4]` **global render-scale factor** — the 640×480 base is scaled up to the actual
  display mode (owner: 1024×768 → ×1.6). Used in BOTH camera projection (`Camera_UpdateFrustum_`,
  `Camera_Init_`) and 2D overlay placement (`Card_BlitSnapshot_`).

## The present has TWO paths — `Card_RenderScene_` @ 0x0058BC5C
Selected by **`[0x0061D824]`** (set once by `Screen_Open_` @0x4238BC; the windowed/fullscreen flag):

- **`[0x61D824]==0` → WINDOWED (GDI/blit).** `GetDC`/`GetClientRect`/`ClientToScreen`
  (USER32) compute the window rect, then **Blt** (surface vtable **+0x14**) back→front with a
  full dest rect, `dwFlags=0x01000000` (DDBLT_WAIT). **A full-frame copy every frame** — no
  flip chain. On `0x887601C2` (DDERR_SURFACELOST) it calls **+0x6C** (Restore) on
  `[0xB2AD28]/[0xB2AD2C]/[0xB2AD30]`.
- **`[0x61D824]!=0` → FULLSCREEN (page flip).** `push 9; push 0; push [0xB2AD28];
  call [edx+0x2C]` = **IDirectDrawSurface::Flip(override=0, flags=9)** on the primary. Same
  SURFACELOST→Restore handling. This is a classic exclusive-fullscreen **2-buffer flip chain**.

## The 2D overlay is composited by DIRTY RECTANGLES (2-buffer assumption)
Present = `Card_CompleteScene_` @ 0x0058E3CC:
1. `if [0x5F0C8C]` (world active) → `BSP_D3DWaterDraw_` (0x455210) **fully re-renders the 3D
   viewport** into the back buffer every frame.
2. `Card_UpdateRects_` / `Card_UpdateOverlays_` / `Card_BlitSnapshot_([0x5F0CD4])` composite the
   2D canvas overlay into the back buffer — **Blt with `dwFlags=0x01008000`
   (DDBLT_WAIT | DDBLT_KEYSRC)**, i.e. source-color-keyed (transparent over the 3D hole),
   **scaled by `[0x5F0CA4]`**.
3. `if [0x5F0CE0]` → full back→front Blt (only on whole-screen changes; see writers below).
4. `Card_RenderScene_` → the Flip (or windowed Blt).

**The dirty-rect list** (head `[0x5F0C80]`, entries stride 0x24 in the `0xB22F10` pool):
- `Card_MakeCardOverlayRects_` @0x58DEA8 adds a rect and sets its **blit-count `+0x08 = ([0x5F0CD0]!=0)+1`
  → 1 or 2.**
- `Card_UpdateOverlays_`/`Card_UpdateRects_` blit each live rect once per frame and **decrement the
  count**, retiring it at 0.
- **`[0x5F0CD0]`** (the 1-vs-2 selector) is set to 1 only *transiently* by `CheckPartyWipe_`
  (@0x494435, around a `D6WarnSpoke_` redraw) and `Cmd_Pause_`; **default 0 → count=1.**

→ **A changed 2D element is blitted to only 1 buffer (2 for message-window redraws).** This is
correct only for a **2-buffer** flip chain (blit to "both" over consecutive frames). It has NO
margin for a 3-buffer chain.

## Presents are GATED by the dirty flag `[0x00617974]`
Each screen loop: `if ([0x617974]) { redraw; Card_CompleteScene_(); [0x617974]=0 }`
(50 writers; gates at gate-Deep6Smit 0x4D355D, Deep6Town_ 0x4FF59C,
SaveRestore_Display_ 0x583416, …). **If nothing marks dirty, no present happens at all** — the
documented "screen stays black after alt-tab until you hover a button" (hover dirties that
button's rect).

## THE KEY EXTERNAL FACT — a bundled DirectDraw→Direct3D9 wrapper
- deep6.exe imports only **`DirectDrawCreate` + `DirectDrawEnumerateA`** from `DDRAW.dll`.
- The game folder ships **`ddraw.dll` = 1,282,048 bytes** (NOT the ~280 KB Windows stub).
  Version resource: FileDescription/ProductName = **"DirectDraw/Direct3D"**, FileVersion
  **0.0.0.0**, and it **imports `d3d9.dll`.** → a custom/community **DirectDraw+Direct3D →
  Direct3D 9 wrapper** (NOT dgVoodoo2 / DDrawCompat / cnc-ddraw / DxWnd — none of their
  signatures are present).
- App-dir DLL search order loads THIS local ddraw.dll (ddraw is not a protected KnownDLL). So
  **every surface `Blt`/`Flip`/`CreateSurface`/`SetDisplayMode` the game issues is serviced by
  this D3D9 shim**, not by real hardware DirectDraw.

## Why it glitches now but not on XP 1.0b
- **XP (real hardware DirectDraw):** the exclusive-fullscreen flip chain had exactly the buffers
  the game requested; flips were immediate and deterministic; dirty-rect "blit to both buffers"
  math matched reality. No artifacts.
- **Win11 (via the D3D9 ddraw wrapper + DWM):** DirectDraw exclusive fullscreen is emulated on a
  D3D9 swap chain composited by DWM. Buffer count / flip timing / present semantics differ from a
  real 2-surface chain. Regions updated only by dirty-rects (count 1–2), or never marked dirty,
  show **stale or black content in the buffer(s) the wrapper cycles to** → section glitches,
  black bands, "buffering." A whole-screen dirty event (menu, message window with `[0x5F0CD0]=1`,
  scene transition, `[0x5F0CE0]` writers: ReturnToTown_, ConFig_Display_, PCSpellBook_,
  LoadSpellPage_, PCInventory_) refreshes everything → the **"periodic full re-render"**
  the owner observes. This exactly matches the report.

## Fix levers (addresses)
- **Force a present every frame:** `mov dword [0x00617974], 1` on a per-frame hook
  (CheckPartyWipe_ @0x4943B0 is the established hook). Kills idle/no-present black screens.
- **Force a full front update every frame:** `mov dword [0x005F0CE0], 1` each frame → the full
  back→front Blt in `Card_CompleteScene_` runs unconditionally (belt for the Flip).
- **Widen the dirty-rect blit count:** force `[0x5F0CD0]` nonzero, or change the `+1` in
  `Card_MakeCardOverlayRects_` @0x58DEC5 so every rect lands in ≥3 buffers.
- **Force windowed (full-frame Blt path):** force `[0x0061D824]=0` — Path A copies the whole
  frame every present, immune to flip-chain staleness (but 640×480 base ⇒ pair with wrapper
  upscale).
- **Built-in levers to investigate:** `_s_NumTWater`, `_gServer`, the Hardware/Software
  renderer switch (`Card_Init_DD_D3D_` @0x58A154), `config.c` (source path `D:\d6\work\config.c`).

## Simplest robust remedy (no exe patch)
Replace the mediocre bundled wrapper with a maintained one that presents full frames correctly:
**dgVoodoo2** (wraps DirectDraw + Direct3D ≤7 — the game uses `IID_IDirectDrawSurface4`, DX6/7 —
onto D3D11/12; forces correct flip-model fullscreen + upscaling) or **DDrawCompat**. Rename the
current `ddraw.dll` aside and drop the replacement in; fully reversible.
