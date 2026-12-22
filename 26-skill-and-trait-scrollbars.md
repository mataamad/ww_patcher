# 26 — Skill & Trait scrollbars (level-up + in-game character sheet)

Full reverse-engineering + implementation writeup for the **scrollable skills/traits lists** with
on-screen bitmap arrow buttons. Solves the long-standing "characters with >20 skills can't reach all
their skills" bug, on **three** screens, and adds a scrollable traits list. All fixes live in a new RWX
PE section (`deep6lib/pe.py`); the builder is
[`skill-scroll/build-section.py`](skill-scroll/build-section.py); cave-level design notes are in
[`skill-scroll/notes/02-ingame-scroll.md`](skill-scroll/notes/02-ingame-scroll.md).

Addresses are for **HP-1.00 / GOG no-CD hotfix2** `deep6.exe` (image base 0x400000). `[C]` = confirmed
from disassembly + runtime, owner-verified where noted.

---

## 0. The screens & their renderers

There are **THREE** places a skill/trait list is drawn, by **different** code:

| Screen | How reached | Skills renderer | Traits renderer | Event loop | Scroll status |
|---|---|---|---|---|---|
| **Level-up picker/review** | LEVEL UP button | `ChooseSkillReq_` 0x444ddc | (none — no traits in level-up) | `ChooseSkill_` 0x445124 | ✅ done (caves A/B/C/D) |
| **In-game character sheet** | portrait → inventory → skills/traits tab | `SkillRequest_` 0x5811e4 | `TraitRequest_` 0x580ffc | `PCSkillBook_` 0x581478 | ✅ done (caves IC/IA/LC/ID + TC/TA/TLC) |
| **Char creation** | roll-abilities screen | `ChooseSkillReq_` (via `PCCRDrawScreen_`) | — | `CreateChar_` | shares level-up caves |

`ChooseSkillReq_` has only **3 callers** — `ChooseSkill_` (picker), `PCCRDrawScreen_` 0x43d1fc
(char-creation, only caller = `CreateChar_`), `PCLevelUpBuild_` 0x446488 — all level-up/creation.
So it NEVER renders the in-game sheet. The in-game sheet's skills/traits tab is `PCSkillBook_` (module
0xae), reached from the inventory book via **`PCStatusSwitchBox_` 0x57f5e1** (NOT the guild — the guild trainer
is `GUILDTrainTrait_`). `PCSkillBook_` calls `SkillRequest_` @0x58170d and `TraitRequest_` @0x581729
every frame (the screen is NOT dirty-gated — it redraws continuously).

