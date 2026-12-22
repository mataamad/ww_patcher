#!/usr/bin/env python3
"""Scrolling skill and trait lists: on level-up and on the character sheet. Doc 26; notes/02-ingame-scroll.md.

The game marks at most 20 skills and draws 20 skill cells and 10 trait rows, so anything past that can't be
seen or chosen. This raises the mark limit and makes three lists scroll, with up/down buttons beside each:

  level-up skills   ChooseSkillReq_ (draws) and ChooseSkill_ (clicks); one item per click
  sheet skills      SkillRequest_ (draws) and PCSkillBook_ (clicks)
  sheet traits      TraitRequest_ (draws), same click loop. The game's own trait list has room for 10 and
                    runs into other data after that, so it moves into the patch section.

Drawing order matters (doc 26): draw into the canvas early in the list's own pass and register the exact
rectangle with BLIT_BOTH=1, or the button flickers. Buttons are clickable areas registered after the list's
own items, so their numbers are outside the item range and the click has to be caught before that is checked.
The button pictures are config/{skills,traits}_{up,down}.bmp (assets/); without them a triangle is drawn.

Usage:
  python skill-scroll/build-section.py exe_variants/deep6-gog-1.0b-hotfix2.exe --output OUT.exe
"""
from __future__ import annotations

import argparse
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from deep6lib import asm, pe, primitives as P  # noqa: E402
from deep6lib.files import BASE_SHA, atomic_write, sha256  # noqa: E402
from deep6lib.patch import Alloc, hook, jmp, place_cave  # noqa: E402

# --- engine ------------------------------------------------------------------
CANVAS = P.CANVAS_PTR
AREA_COUNT = 0x006B745C        # clickable areas registered so far; an area's number is its index + 1
AREA_ITEM = 0x006B60C8         # [index]: skill/trait id shown as the tooltip
BLIT_BOTH = 0x005F0CD0         # 1: a registered rectangle is copied to both screen buffers
ADD_RECT = 0x0058DEF4          # Card_OverlayArea_ stdcall(X, Y, W, H)
FILE_MISSING = 0x005AB715      # access_(eax=path): 0 if the file exists
LOAD_BMP = 0x0044E7CC          # Bmp16_MaskLoadFromBMP_(eax=path, edx=transparent colour): handle (24-bit files)
DRAW_BMP = 0x0044B660          # D6_Bitmap_Draw16_(eax=handle, edx=canvas; pushed X, Y, unused); ret 8
BMP_KEY = 0xFF00
GOLD = 0xFE00                  # RGB565

LVL_FIRST, LVL_DRAWN = 0x006BA4A0, 0x006BA49C       # level-up skills: first area, number drawn
SKL_FIRST, SKL_DRAWN = 0x00ACBEB4, 0x00ACBEB0       # sheet skills (the game stops drawing at 20)
TRT_FIRST, TRT_DRAWN = 0x00ACBEA8, 0x00ACBEAC       # sheet traits
TRT_TOTAL = 0x005EFD40
TRT_LIST = 0x00ACBE80                               # the game's own list, 10 entries
SKILL_COUNT, TRAIT_COUNT = 0x21, 0x42               # skills and traits the game has
SKILL_LEVEL = 0x140                                 # word [character + 0x140 + skill*2] > 0: has it

SKILLS_SHOWN, TRAITS_SHOWN = 20, 10
SKILL_UP, SKILL_DN, SKILL_BOX = (0x17F, 0xAA), (0x17F, 0x15C), 11    # box = size of the bitmap
TRAIT_UP, TRAIT_DN, TRAIT_BOX = (0x206, 0xAA), (0x206, 0x15B), 13

# --- our data, before the code -----------------------------------------------
GLOBALS = [f"{lst}_{v}" for lst in ("lvl", "skl", "trt") for v in ("scroll", "skip", "total", "up", "down")]
BITMAPS = ("skills_up", "skills_down", "traits_up", "traits_down")


def _data() -> tuple[bytes, dict[str, int]]:
    """Returns the data and {name: offset}. up/down = area number of the button this frame, 0 = not shown."""
    blob, at = b"", {}
    for name in GLOBALS + [f"h_{b}" for b in BITMAPS]:
        at[name] = len(blob)
        blob += bytes(4)
    at["traits"] = len(blob)
    blob += bytes(4 * TRAIT_COUNT)
    for b in BITMAPS:
        at[f"path_{b}"] = len(blob)
        blob += f"config/{b}.bmp".encode() + b"\0"
    return blob + bytes(-len(blob) % 16), at


