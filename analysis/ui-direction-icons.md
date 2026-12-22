# Wizards & Warriors — directional / arrow UI icons (reference)

A catalogue of the game's **arrow & directional button bitmaps**, for anyone adding or
re-skinning scroll/paging/nav UI. Made while building the level-up skill
scroller. The scroller ended up with its own arrow pictures
(doc 26).

Visual sheet: **ui-direction-icons.png** (grouped, upscaled 8×).

## Where they live

- Almost all are loose 24-bit `.bmp` in the **game root** `C:\Games\Wizards and Warriors\`
  (and the `- Copy` test folder).
- The **only** arrows under `config\` are `adown_up.bmp` / `adown_dn.bmp` — because the
  **config screen's own vertical scroller** uses them. That's the closest existing analogue
  to what a right-edge skill scroller needs, so it's the first place to copy a blit method from.

## Two universal conventions

- **Transparency = bright green `(0,255,0)` color key.** Clearest on `dirarrow.bmp`
  (632/784 px are green with a thin arrow floating in it) and on the rounded-corner cutouts
  of the square button glyphs. Whatever blits these must key out green (or the game's blit
  path does it — confirm when wiring up, e.g. `D6_Bitmap_Draw16_` @0x44b660).
- **Palette:** a gold/amber arrow on a **dark, near-black beveled** button face (except the
  "bare" `div*arrow` glyphs, which are just the gold arrow).

## ⚠ State suffixes are NOT consistent across families

This is the main gotcha. The direction is usually obvious (`left`/`right`/`l`/`r`,
`up`/`dn`/`u`/`d`), but the **state** letters differ per set:

| Family | State suffixes | Meaning |
|---|---|---|
| `j4left*` / `j4right*` | `u` / `o` / `d` | **u**p=normal, **o**ver=hover, **d**own=pressed (3-state) |
| `j4page*` | `f` / `o` (+ `u`/`d` for direction) | **f**lat=normal, **o**ver=hover (2-state) |
| `s*` (`sleft*`/`sright*`) | `up` / `dn` | up=normal, dn=pressed (2-state) |
| `*small*` | `UP` / `DP` | UP=normal, DP=pressed (2-state) |
| `adown_*` | `up` / `dn` = **DIRECTION** | both are the *same* normal-state glyph, just up- vs down-pointing (owner-confirmed: they rotate it) |
| `*DP` (`leftDP`, `okDP`…) | `DP` = family tag | a dialog/button-panel style; single depicted state |

## Up / down (vertical scroll & paging)

| File | Size | Dir | State(s) | Notes |
|---|---|---|---|---|
| `config/adown_up.bmp` | 23×23 | up | normal | Gold ▲ on beveled button. **Config-screen scroller art.** |
| `config/adown_dn.bmp` | 23×23 | down | normal | Same glyph, ▼. Best match for a right-edge skill scroller. |
| `j4pageuf.bmp` | 133×12 | up | normal | Wide horizontal *page bar* with a small ▲. |
| `j4pageuo.bmp` | 133×12 | up | hover | Highlighted (brighter cyan ▲). |
| `j4pagedf.bmp` | 133×12 | down | normal | Wide bar, small ▼. |
| `j4pagedo.bmp` | 133×12 | down | hover | Highlighted. |

## Left / right

| File | Size | Dir | State(s) | Notes |
|---|---|---|---|---|
| `j4leftu/o/d.bmp` | 23×23 | left | normal/hover/pressed | 3-state animatable button. |
| `j4rightu/o/d.bmp` | 23×23 | right | normal/hover/pressed | 3-state; mirror of j4left. |
| `leftDP.bmp` / `rightDP.bmp` | 34×34 | l/r | (DP family) | Larger arrow button; matches `okDP/noDP/yesDP/menuDP`. |
| `sleftup.BMP` / `sleftdn.bmp` | 28×28 | left | normal/pressed | "s" set. |
| `srightup.bmp` / `srightdn.bmp` | 28×28 | right | normal/pressed | mirror of s-left. |
| `leftsmallUP.bmp` / `leftsmallDP.bmp` | 17×17 | left | normal/pressed | small set. |
| `rightsmallDP.bmp` | 17×17 | right | pressed | (no `rightsmallUP` present). |
| `divlarrow.bmp` / `divrarrow.bmp` | 19×15 | l/r | — | **Bare** gold arrow, no button frame (inline/divider use). |
| `dirarrow.bmp` | 112×7 | — | — | Thin green-keyed strip w/ a small arrow; a directional indicator line, not a button. |

## Not arrows (caught by the same name patterns — listed so nobody re-hunts them)

`okDP` `noDP` `yesDP` (34×34) and `menuDP` (92×34) are **text buttons** (OK/No/Yes/MENU)
in the same `DP` family. `divskull.bmp` (17×19) is a skull, `divvyer3.bmp` (217×67) a
banner/divider, `pcst4dp.BMP`/`pcst5dp.BMP` (440×238) are character-sheet backgrounds.

## Usage / reusable load method (found)

**Filename strings** (ASCIIZ, in the `0x5c36xx–0x5c38xx` string blob):
`j4leftd.bmp`@`0x5c36d8`, `j4leftu`@`0x5c36e4`, `j4pageuo/uf/do/df`@`0x5c3710/20/30/40`,
`adown_dn.BMP`@`0x5c386b`, `adown_up.BMP`@`0x5c387f`.

**⚠ CORRECTED (RE-verified 19 Jul):** the earlier "load = `0x438d40`" was WRONG — `0x438d40` is
`D6Err_` (a fatal abort); the `call` at `0x42aedc` was a *missing-bitmap guard*, not a load.
`0x49ac10` is a widget tween, not a blit. And green is NOT auto-keyed — the engine keys **black
`0x0000`**, so a green-keyed bmp stays green unless remapped after load.

**Real bitmap primitives** (verified against live call sites):
- **Loader `0x0044E470`** — `eax = ptr to ASCIIZ name` → `eax = handle` (12-byte struct:
  width@+0, height@+4, RGB565 pixels@+8), or aborts on a missing file. Preserves all regs but eax;
  **no caching** (caller must cache).
- **Blit `0x0044B660`** (opaque) / **`0x0044B734`** (transparent, skips px==`0x0000`): `eax`=handle,
  `edx`=canvas `[0x5D23F0]`, `push Y; push X; call` (ret 8, self-cleaning). X/Y = top-left; reads the
  bitmap's own w/h; auto-clips.

**To reuse the game's own arrow art** (skill scroller's right-edge ▲▼):
1. Load ONCE and cache: `mov eax, 0x5C3878 ("config/adown_up.BMP"); call 0x44E470` → handle into a
   cave global; likewise `0x5C3864 ("config/adown_dn.BMP")`. Use the `config/…` path (@`0x5C3878`),
   not the bare name (@`0x5C387F`) — the file is under `config\` and the loader does a plain cwd fopen.
2. Blit each frame: `mov eax,[handle]; mov edx,[0x5D23F0]; push Y; push X; call 0x44B660`. adown is a
   self-contained beveled button → **opaque needs no color-key**. For cut-out (j4-style) art, remap
   green→0 after load and use `0x44B734`.
3. Hover/pressed: keep adown for normal + tint on hover, or load the `j4*` 3-state set and blit u/o/d.

The loader and draw calls the scroll arrows use are in [doc 26](../26-skill-and-trait-scrollbars.md) §3a.
