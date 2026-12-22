# Wizards & Warriors — rendering subsystem reference (addresses, functions, globals)

Symbol/address/global reference for the DEEP6 render + present path, built while
root-causing the graphics glitch (doc 24). HP-1.00 VAs (GOG hotfix2 byte-identical at
the sites checked). Companion to the narrative `root-cause.md` and the earlier
`analysis/save-load/notes/render-present-pipeline.md`.

**Confidence legend:** `[V]` verified by reading the disassembly this session ·
`[I]` inferred from the recovered symbol name + call context / partial disasm (treat as a
strong hypothesis, confirm before relying on it) · `[X]` DirectX/Win32 fact (standard SDK).

---

## 1. The DirectDraw / Direct3D object model (globals)

| Global | Role | Conf |
|---|---|---|
| `[0x00B2AD1C]` | **The "Card" object.** `+0x04` = the Direct3D **device** COM interface (every 3D draw does `mov eax,[0xB2AD1C]; mov eax,[eax+4]; …call [vtbl]`). `+0x11D4/+0x11E0` etc. hold sub-objects (see §4). | V |
| `[0x00B2AD28]` | **Front / primary surface** (visible). Dest of the present Blt; `Flip`'d in fullscreen. Also used by movie playback (`BinkVid_Play_`). | V |
| `[0x00B2AD2C]` | **Back buffer.** 3D renders here; the 2D overlay is composited here; source of every present Blt. | V |
| `[0x00B2AD30]` | **Third flip-chain surface** (Z-buffer or a 2nd attached back buffer) — `Restore`'d alongside 28/2C on SURFACELOST; touched by `Card_FetchZBufAdr_`. | I |
| `[0x00B2AD34]` | Small toggle/counter near the mouse draw in `Card_RenderScene_` (`eax = 1 - [0xB2AD34]`). | I |
| `[0x005D23F0]` | **Canvas surface** — the CPU-drawn 2D surface (RGB565, 640×480). All UI/HUD/text `D6_Canvas_*` draws land here; `+0x18`=pitch, `+0x34`=base pixel ptr (from the save-load work). `[0x5D23F4]` = a 2nd canvas/scratch. | V |
| `[0x005D2188]` | **Main window HWND** (written by `InitInstance_` 0x439…; read by `Screen_*` + `Card_RenderScene_`'s windowed blit). | V |
| `[0x005F0CE8]` | Aux present-dest surface used for the **scaled/letterbox** path (`Card_RenderScene_` [0x5F0C98] block) and movies; released in the DD reset. | V |

## 2. Present / render control-flag globals (the `0x5F0Cxx` cluster + friends)

| Global | Meaning | Set by / Read by | Conf |
|---|---|---|---|
| `[0x00617974]` | **Present "dirty" gate.** `if(set){ redraw; Card_CompleteScene_(); =0 }`. ~50 writers. Governs **static UI / shop / guild / level-up / blocked-input / post-alt-tab** screens. **NOT** the wilderness (that presents every frame). Set=1 to force a present. | writers: many `NetMsg_*`, `Network_Receive_`, `Set*ButtFields_`… ; gate-reads: `Deep6Smit_` 0x4D355D, shop/guild/temple `*Req_`, `Deep6Town_`, `SaveRestore_Display_` | V |
| `[0x005F0C8C]` | **World-active** (a 3D scene exists this frame). Set=1 by `Card_InitScene_` at scene start; **cleared by the present** at 0x58E4F2. Gates `BSP_D3DWaterDraw_` (the full 3D re-render) inside the present. | Card_InitScene_ / present / MapObj_Map_ | V |
| `[0x005F0C88]` | **Hardware/Direct3D active** flag. Set nonzero when `CC_Init_DirectDraw_` succeeds; 0 = software fallback. **Gates the wilderness present** in `D6StatusUpdateWorldView_` (0x48D437). | Card_Init_DD_D3D_ / Screen_Open_ / D6StatusUpdateWorldView_ | V |
| `[0x005F0CD0]` | **Dirty-rect blit-count selector.** `Card_MakeCardOverlayRects_` sets each new rect's count = `([0x5F0CD0]!=0)+1` → **1 (default) or 2**. Set to 1 only transiently by `CheckPartyWipe_` (message-window redraw) & `Cmd_Pause_`. This is the **2-buffer assumption** (blit changed rects to "both" buffers). | CheckPartyWipe_ 0x494435 / Cmd_Pause_ / read by MakeCardRects_ + Msg window code | V |
| `[0x005F0CE0]` | **Full back→front Blt gate** inside `Card_CompleteScene_` (0x58E476). Set on whole-screen changes. | writers: ReturnToTown_, ConFig_Display_, PCSpellBook_, LoadSpellPage_, PCInventory_, Cmd_Pause_ ; read+cleared in present | V |
| `[0x005F0C90]` | Second flip gate in the present (0x58E4A9). **Only ever read, never written** ⇒ effectively always 0 ⇒ that Blt is dead code. | present only | V |
| `[0x005F0C94]` | Snapshot-Blt gate (`if >=0` → `Card_UpdateRects_`) in the present. | present | V |
| `[0x005F0C98]` | **Scaled/letterbox present mode** (1 or 2 = orientation). Selects the `Card_RenderScene_` scaled-Blt block. Set by config/save screens (`ConFig_Display_`, `SaveRestore_Display_`); read by `Card_RenderScene_` + `Card_UnderwaterDraw_`. | ConFig_Display_ / SaveRestore_Display_ | I |
| `[0x005F0C9C]` | Letterbox/scaled-Blt countdown (decremented in the `Card_RenderScene_` block). | Card_RenderScene_ | I |
| `[0x005F0CA4]` | **Global render-scale factor** (float). 640×480 base → actual display mode (owner 1024×768 ⇒ ×1.6). Used in BOTH camera projection (`Camera_UpdateFrustum_`, `Camera_Init_`, `Camera_InitZBuf_`) and 2D overlay placement (`Card_BlitSnapshot_`). | 69 read sites | V |
| `[0x005F0CD4]` | **Current 2D-overlay descriptor** passed to `Card_BlitSnapshot_` each present. Set by whichever HUD element needs compositing. Struct: `+0x0C`=type, `+0x10`=X,`+0x14`=Y (scaled). | writers: PCUpdateCheck_, PCBox_, EventMovie_, BinkVid_Play_ ; read by present | V |
| `[0x005F0CD8]` | **Mouse-draw-in-progress guard** — `Card_BlitSnapshot_`/`Card_RenderScene_` skip if set (avoid compositing mid mouse-cursor draw). | Card_RenderScene_ (=0 at 0x58BD52) | I |
| `[0x005F0C80]` | **Overlay dirty-rect list HEAD.** Node stride 0x24 in pool `0xB22F10` (256 slots). | Card_NewCardRect_ / Blit/UpdateRects | V |
| `[0x005F0C84]` | Overlay list tail / allocation cursor. | Card_NewCardRect_ | V |
| `[0x0061D824]` | **Windowed(0) / fullscreen(≠0) flag.** Selects `Card_RenderScene_` Path A (windowed Blt) vs Path B (fullscreen Flip); also read by `GetMouseButton_` (DirectInput exclusivity), `Screen_*`, `BinkVid_Play_`. | set by Screen_Open_ 0x4238BC | V |
| `[0x005D21D4]` | Pixel-format mode selector: `==0x22B` ⇒ RGB555 (R=0x7C00,G=0x3E0), else RGB565 (R=0xF800,G=0x7E0,B=0x1F). | ScreenMakeBMI_ / Screen_GetPixelDepth_ | V |

## 3. Struct layouts

**Overlay dirty-rect node** (pool base `0xB22F10`, stride `0x24`, ≤256 entries):
```
+0x00 next     +0x04 prev     +0x08 blit-count (frames left to blit; MakeCardRects sets 1 or 2)
+0x0C type     (0 = snapshot -> Card_UpdateRects_ ; 1 = rect -> Card_UpdateOverlays_)
+0x14 X  +0x18 Y  +0x1C W  +0x20 H     (canvas-space; scaled by [0x5F0CA4] at blit)
```
**Pixel-format / DDSURFACEDESC builder** (`ScreenMakeBMI_` 0x4236C4, dest = struct at eax):
```
+0x00 dwSize=0x28  +0x04/+0x08 W/H (from [0x61D768]/[0x61D76C])  +0x0C bpp-ish=1  +0x0E =0x10(16)
+0x10 =3  +0x28 R-mask  +0x2C G-mask  +0x30 B-mask=0x1F      (RGB555 vs RGB565 per [0x5D21D4])
```
**Card object** (`[0xB2AD1C]`, and the copy at `0xB29B48` used by CC_*): `+0x04` D3D device,
`+0xD90` the **IDirectDraw object**, `+0x11E0` the **primary surface**, `+0x11D4` device/enum
sub-object, `+0xD84/+0xD88/+0xD98` mode/coop bookkeeping. `[I]`

## 4. COM vtable offsets used (so call sites are readable)

**IDirectDrawSurface(4)** — `mov edx,[surf]; call [edx+N]`:
`+0x08` Release · `+0x14` **Blt** · `+0x1C` BltFast · `+0x2C` **Flip** · `+0x44` GetDC ·
`+0x54` GetPixelFormat · `+0x58` GetSurfaceDesc · `+0x64` Lock · `+0x6C` **Restore** · `+0x80` Unlock. `[X]`

**IDirectDraw(4)** — on `[card+0xD90]`: `+0x08` Release · `+0x18` CreateSurface ·
`+0x50` **SetCooperativeLevel** (0x11=EXCL|FS, 0x8=NORMAL — confirmed in CC_SetCoopLevel_) ·
`+0x54` SetDisplayMode. `[X]`/`[V]`

**Direct3D device** — on `[card+0x04]`: the present calls `[dev+0x28]` (scene/execute) — exact
method version-dependent. `[I]`

## 5. DirectX constants seen in the code

`DDBLT_WAIT` 0x01000000 · `DDBLT_KEYSRC` 0x00008000 (overlay blit uses `0x01008000` = both) ·
`DDFLIP` flags = `9` (WAIT|…) · `DDSCL_FULLSCREEN` 0x1, `DDSCL_NORMAL` 0x8, `DDSCL_EXCLUSIVE` 0x10
(fullscreen coop = `0x11`) · `DDERR_SURFACELOST` = `0x887601C2` (→ Restore path). `[X]/[V]`

## 6. Function reference

### Present / compositing (module 0xB6 "Card")
| VA | Symbol | What it does | Conf |
|---|---|---|---|
| 0x0058E3CC | `Card_CompleteScene_` | **The per-frame present orchestrator.** If world-active: `BSP_D3DWaterDraw_` (full 3D re-render) → water/sprite alpha → `[dev+0x28]` → snapshot/updateRects/**BlitOverlay**/NewCardRect → optional full back→front Blt (`[0x5F0CE0]`) → `Card_RenderScene_`. Clears `[0x5F0C8C]` at the end. | V |
| 0x0058BC5C | `Card_RenderScene_` | **The actual present.** Path A (`[0x61D824]==0`, windowed): `GetDC/GetClientRect/ClientToScreen` → full-frame **Blt** back→front to the window rect. Path B (fullscreen): **Flip** primary (`[dev+0x2C]`, flags 9). Both handle `DDERR_SURFACELOST`→Restore(28/2C/30). Middle block (`[0x5F0C98]`) = scaled/letterbox Blt back→`[0x5F0CE8]`. | V |
| 0x0058D920 | `Card_BlitSnapshot_` | Blt the **current 2D overlay** (`[0x5F0CD4]`) canvas→back buffer, **scaled** by `[0x5F0CA4]`, **source-color-keyed** (`0x01008000`). Skips if desc null / type 0 / mouse-guard `[0x5F0CD8]`. | V |
| 0x0058DA40 | `Card_UpdateOverlays_` | Walk the overlay list; for type-1 rects with count>0: `sub_58D800` (blit) then `-= count`. | V |
| 0x0058DA10 | `Card_UpdateRects_` | Walk the list; for type-0 snapshots with count>0: `sub_58D6E0` then `dec count`. | V |
| 0x0058DA70 | `Card_NewCardRect_` | Allocate/link an overlay node from the `0xB22F10` pool; maintain head/tail. | V |
| 0x0058DEA8 | `Card_MakeCardOverlayRects_` | **Add a dirty rect**: count = `([0x5F0CD0]!=0)+1`, type=1, X/Y/W/H from args (stdcall ret 0x10). | V |
| 0x0058DE78 | `Card_MakeCardRects_` | Wrapper → `sub_58DCC0` with 5 args (panel/rect conversion). | I |
| 0x0058BBD0 | `Card_InitScene_` | Sets `[0x5F0C8C]=1` (world active) + clears the 3D buffers via the device. | V |
| 0x0058E970 | `Card_FlushWCache_` | Thunk → 0x5958A4. | I |
| 0x0058FF9C | `Card_RPal_Init_` | Reads 0x200 bytes from `0xB0AB40`; clears `[0x5F0D18]`. | I |
| 0x0058A154 | `Card_Init_DD_D3D_` | HW init: try `CC_Init_DirectDraw_`; on fail set `[0x5F0C88]=0` (software) + `ConfigGamma_Load_`; on success finish D3D setup. | V |
| 0x0058A1F4 | `Card_Destroy_DD_D3D_` | the DD/D3D **teardown/reset** — Release()s all surfaces/caches, zeroes the Card fields, logs each step. | V |

### DirectDraw/Direct3D setup (module 0xB7 "CC")
| VA | Symbol | What it does | Conf |
|---|---|---|---|
| 0x005920EC | `CC_CheckForD3D_` | Orchestrates device enumeration/selection + z-buffer; releases on failure. | V |
| 0x00591DA8 | `CC_Init_DirectDraw_` | **Render-target creation pipeline**: enum devices → create DDraw obj → pick/verify display mode → `CC_SetCoopLevel_` → z-buffer → texture formats → `CC_CreateViewport_`. | V |
| 0x00590790 | `CC_SetCoopLevel_` | `SetCooperativeLevel(0x11 excl-FS / 0x8 windowed)` (+0x50) then set the mode; stores mode handle in `card+0xD98`. | V |
| 0x005909A0 | `CC_ScreenGetPixelDepth_` | `GetPixelFormat` (+0x54) on the primary + count R/G/B mask bits → pack bit-depths. Returns 0x235 on failure. | V |
| 0x005922FC | `CC_SetForMovie_` | `Lock`(+0x64)/read/`Unlock`(+0x80) the primary — probes D3D capability. | I |
| 0x0042364C-ish | `Screen_GetPixelDepth_` / fn@0x42374F | **GDI/DIB windowed** setup — `CreateDIBSection`, `GetDC`, `ShowCursor`, window rect. | V |
| 0x00423830 | `Screen_Open_` | Decides + stores `[0x61D824]` (windowed/fullscreen); branches to DDraw vs GDI init. | V |
| 0x004236C4 | `ScreenMakeBMI_` | Build the DDSURFACEDESC/pixel-format struct (RGB555/565 per `[0x5D21D4]`). | V |
| 0x0048D3A4 | `D6StatusUpdateWorldView_` | **Wilderness present** — presents the world view **every frame**, gated only by `[0x5F0C88]` (hardware). Not `[0x617974]`. | V |
| 0x0056E070 | `ConfigGamma_Load_` | Load the config file (fopen `[0x5CE758]`) → graphics/sound/keyboard/game option structs (`0xAC76D8`/`0xAC7748`/`0xAC86AC`). | V |
| 0x0056E2F4 | `DrawSliderBoxData_` | Load/apply gamma (`_gDefaultPal16`, `_g_GammaVal`). | I |

### Config / detail globals (data symbols; addresses not recovered by the code-symbol tool)
`_s_NumTWater` (duplicate-back-buffer toggle), `_g_CardResScale`, `_gDefaultPal16`,
`_gExpressLoadFlag`, `_gNoMIPMapping`, `_gNoHighDetail`, `_gServer`, `_g_CardDupBackBuffer`.
In-game **Config→Graphics** screen: `ConFig_Draw_Game_`, `ConFig_SetMFields_Game_`,
`ConFig_Display_`, `_gKeyList`. Texture filtering: `Plasma_Filter_`, `DiscreteDerivative_`. `[I]`

## 7. Per-frame present call graph (fullscreen, world active)
```
world loop
  └─ D6StatusUpdateWorldView_ (0x48D3A4)   [if [0x5F0C88] hardware]
       └─ Card_CompleteScene_ (0x58E3CC)
            ├─ BSP_D3DWaterDraw_ (0x455210)          full 3D re-render -> back buffer [0xB2AD2C]
            ├─ Card_UpdateRects_ / Card_UpdateOverlays_   dirty-rect 2D (count 1..2)
            ├─ Card_BlitSnapshot_ ([0x5F0CD4])        scaled, color-keyed canvas overlay -> back
            ├─ (if [0x5F0CE0]) Blt back -> front [0xB2AD28]
            └─ Card_RenderScene_ (0x58BC5C)
                 ├─ [0x61D824]==0  windowed: Blt back -> front @ window rect (FULL FRAME)
                 └─ [0x61D824]!=0  fullscreen: Flip primary  (+0x2C)   <-- the fragile path
```

## 7a. Window / message / focus layer (alt-tab) — module 0x10
**Symbol names here are scrambled** (verify by behaviour):
| VA | Recovered name | ACTUAL role | Conf |
|---|---|---|---|
| 0x0043934C | `InitInstance_` | **Window + DirectDraw setup** — `CC_CheckForD3D_`, `ConfigGamma_Load_`, `RegisterClass`(cs:0xD80344), `CreateWindowEx`(cs:0xD80318, CW_USEDEFAULT ×3), Show/Update; registers `lpfnWndProc = 0x4391E4`. Called once by `_WinMain@16` 0x439197. | V |
| 0x004391E4 | `_WndProc@16` | **The real WndProc** (message callback). Args: `ebx`=hwnd `eax`=msg `ecx`=wParam `edx`=lParam. Handles WM_CREATE(1)→store HWND+post 0x414, WM_DESTROY(2)→PostQuitMessage, WM_SETCURSOR(0x20), WM_KEYDOWN(0x100)→`ProcessKeyStroke_`, WM_MOUSEMOVE(0x200)→store x/y to `[0x61D910]/[0x61D914]`, custom 0x414/0x219→SetWindowPos. **Everything else → `DefWindowProc` (cs:0xD8031C)** — so **WM_ACTIVATEAPP(0x1C)/WM_ACTIVATE(0x06)/WM_PAINT(0x0F)/WM_SETFOCUS(0x07) are NOT handled ⇒ no alt-tab / focus-regain recovery.** | V |
| 0x00438BB0 | `InitSystem_` | Part of the one-time window/init sequence (calls `Screen_Open_`, a GDI thunk). NOT the per-frame pump. | I |
| 0x00589A84 | `CheckDialogQueue_` | **Per-frame tick of every town-service / dialogue screen** (41 callers: Deep6Bank_, all `*GUILDReq_`, Shop2ScrollDialog_, Deep6Temple_, Deep6Tavern_, Deep6Smit_, …). Prologue `53 51 52 56 57 55`. Hook target for the menu present-fix (set `[0x617974]=1`). **NOT** called by SR/save, skill/spell pick, level-up, char-sheet, or the wilderness. | V |
| 0x004D2A44 | `Deep6Smit_` | Blocked-input (dialogue-lock) per-frame handler; redraw+present block at 0x4D3544–0x4D3587 (calls CheckDialogQueue_, LexiRefresh_, Screen_Update_, then the present gated by `[0x5F0C88]`). | V |

**Alt-tab-relevant globals:** `[0x5D218C]` = fullscreen/exclusive flag (WndProc hides cursor / repositions window / eats WM_SETCURSOR when set; written by `ParseCommandLine_`). `[0x5D21C8]` = keystroke-enable gate (WM_KEYDOWN). `[0x61D910]/[0x61D914]` = last mouse x/y from WM_MOUSEMOVE. `[0x5D21A0]` = a stored HWND copy.

**Surface-loss handling** (`Card_RenderScene_`): after the Blt/Flip returns `DDERR_SURFACELOST`
(0x887601C2) it calls `Restore` (surface vtable **+0x6C**) on `[0xB2AD28]/[0xB2AD2C]/[0xB2AD30]`
(Path A @0x58BD2A–0x58BD4B, Path B @0x58BEDC–0x58BEF2) — but does **not** re-render/re-present in the
same call, so recovery needs a *second* present next frame (⇒ menus that don't re-dirty stay black).

## 8. IAT thunks used by the render/window path (cs:[…])
`0xD80288` GDI32!CreateDIBSection · `0xD80314` USER32!ClientToScreen · `0xD80330` USER32!GetClientRect ·
`0xD80334` USER32!GetDC · `0xD80364` USER32!ShowCursor. Game imports **only** `DirectDrawCreate` +
`DirectDrawEnumerateA` from `DDRAW.dll` (⇒ the app-folder wrapper is what services all surface COM). `[V]`

---

## 9. Alt-tab / resolution-switch pain — improvement options

**The core problem.** The game runs **DirectDraw exclusive-fullscreen with a real display-mode
switch**: `CC_SetCoopLevel_` (0x590790) does `SetCooperativeLevel(0x11 = EXCL|FS)` (+0x50) then
`SetDisplayMode` (+0x54). So every alt-tab forces a full display-mode change out to the desktop and
back — that is the slow flicker — and on the way back DirectDraw reports **surface loss**
(`DDERR_SURFACELOST` 0x887601C2). Two engine gaps make the aftermath worse:

- The WndProc at 0x4391E4 (§7a) handles none of `WM_ACTIVATEAPP(0x1C)`/`WM_ACTIVATE(0x06)`/
  `WM_SETFOCUS(0x07)`/`WM_PAINT(0x0F)` — all fall through to `DefWindowProc` ⇒ **no focus-regain
  recovery hook exists**.
- `Card_RenderScene_` (0x58BC5C) *does* `Restore` the surfaces on `DDERR_SURFACELOST` (Path A
  @0x58BD2A, Path B @0x58BEDC) but **never re-renders/re-presents in the same call** (§7a) ⇒ any
  dirty-gated screen (menus that don't re-dirty) stays black until something else forces a present.

### Options, in bang-for-buck order

**Option 1 — Drop in a DirectDraw wrapper (zero exe patching). Try this first.**
The game imports only `DirectDrawCreate` + `DirectDrawEnumerateA` from `DDRAW.dll`, and the
app-folder `ddraw.dll` already services all surface COM (§8). Replacing it with **dgVoodoo2** or
**DDrawCompat** makes the wrapper present into a borderless desktop window — **no real mode switch**,
and the wrapper handles surface-loss/alt-tab itself. Universal (covers *every* screen, incl. the
save screen, level-up and character sheet). Described in doc 24; **not tried yet**.

**Option 2 — The real in-exe cure: use the engine's OWN windowed/borderless path.**
The engine already has a **windowed(0)/fullscreen(≠0)** flag `[0x61D824]` (§2), decided in
`Screen_Open_` (0x423830), and `Card_RenderScene_` **Path A** already presents windowed by `Blt`-ing the
back buffer to the window rect instead of the exclusive `Flip` (§7 call graph). Forcing the windowed
branch + `SetCooperativeLevel(NORMAL 0x8)` means **no resolution change at all** ⇒ alt-tab becomes
essentially free and surface loss largely disappears. Open work to turn "windowed" into a clean
**borderless-at-desktop-res**:
  - window sizing/position (borderless covering the display) — `Screen_GetPixelDepth_`/fn@0x42374F does the
    windowed GDI window setup; window rect + styles live there.
  - the render **scale factor** `[0x5F0CA4]` (640×480 base → display mode, ×1.6 on owner's 1024×768,
    69 read sites) must be recomputed for the chosen window size.
  - **DirectInput**: `[0x61D824]` is also read by `GetMouseButton_` for exclusivity, so input grab
    behaviour changes when windowed (likely *better* for alt-tab; verify capture/cursor).
This is the recommended permanent fix — most of the plumbing already exists.

**Option 3 — Keep exclusive-fullscreen but harden alt-tab (fallback).**
**This is the one that was built:** `scripts/apply-refocus.py` (doc 24). It repaints every screen after a focus change. It
**does not remove the resolution switch**, so switching away and back is still slow.

**Still open:** Option 1 costs nothing to try. Option 2 would be the real cure without an extra DLL.