# --- shared pieces -------------------------------------------------------------
def _button(v, bitmap: str, pos, box: int, up: bool) -> str:
    """Load the picture on first use, draw it (or a triangle), register its rectangle."""
    x, y = pos
    rows = [(4, 0, 2), (3, 2, 4), (2, 4, 6), (1, 6, 8), (0, 8, 10)] if up else \
           [(0, 0, 10), (1, 2, 8), (2, 4, 6), (3, 6, 4), (4, 8, 2)]
    triangle = "\n".join(P.fill_rect(x + dx, y + dy, w, 2, GOLD) for dx, dy, w in rows)
    handle, path = v[f"h_{bitmap}"], v[f"path_{bitmap}"]
    return f"""
    cmp dword ptr [{handle}], 0
    jne {bitmap}_loaded
    mov eax, {path}
    call {FILE_MISSING}
    test eax, eax
    jne {bitmap}_loaded
    mov eax, {path}
    mov edx, {BMP_KEY}
    call {LOAD_BMP}
    mov dword ptr [{handle}], eax
{bitmap}_loaded:
    cmp dword ptr [{handle}], 0
    je {bitmap}_triangle
    mov eax, {x}
    push eax
    push {y}
    push eax
    mov edx, dword ptr [{CANVAS}]
    mov eax, dword ptr [{handle}]
    call {DRAW_BMP}
    add esp, 4
    jmp {bitmap}_drawn
{bitmap}_triangle:
{triangle}
{bitmap}_drawn:
    push {box}
    push {box}
    push {y}
    push {x}
    call {ADD_RECT}
"""


def _buttons(v, kind: str, up_pos, dn_pos, box: int) -> str:
    return f"""
    mov dword ptr [{BLIT_BOTH}], 1
    {_button(v, kind + "_up", up_pos, box, True)}
    {_button(v, kind + "_down", dn_pos, box, False)}
    mov dword ptr [{BLIT_BOTH}], 0
"""


def _click_areas(v, lst: str, up_pos, dn_pos, box: int) -> str:
    """Remember each button's area number, and give it no item so hovering shows no tooltip."""
    return "\n".join(f"""
    mov eax, dword ptr [{AREA_COUNT}]
    mov dword ptr [eax*4 + {AREA_ITEM}], 0
    inc eax
    mov dword ptr [{v[f"{lst}_{way}"]}], eax
    {P.register_hotspot(x, y, box, box)}""" for way, (x, y) in (("up", up_pos), ("down", dn_pos)))


def _clamp(v, lst: str, shown: int) -> str:
    """ecx = items in the list. Limit the scroll position to 0 .. ecx - shown. Changes only edx.
    The click code just adds or subtracts one, so both ends are needed."""
    scroll = v[f"{lst}_scroll"]
    return f"""
    mov edx, ecx
    sub edx, {shown}
    cmp dword ptr [{scroll}], edx
    jle {lst}_not_past_end
    mov dword ptr [{scroll}], edx
{lst}_not_past_end:
    cmp dword ptr [{scroll}], 0
    jge {lst}_not_before_start
    mov dword ptr [{scroll}], 0
{lst}_not_before_start:
"""


# --- level-up skills -------------------------------------------------------------
def _lvl_draw(v):                     # about to draw one marked skill
    return f"""
    cmp dword ptr [{v["lvl_skip"]}], 0
    jle draw
    dec dword ptr [{v["lvl_skip"]}]
    jmp 0x4450A3                      # next skill, same cell
draw:
    imul ebp, dword ptr [esp + 0x7c], 0x11
    jmp 0x444F0F
"""


def _lvl_setup(v):                    # eax = marked skills
    # Reset only when nothing can scroll: the list is redrawn for every point spent and must stay put.
    return f"""
    mov dword ptr [{v["lvl_total"]}], eax
    cmp dword ptr [{v["lvl_total"]}], {SKILLS_SHOWN}
    jg keep
    mov dword ptr [{v["lvl_scroll"]}], 0
keep:
    mov eax, dword ptr [{v["lvl_scroll"]}]
    mov dword ptr [{v["lvl_skip"]}], eax
    mov edi, 1
    jmp 0x4450C6
"""


def _lvl_tail(v):                     # end of ChooseSkillReq_; [esp+0x68] = 1 on the review screens
    # The caller numbers its own buttons from the returned count, so include ours when they are registered.
    return f"""
    xor eax, eax
    mov dword ptr [{v["lvl_up"]}], eax
    mov dword ptr [{v["lvl_down"]}], eax
    cmp dword ptr [{v["lvl_total"]}], {SKILLS_SHOWN}
    jle tail
    {_buttons(v, "skills", SKILL_UP, SKILL_DN, SKILL_BOX)}
    cmp dword ptr [esp + 0x68], 1
    je tail
    {_click_areas(v, "lvl", SKILL_UP, SKILL_DN, SKILL_BOX)}
tail:
    mov edx, dword ptr [esp + 0x70]
    mov eax, dword ptr [{LVL_FIRST}]
    sub edx, eax
    mov dword ptr [{LVL_DRAWN}], edx
    mov eax, dword ptr [esp + 0x70]
    cmp dword ptr [{v["lvl_up"]}], 0
    je done
    add eax, 2
done:
    add esp, 0x84
    pop ebp
    pop edi
    pop esi
    ret
"""