### 0a. The overflow bug, per renderer
- **`ChooseSkillReq_`** (level-up): a fixed 20-cell grid, no scroll — extra skills unreachable. (doc 17/25.)
- **`SkillRequest_`** (in-game skills): column-major grid, X base 0x73 (+0x8b/col), Y=0xb6+row*0x11,
  10 rows/col. **HARD-STOPS at 20**: loop top `@0x58128a cmp col_X,0x189(393); jl draw else EXIT`. Cols
  are 115/254/393, so it draws exactly 2 cols × 10 = 20 and never looks at skills 21+ (they aren't
  off-screen — they're undrawn). Its tail count `[0xacbeb0]` (= final `[esp+0x20]` − `[0xacbeb4]`) is
  therefore **capped at 20** and useless as an overflow gate — the TRUE total must be counted separately.
- **`TraitRequest_`** (in-game traits): single column @X=0x190, `min(total,10)` rows. The TRUE total is a
  **global `[0x5efd40]`** (read @0x581025, capped to 10 for display) — no counting loop needed.

---

## 1. The hotspot / click system (and its big gotcha)

Clickable regions ("balls") are ONE shared, per-frame list, registered by
**`SetMField_` 0x43a830**: `eax=x1, edx=y1, ebx=x2, ecx=y2`; it stores the rect at
index `[0x6b745c]` (the live count) and increments it (cap **128** → `D6Err_` on overflow). Arrays:

| Global | Role |
|---|---|
| `0x6b745c` | live hotspot count / next index. Reset to 0 each frame; bumped by SetMField_. |
| `0x6b7148 / 0x6b7048 / 0x6b63c8 / 0x6b62c8` | x1 / y1 / x2 / y2 word arrays (indexed by count). |
| `0x6b60c8` | **ball/action/tooltip id** per hotspot — set BY THE CALLER, indexed by a per-renderer base. |

Hit-test = `ProcessMouseIO_` 0x43a8dc (cursor vs the rects). The clicked ball arrives in **EBX** in
`PCSkillBook_`'s dispatch (positive=click, negative=hover, 0=none; value = 1-based slot index).
Dispatch: `@0x5818ec test ebx,ebx; je 0x582054`(no-click; that target reads `[esp+0x114]`, NOT ebx) else
`@0x5818f4` `abs(ebx)` → range-check vs `[0x6b72a4]`/`[0x6b72a0]` → `[eax*4+0x6b60c8]` = the skill index.

### 1a. ★ THE DESYNC GOTCHA (cost ~10 builds; owner-hit v22–v31, fixed v32)
The coord arrays are indexed by the **live** count `[0x6b745c]`, but `0x6b60c8` is indexed by a base each
renderer receives as an **arg and CHAINS**: `PCSkillBook_` → `SkillRequest_(base)`; `SkillRequest_`
**returns** `base+drawncount` (its internal index, `mov eax,[esp+0x20]`); that return → `TraitRequest_`'s
base (0x581720 `mov edx,eax`); `TraitRequest_`'s return → `SetPcstBookFields_`'s base (0x58173c, eax —
and `SetPcstBookFields_` 0x43b67c does NOT read the live count, so it fully trusts the chain).

Registering **extra** hotspots (our arrows) at a renderer's TAIL bumps the live count but NOT the returned
index → every downstream section's coords (live count) and ball-ids (chained base) **drift apart**. Our 2
skill + 2 trait arrows shifted traits by 2 and the book buttons (incl. **exit-character**) by 4 → hovering
showed the wrong element's tooltip and exit-character became unclickable. (The arrows still worked because
our dispatch matches the raw slot index, not `0x6b60c8`.)

**FIX (v32):** each in-game renderer now returns the **live count** `mov eax,[0x6b745c]` (cave LC/TLC
epilogue) instead of its internal index → the chain accounts for our arrows everywhere downstream. Plus we
zero our own arrows' ball (`mov dword[eax*4+0x6b60c8],0`, eax = index read from `[0x6b745c]` just before
REGHOT) so hovering an arrow shows no stale tooltip. The **level-up** `ChooseSkillReq_` cave was always
immune — its v6 tail already compensates: `mov eax,[esp+0x70]; cmp [g_up],0; je; add eax,2`.

**LESSON for any future added hotspot:** keep the coord index (live `[0x6b745c]`) and the `0x6b60c8` base
in sync for ALL downstream renderers — return the live count, or register strictly LAST.

---

## 2. The scroll engine (caves)

All caves live in the D6PATCH section (VA 0xdd0000). Globals block layout (bytes from section base):

```
+0x00 g_scroll   +0x04 g_skip   +0x08 g_total   +0x0c g_up    +0x10 g_down    (level-up ChooseSkillReq_)
+0x14 g_adup     +0x18 g_addn   (legacy adown handles, unused since v29)
+0x1c g2_total   +0x20 g2_scroll +0x24 g2_skip   +0x28 g2_up   +0x2c g2_down   (in-game skills)
+0x30 g_logct    (debug LogPrintf budget)
+0x40 g3_scroll  +0x44 g3_up    +0x48 g3_down    (in-game traits)
+0x4c H_SK_UP    +0x50 H_SK_DN  +0x54 H_TR_UP    +0x58 H_TR_DN  (bitmap handles)
code @ +0x60
+0xE00 trait list, 66 dwords (v33)
path strings @ +0x1100 skills_up / +0x1120 skills_down / +0x1140 traits_up / +0x1160 traits_down
```

