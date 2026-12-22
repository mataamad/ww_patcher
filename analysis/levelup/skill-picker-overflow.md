# Level-up skill picker — "too many skills, can't scroll" bug

**Symptom (owner report):** on the character level-up screen, a character with a
large number of skills cannot reach some skills to spend skill points on them —
the list does not scroll to them.

**Verdict:** confirmed root cause. The level-up skill list is drawn into a
**fixed 2-column × 10-row = 20-cell grid with no scroll/paging**. Skills past the
20th displayed cell are never drawn *and never given a clickable hotspot*, so
they cannot receive points. There is no scrollbar on this screen at all — the
"scroll" the player expects was never implemented for the level-up picker.

All addresses are for `exe_variants/deep6-hp-patch-1.00.exe` (GOG hotfix2 is
byte-identical across this code); image base `0x00400000`; file = VA − `0x40FC00`.
Confidence tags `[C]` confirmed / `[I]` inferred / `[G]` guess.

---

## 1. The two functions on the level-up path `[C]`

| Function | VA | Role |
|---|---|---|
| `PCLevelUp_` | `0x00446e28` | master "gain a level" routine; calls the picker once per skill point (see [`17-levelup-formulae.md`](../../17-levelup-formulae.md) §4) |
| `ChooseSkill_` | `0x00445124` | **the interactive skill-picker event loop** (2900 bytes) — draws the info bar, processes clicks, raises the clicked skill |
| `ChooseSkillReq_` | `0x00444ddc` | **the skill-list renderer** — draws the grid of skill cells and registers their click hotspots |

`ChooseSkill_` calls `ChooseSkillReq_` at `0x00445328` each frame to (re)draw
the list. The level-up-mechanics tranche documented only the *"+100 raw on click"*
slice of `ChooseSkill_` (see `decompiled/levelup.c` `ChooseSkillReq_raise`);
the list-rendering and hit-testing were not covered. This doc fills that gap.

## 2. Why 20 is the hard ceiling — `ChooseSkillReq_` grid geometry `[C]`

`ChooseSkillReq_` builds a stack bitmap of which skill slots to show, then draws
them column-major into a fixed grid. The controlling constants (all verified
against raw bytes):

| Meaning | Value | Where (VA) | Raw bytes |
|---|--:|---|---|
| Display **count cap** (active-skill pass) | `0x14` = 20 | `0x00444e95` `cmp eax,0x14` | `83 f8 14` |
| Display **count cap** (racial-skill pass) | `0x14` = 20 | `0x00444ec5` `cmp eax,0x14` | `83 f8 14` |
| **Rows per column** | `0x0a` = 10 | `0x00445084` `cmp ebp,0xa` | `83 fd 0a` |
| **Column X stop-limit** | `0x189` = 393 | `0x004450f1` `cmp [esp+0x80],0x189` | `81 bc 24 80 00 00 00 89 01 00 00` |
| Column width / step | `0x8b` = 139 | `0x00445092` `add ebx,0x8b` | `81 c3 8b 00 00 00` |
| Initial column X | `0x73` = 115 | `0x004450ca` `mov ecx,0x73` | `b9 73 00 00 00` |
| Row height | `0x11` = 17 | `0x00444f0a` `imul …,0x11` | `6b 6c 24 7c 11` |
| Row base Y | `0xb6` = 182 | `0x00444f1a` `add ebp,0xb6` | — |

Column X values are `0x73 (115)`, `0xfe (254)`, then `0x189 (393)` — and the
draw loop stops the instant X reaches `0x189`. So **exactly two columns** are
drawn. Each column holds ten rows (`cmp ebp,0xa` resets the row counter and steps
X by `0x8b`). Two columns × ten rows = **20 cells**, and both count-cap checks
independently clamp the number of marked skills to 20. Every constant agrees on
20.

The renderer takes **no scroll-offset parameter** — it always packs the first
≤20 present skills starting from skill slot 0. There is nothing to scroll.

## 3. Why the extra skills are also *unclickable* `[C]`

For each cell it draws, `ChooseSkillReq_` registers a click hotspot via
`SetMField_` (`0x0043a830`, a **hotspot-registration**
routine) and records the cell's ball→skill mapping in `0x6b60c8[]` and its
screen rectangle in `0x6b6710[]` (X) / `0x6b6910[]` (Y). It also publishes the
number of cells it drew to **`0x6ba49c`** (count) with base **`0x6ba4a0`**
(= 0 on this screen).

`ChooseSkill_` hit-tests a click against exactly that published range
(`0x0044566a`): `base < ball ≤ base + count`. Because `count` = cells drawn ≤ 20,
a skill that was never drawn has no hotspot and no ball index, so a click can
never resolve to it. (The other ball range checked first, `0xabd4c0`/`0xabd490`,
is the **role / GO buttons** — writers are `SetSTATUSGOButtons_`,
`SetCREATEGOButtons_`, `ButtPCReq_`, `SetTINNButtons_` — **not** a scrollbar.)