def _lvl_click(v):                    # ebp = area clicked, negative = only pointed at
    return f"""
    test ebp, ebp
    jle normal
    cmp ebp, dword ptr [{v["lvl_up"]}]
    je up
    cmp ebp, dword ptr [{v["lvl_down"]}]
    je down
normal:
    test ebp, ebp
    je 0x445AB8
    jmp 0x445487
up:
    cmp dword ptr [{v["lvl_scroll"]}], 0
    jle redraw
    dec dword ptr [{v["lvl_scroll"]}]
    jmp redraw
down:
    mov eax, dword ptr [{LVL_DRAWN}]
    cmp eax, {SKILLS_SHOWN}
    jl redraw
    inc dword ptr [{v["lvl_scroll"]}]
redraw:
    {P.mark_dirty()}
    jmp 0x445AB8
"""


# --- character sheet, skills -----------------------------------------------------
def _skl_setup(v):                    # [esp+0x18] = character. The game counts only the 20 it draws: count all.
    return f"""
    pushad
    mov esi, dword ptr [esp + 0x38]
    xor ecx, ecx
    xor ebx, ebx
count:
    cmp word ptr [esi + {SKILL_LEVEL}], 0
    jle next
    inc ecx
next:
    add esi, 2
    inc ebx
    cmp ebx, {SKILL_COUNT}
    jl count
    mov dword ptr [{v["skl_total"]}], ecx
    {_clamp(v, "skl", SKILLS_SHOWN)}
    mov eax, dword ptr [{v["skl_scroll"]}]
    mov dword ptr [{v["skl_skip"]}], eax
    popad
    mov ebp, 1
    jmp 0x581260
"""


def _skl_draw(v):                     # about to draw one skill
    return f"""
    cmp dword ptr [{v["skl_skip"]}], 0
    jle draw
    dec dword ptr [{v["skl_skip"]}]
    jmp 0x58143B                      # next skill, same cell
draw:
    imul edi, dword ptr [esp + 0x30], 0x11
    jmp 0x5812C9
"""


def _sheet_tail(v, lst, kind, total, shown, first, drawn, count_slot, frame, up_pos, dn_pos, box):
    """End of SkillRequest_ / TraitRequest_. Returns the live area count, buttons included."""
    return f"""
    mov edx, dword ptr [esp + {count_slot}]
    mov eax, dword ptr [{first}]
    sub edx, eax
    mov dword ptr [{drawn}], edx
    xor eax, eax
    mov dword ptr [{v[lst + "_up"]}], eax
    mov dword ptr [{v[lst + "_down"]}], eax
    cmp dword ptr [{total}], {shown}
    jle done
    {_buttons(v, kind, up_pos, dn_pos, box)}
    {_click_areas(v, lst, up_pos, dn_pos, box)}
done:
    mov eax, dword ptr [{AREA_COUNT}]
    add esp, {frame}
    pop ebp
    pop edi
    pop esi
    ret
"""


def _skl_tail(v):
    return _sheet_tail(v, "skl", "skills", v["skl_total"], SKILLS_SHOWN, SKL_FIRST, SKL_DRAWN, 0x20, 0x38,
                       SKILL_UP, SKILL_DN, SKILL_BOX)


def _sheet_click(v):                  # ebx = area clicked, negative = only pointed at. Skills and traits.
    return f"""
    test ebx, ebx
    jle normal
    cmp ebx, dword ptr [{v["skl_up"]}]
    je skills_up
    cmp ebx, dword ptr [{v["skl_down"]}]
    je skills_down
    cmp ebx, dword ptr [{v["trt_up"]}]
    je traits_up
    cmp ebx, dword ptr [{v["trt_down"]}]
    je traits_down
normal:
    test ebx, ebx
    je 0x582054
    jmp 0x5818F4
skills_up:
    dec dword ptr [{v["skl_scroll"]}]
    jmp redraw
skills_down:
    inc dword ptr [{v["skl_scroll"]}]
    jmp redraw
traits_up:
    dec dword ptr [{v["trt_scroll"]}]
    jmp redraw
traits_down:
    inc dword ptr [{v["trt_scroll"]}]
redraw:
    {P.mark_dirty()}
    jmp 0x582054
"""