### 2a. Level-up (ChooseSkillReq_ / ChooseSkill_) — caves A/B/C/D (v6/v16)
| Cave | Hook | Does |
|---|---|---|
| A | draw loop 0x444f0a | if `g_skip>0` dec & jmp the slot-advance (skip a drawn cell) |
| B | setup 0x4450c1 | seed `g_skip=g_scroll`; save `g_total`; reset `g_scroll=0` if `g_total<=20` |
| C | tail 0x445106 | if `g_total>20` draw ▲/▼ + register hotspots (`g_up/g_down`); publish `g_skillcnt`; tail `add eax,2` when arrows present (keeps the hotspot chain synced) |
| D | ChooseSkill_ dispatch 0x44547f | clicked ball == `g_up`→dec `g_scroll` / `g_down`→inc (clamped to skillcnt); set DIRTY |

The **flicker fix** (v16, after ~10 tries): draw arrows in `ChooseSkillReq_`'s own pass and register the
EXACT rect via `Card_OverlayArea_` 0x58def4 with `[0x5f0cd0]=1` (count=2 → both flip buffers), and
keep the MAKERECT calls SEPARATE from the `SetMField_` calls. See doc 24 + the deep-dive.

### 2b. In-game skills (SkillRequest_) — caves IC/IA/LC + dispatch ID
| Cave | Hook (displaced) | Does |
|---|---|---|
| IC | setup 0x58125b (`mov ebp,1`) | pushad; scan 33 slots (`word[PC+0x140+i*2]>0`, PC=`[esp+0x38]` after pushad) → `g2_total`; clamp `g2_scroll` to `[0,max(0,total-20)]`; seed `g2_skip=g2_scroll`; popad |
| IA | draw head 0x5812c4 (`imul edi,[esp+0x30],0x11`) | if `g2_skip>0` dec & jmp the "advance skill, no cell" path 0x58143b (skip a present skill); else displaced imul; jmp 0x5812c9 |
| LC | tail 0x581296 | keep the game's `[0xacbeb0]` store; clear `g2_up/g2_down`; if `g2_total>20` draw the arrow bitmaps (see §3) + register hotspots (ball=0); **epilogue returns `[0x6b745c]`** (desync fix) |
| ID | PCSkillBook_ dispatch 0x5818ec (8-byte `test ebx,ebx; je 0x582054`) | `ebx>0 && == g2_up`→dec g2_scroll / `g2_down`→inc / `g3_up`→dec g3_scroll / `g3_down`→inc; set DIRTY `[0x617974]`; jmp 0x582054. Else replicate `test/je 0x582054` and `jmp 0x5818f4` (normal dispatch) |

### 2c. In-game traits (TraitRequest_) — caves TC/TA/TLC
| Cave | Hook (displaced) | Does |
|---|---|---|
| TC | setup 0x581025 (`mov ecx,[0x5efd40]`) | clamp `g3_scroll` to `[0,max(0,total-10)]`; scratch edx, preserve ecx+eax; jmp 0x58102b |
| TA | array read 0x581074 (`mov eax,[ebp+0xacbe80]`) | read `[ebp + g3_scroll*4 + list]` = `trait[row+scroll]` (`list` = base+0xE00, see below). Offsets the id AND the name in one hook (the `push 0xbf` @0x5810e2 shifts esp so the name's `[esp+0x20]` reads the scrolled id's slot). jmp 0x58107a |
| TLC | tail 0x58111c | keep the game's `[0xacbeac]` store; clear `g3_up/g3_down`; if `[0x5efd40]>10` draw arrow bitmaps + hotspots (ball=0); **epilogue returns `[0x6b745c]`** |

**The list itself (v33).** The game's list `_traitList` 0xacbe80 has room for 10 of the 66 traits. `MakeTraitList_` 0x580fb8
writes them all, so trait 11 to 14 landed on the trait/skill button counters (0xacbea8..b4), which the draw code resets every
frame: scrolling down showed the wrong traits. From 15 on it overwrote `_gSkillMeter` 0xacbeb8. The list now lives at
base+0xE00: the only writer (address at 0x580fe6) and the only reader (cave TA) both point there. Skills have no such problem.

Because the screen redraws every frame, changing `g2_scroll`/`g3_scroll` reflows next frame; IC/TC
re-clamp any over/underflow, so ID can just inc/dec blindly.

---

## 3. Arrow icon rendering & the asset pipeline