## 4. The fix is feasible — nothing downstream caps at 20 `[C]`

Everything that consumes the list is already sized well above 20, so enlarging
the grid is self-consistent:

- **Hotspot table** (`SetMField_`): counter `0x6b745c`, hard cap
  **128** (`cmp eax,0x80` → fatal `D6Err_`). Rebuilt every frame (reset to 0
  at `ChooseSkill_` entry and before each `ChooseSkillReq_` call). 30 cells → 30
  hotspots, far under 128.
- **Ball→skill map** `0x6b60c8[]`: next table starts `0x648` bytes later ⇒ ≥ 402
  entries. **Cell rect tables** `0x6b6710[]` / `0x6b6910[]`: `0x200` bytes apart
  ⇒ ≥ 128 entries each.
- **Click handler** `ChooseSkill_` reads the *dynamic* `0x6ba49c` count and the
  ball tables — it needs **no change**; it adapts to whatever `ChooseSkillReq_`
  draws.

So only the drawing side needs a fix. The click side follows automatically.

## 5. How many skills can a character actually have?

More than the 20 the grid shows, and more than the "16" recorded by the
level-up-mechanics tranche:

- `LoadSkillMeters_` (`0x00581198`), `ChooseSkillReq_`, and `SkillRequest_`
  (`0x005811e4`) all iterate **~32–33 skill slots** (`cmp …,0x21`) over
  `pc+0x140 … pc+0x180`, not 16.
- `LoadSkillMeters_` fills a **33-dword** per-skill array at `0xacbeb8`.
- `SetClanResist_` (`0x00440004`) only refreshes **16** caps (`cmp edx,0x10`),
  which is where the "16 skills" figure came from — an undercount for this bug.
- `GetBspEntityName_` (`0x00586310`) resolves skill names from a table at `0x5f05dc` of
  **29 records** (stride `0x30`).
- `ChooseSkillReq_` additionally *adds* innate racial skills to the display list
  (race table `0x5d4cd0`, `0x00444edb`), on top of the character's earned skills.

Net: a multi-role veteran (skills accumulate across roles — the role/`EffLevel`
system, `ClassExpLevel_`-alias `0x0043fd38`) plus racial innates readily exceeds 20,
which is exactly when the bug bites. The exact maximum is not known.

## 6. The fix

A bigger grid doesn't work: the Traits panel is right next to the list, and there is only room for one or two more rows.
So the patch adds real scrolling, on the level-up screen and on the skills and traits pages in the game. See
[doc 26](../../26-skill-and-trait-scrollbars.md) and `skill-scroll/build-section.py`.

Things learned on the way that apply to other screens:

- **Set `0x617974` after changing something.** Otherwise the new list is drawn but only shown once the mouse moves over
  a button.
- **Only `ChooseSkill_` reacts to clicks.** The review pages around it (`PCLevelUpBuild_` `0x446488`, `PCLevelUpDelay_`
  `0x445C78`) use the same drawing function but never look at the mouse, so buttons there do nothing. The two cases can
  be told apart by `ChooseSkillReq_`'s `ecx`: 1 for a review page, a pointer for the picker.
- **The skills page in the game uses different code.** Changing `ChooseSkillReq_` has no effect there.
- **A negative number from `ProcessMouseIO_` means hovering**, not clicking.

## 7. Open question

How many skills one character can have at most is not known. The code allows for about 32.

## Evidence index

| Function / global | VA | Role |
|---|---|---|
| `ChooseSkill_` | `0x00445124` | picker event loop + click→raise |
| `ChooseSkillReq_` | `0x00444ddc` | **20-cell grid renderer (the bug)** |
| `SkillRequest_` | `0x005811e4` | guild twin renderer (same grid) |
| `LoadSkillMeters_` | `0x00581198` | fills 33-dword per-skill array `0xacbeb8` |
| `SetMField_` | `0x0043a830` | hotspot register (cap 128 @ `0x6b745c`) |
| `SetClanResist_` | `0x00440004` | refreshes 16 skill caps |
| `GetBspEntityName_` | `0x00586310` | skill-name table `0x5f05dc` (29 recs × `0x30`) |
| `0x6ba49c` / `0x6ba4a0` | — | drawn-skill **count / base** (skill ball range) |
| `0xabd490` / `0xabd4c0` | — | role/GO button count / base (**not** a scrollbar) |
| `0x6b60c8[]` | — | ball→skill-slot map |
| `0x6b6710[]` / `0x6b6910[]` | — | per-cell screen X / Y |
