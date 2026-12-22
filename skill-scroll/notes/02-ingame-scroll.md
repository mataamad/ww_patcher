# In-game character-sheet SKILLS + TRAITS scroll

> **2026-12-22:** the design below still holds, but `build-section.py` is now plain assembly without the
> `--fix-a --fill --ingame` switches. Read the routine names there.

The level-up skill scroll (v6/v16, `ChooseSkillReq_` caves A/B/C/D) does NOT cover the **in-game
character sheet** you open via a party portrait → inventory tab → **skills/traits tab**. That screen
is a *different* renderer, so this is a parallel fix layered into the same D6PATCH section.

## Screen anatomy (module 0xae, event loop `PCSkillBook_` 0x581478)

Reached from the inventory book via `PCStatusSwitchBox_` (0x57f5e1) — **not** the guild. `PCSkillBook_`
redraws **every frame** (no dirty-gate) and each frame calls:

| Renderer | VA | Role |
|---|---|---|
| `SkillRequest_` | 0x5811e4 | draws the SKILLS grid (2 cols × 10 rows) |
| `LoadSkillMeters_` | 0x581198 | pre-pass: fills the per-slot meter-value array [0xacbeb8] |
| `TraitRequest_` | 0x580ffc | draws the TRAITS list (1 col × ≤10 rows) |

`ChooseSkillReq_` (0x444ddc) has only 3 callers (all level-up/creation), so its v16 arrows can't reach here.

### The overflow bugs
- **Skills** (`SkillRequest_`): column-major grid, X base 0x73 (+0x8b/col), Y=0xb6+row*0x11, 10
  rows/col. The loop **HARD-STOPS** at the 3rd column: `@0x58128a cmp col_X,0x189(393); jl draw else EXIT`.
  Cols are 115/254/393, so it draws exactly 20 skills and never looks at skills 21+. ⇒ its tail count
  [0xacbeb0] is **capped at 20** and is useless as an overflow gate — the TRUE total must be counted
  separately (scan 33 slots `word[PC+0x140+i*2]>0`, i=0..0x20; PC = eax arg = [esp+0x18]).
- **Traits** (`TraitRequest_`): single column at X=0x190, up to `min(total,10)` rows. The TRUE total is
  a global **[0x5efd40]** (read @0x581025) — no counting loop needed.

### Click dispatch (shared by both, `PCSkillBook_`)
Clicked "ball" arrives in **EBX** (positive = click, negative = hover, 0 = none; value = 1-based hotspot
index). `@0x5818ec test ebx,ebx; je 0x582054`(no-click; that target reads [esp+0x114], NOT ebx) else
`@0x5818f4` abs(ebx) → range-check vs [0x6b72a4]/[0x6b72a0] → `[eax*4+0x6b60c8]` = skill/trait id. The
per-item ball array 0x6b60c8 is written by `SkillRequest_`@0x5812e9 and `TraitRequest_`@0x581091.
**Our arrows register AFTER the items, so their ball is out of the item range → we MUST intercept at
0x5818ec, before the range check.**

## The caves (all in D6PATCH @ 0xdd0000; globals block bumped to 0x50)

Globals: g2_* (skills) @ base+0x1c..0x2c, g3_* (traits) @ base+0x40/0x44/0x48.

| Cave | Hook | Does |
|---|---|---|
| **IC** | SkillRequest_ setup 0x58125b (`mov ebp,1`) | pushad; scan 33 slots → g2_total (TRUE); clamp g2_scroll to [0,max(0,total-20)]; seed g2_skip=g2_scroll; popad |
| **IA** | SkillRequest_ draw head 0x5812c4 (`imul edi,[esp+0x30],0x11`) | if g2_skip>0: dec & jmp 0x58143b (skip a present skill, no display cell); else displaced imul; jmp 0x5812c9 |
| **LC** | SkillRequest_ tail 0x581296 | keep game's [0xacbeb0] store; clear g2_up/g2_down; gate g2_total>0x14; draw arrows + register ONE bounding overlay rect each (count=2 via [0x5f0cd0]); THEN register hotspots (g2_up/g2_down=[HOTCNT]+1) SEPARATE from the MAKERECT calls (v16 anti-flicker); epilogue |
| **ID** | PCSkillBook_ dispatch 0x5818ec (`test ebx,ebx; je 0x582054`, 8 B) | ebx>0 && ==g2_up→dec g2_scroll / g2_down→inc / g3_up→dec g3_scroll / g3_down→inc, set DIRTY [0x617974], jmp 0x582054; else replicate test/je(0x582054)/jmp 0x5818f4 |
| **TC** | TraitRequest_ setup 0x581025 (`mov ecx,[0x5efd40]`) | clamp g3_scroll to [0,max(0,total-10)] (scratch edx; preserve ecx+eax); jmp 0x58102b |
| **TA** | TraitRequest_ array read 0x581074 (`mov eax,[ebp+0xacbe80]`) | read `[ebp + g3_scroll*4 + list]` = trait[row+scroll] (list moved off 0xacbe80 in v33, doc 26 §2c). Offsets the id AND the name — the `push 0xbf`@0x5810e2 shifts esp so the name's `[esp+0x20]` reads the same scrolled id slot. jmp 0x58107a |
| **TLC** | TraitRequest_ tail 0x58111c | keep game's [0xacbeac] store; clear g3_up/g3_down; gate [0x5efd40]>0xa; draw arrows + hotspots; epilogue (add esp,0x20; pop ebp/edi/esi) |

Because the screen redraws every frame, a click that changes g2_scroll/g3_scroll reflows next frame; IC/TC
re-clamp any over/underflow, so ID can just dec/inc blindly. (Since v34 one shared limit, `_clamp`, does this for both lists.)

The arrow pictures are described in [doc 26](../../26-skill-and-trait-scrollbars.md) §3b.