### 3a. Loader + blit (RE-verified)
- **`Bmp16_MaskLoadFromBMP_` 0x44e7cc** — `eax=path, edx=colorkey (0xff00)` → `eax=handle {w@+0, h@+4, px565@+8}`.
  The v8 "Bmp16_Load Error" was the WRONG loader (0x44e470); this is the one the game's own button loaders
  use. Load ONCE, guarded by a cached handle + `access_` 0x5ab715 (0 = exists) — NOT per frame.
- **`D6_Bitmap_Draw16_` 0x44b660** — `eax=handle, edx=canvas(0x5d23f0)`; **Borland reserved-arg
  convention:** reads **Y @ `[S+8]`, X @ `[S+0xC]`** and `ret 8`. Self-contained emit: `push X; push Y;
  push X; mov edx,[canvas]; mov eax,[handle]; call; add esp,4`. Worst case if X/Y are swapped = wrong
  position, not a crash (the blit clips and the handle is guarded).
- Dirty rect: after the blit, register one `box×box` rect via `Card_OverlayArea_` 0x58def4 with
  `[0x5f0cd0]=1` so `Card_UpdateOverlays_` hauls the glyph to both flip buffers (the anti-flicker carrier).

### 3b. The arrow pictures
`skill-scroll/assets/{skills,traits}_{up,down}.bmp`: 11×11 for skills, 13×13 for traits, so each tab has its own box size
(`SK_BOX 0xB`, `TR_BOX 0xD`). They are 32-bit files, and the game's loader wants 24-bit, so
`skill-scroll/assets/convert-arrows.py` makes 24-bit copies in `assets/config/`. **Those four files must be in the game's
`config/` folder.** Without them the patch draws plain triangles. The game can load any BMP by path but can't rotate one.

---

## 4. Address quick-reference

```
Renderers / loops
  0x444ddc ChooseSkillReq_        level-up skills (3 callers, all level-up/creation)
  0x445124 ChooseSkill_      level-up picker event loop
  0x43d1fc PCCRDrawScreen_           char-creation record (caller CreateChar_)
  0x446488 PCLevelUpBuild_  level-up inventory
  0x5811e4 SkillRequest_     in-game skills (HARD-STOP at col X=0x189)
  0x581198 LoadSkillMeters_          skills pre-pass (fills 0xacbeb8)
  0x580ffc TraitRequest_       in-game traits (total=[0x5efd40])
  0x581478 PCSkillBook_        in-game skills/traits event loop; dispatch @0x5818ec
  0x57f5e1 PCStatusSwitchBox_        inventory-book -> PCSkillBook_
  0x43b67c SetPcstBookFields_ book buttons (chained hotspot base; no live-count read)
Hotspots / input
  0x43a830 SetMField_  register a hotspot; count [0x6b745c] cap 128
  0x43a8dc ProcessMouseIO_       hit-test; 0x43b5c4 ClearMouseButtons_
  arrays 0x6b7148/7048/63c8/62c8 (x1/y1/x2/y2), 0x6b60c8 (ball/tooltip id)
Render / blit
  0x44e7cc Bmp16_MaskLoadFromBMP_   0x44b660 D6_Bitmap_Draw16_   0x5ab715 access_
  0x447dd0 D6_Canvas_FillArea16_  0x58def4 Card_OverlayArea_  0x5d23f0 canvas
  0x5f0cd0 blit-count selector  0x617974 present-dirty flag
Data
  0x5efd40 trait total     0xacbe80 trait-id list (unused since v33)     0xb05d88 trait names
  0xacbeb0/b4 skill drawn count/start   0xacbeb8 skill meter vals   0x6ba49c/a4a0 skillcnt/base
```

---

## 5. Status

Level-up, skills and the first version of the traits list have been used in the game. Two later fixes have only been tested
offline (`tests/caves`): room for all 66 traits (§2c), and both lists stopping at their last row instead of counting on past it.
"v6" to "v34" in this doc are versions of this one feature.

## 6. Build
```
python skill-scroll/build-section.py exe_variants/deep6-gog-1.0b-hotfix2.exe --output out.exe     # only this feature
python scripts/apply-merged.py exe_variants/deep6-gog-1.0b-hotfix2.exe --output merged.exe        # everything
```
Copy the exe and the four BMPs from `skill-scroll/assets/config/` into the game folder.