# --- character sheet, traits -----------------------------------------------------
def _trt_setup(v):                    # eax and ecx are used afterwards
    return f"""
    mov ecx, dword ptr [{TRT_TOTAL}]
    {_clamp(v, "trt", TRAITS_SHOWN)}
    jmp 0x58102B
"""


def _trt_read(v):                     # ebp = row * 4. The name is looked up from the same value.
    return f"""
    mov eax, dword ptr [{v["trt_scroll"]}]
    shl eax, 2
    add eax, ebp
    mov eax, dword ptr [eax + {v["traits"]}]
    jmp 0x58107A
"""


def _trt_tail(v):
    return _sheet_tail(v, "trt", "traits", TRT_TOTAL, TRAITS_SHOWN, TRT_FIRST, TRT_DRAWN, 0x18, 0x20,
                       TRAIT_UP, TRAIT_DN, TRAIT_BOX)


# (routine, hook site, bytes it replaces)
HOOKS = (
    (_lvl_draw, 0x444F0A, "6b 6c 24 7c 11"),               # imul ebp, [esp+0x7c], 0x11
    (_lvl_setup, 0x4450C1, "bf 01 00 00 00"),              # mov edi, 1
    (_lvl_tail, 0x445106, "a1 a0 a4 6b 00"),               # mov eax, [LVL_FIRST]
    (_lvl_click, 0x44547F, "85 ed 0f 84 31 06 00 00"),     # test ebp, ebp / je 0x445ab8
    (_skl_setup, 0x58125B, "bd 01 00 00 00"),              # mov ebp, 1
    (_skl_draw, 0x5812C4, "6b 7c 24 30 11"),               # imul edi, [esp+0x30], 0x11
    (_skl_tail, 0x581296, "8b 54 24 20 a1"),               # mov edx, [esp+0x20] / mov eax, [SKL_FIRST]
    (_sheet_click, 0x5818EC, "85 db 0f 84 60 07 00 00"),   # test ebx, ebx / je 0x582054
    (_trt_setup, 0x581025, "8b 0d 40 fd 5e 00"),           # mov ecx, [TRT_TOTAL]
    (_trt_read, 0x581074, "8b 85 80 be ac 00"),            # mov eax, [ebp+TRT_LIST]
    (_trt_tail, 0x58111C, "8b 54 24 18 a1"),               # mov edx, [esp+0x18] / mov eax, [TRT_FIRST]
)
MARK_LIMITS = (0x444E95, 0x444EC5)     # cmp eax, 20: how many skills the level-up screen marks
TRAIT_WRITE = 0x580FE3                 # MakeTraitList_, the only writer: mov [ebx*4 + TRT_LIST - 4], eax


def build_cave(va: int) -> tuple[bytes, dict[str, int]]:
    """Returns the bytes and {data or routine name: VA}."""
    blob, offsets = _data()
    at = {name: va + o for name, o in offsets.items()}
    for routine, _, _ in HOOKS:
        at[routine.__name__] = va + len(blob)
        blob += asm.assemble(routine(at), va + len(blob))
    return blob, at


def feat_skillscroll(out, sec, alloc, subs) -> str:
    va, (blob, at) = place_cave(out, sec, alloc, build_cave, spare=32)
    for site in MARK_LIMITS:
        hook(out, site, b"\x83\xf8\x14", b"\x83\xf8\x20", "skillscroll/limit")
    for routine, site, orig in HOOKS:
        orig = bytes.fromhex(orig)
        hook(out, site, orig, jmp(site, at[routine.__name__], len(orig)), f"skillscroll/{routine.__name__}")
    write = b"\x89\x04\x9d"
    hook(out, TRAIT_WRITE, write + struct.pack("<I", TRT_LIST - 4), write + struct.pack("<I", at["traits"] - 4),
         "skillscroll/trait-list")
    return f"skill and trait scrolling: {len(blob)} B @ {va:#x}, {len(HOOKS)} hooks"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("exe", type=Path)
    ap.add_argument("--output", type=Path)
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args(argv)
    base = a.exe.read_bytes()
    if sha256(base) != BASE_SHA and not a.force:
        print(f"error: base is not the pristine hotfix2 (sha {sha256(base)[:16]}...); use --force", file=sys.stderr)
        return 2
    data, sec = pe.add_section(base)
    out = bytearray(data)
    print(feat_skillscroll(out, sec, Alloc(sec), {}))
    if not a.output:
        print("(dry run: pass --output to write)")
        return 0
    atomic_write(a.output, bytes(out))
    print(f"[ok] {a.output}\n  output SHA-256: {sha256(out)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
