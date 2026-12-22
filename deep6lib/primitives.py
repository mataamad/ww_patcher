"""primitives: assembly text for the engine calls and cave glue the patches keep needing (use with asm).

Each function returns x86 source for deep6lib.asm.assemble. They hide the engine's non-standard
eax/edx/ebx/ecx register convention (analysis/data/key-functions.md).
"""
from __future__ import annotations

from . import asm

# --- engine entry points (register-convention; see key-functions.md) ---------------------------
TEXT_STRXY = 0x00425114   # Text_FGSTR_:     eax=font, edx=&str, ebx=X, ecx=Y, push color; stdcall ret 4
FILLAREA   = 0x00447DD0   # D6_Canvas_FillArea16_: eax=canvas, edx=X, ebx=Y, ecx=W, push H, push color; ret 8
REGHOT     = 0x0043A830   # SetMField_: eax=left, edx=top, ebx=right, ecx=bottom
GETASYNC   = 0x00D8032C   # cs:[thunk] -> USER32!GetAsyncKeyState (push VK; call; ax<0 = down)
# --- common globals ------------------------------------------------------------------------------
CANVAS_PTR = 0x005D23F0
DIRTY      = 0x00617974   # set 1 to force a present
CURSOR_X   = 0x0061D910
CURSOR_Y   = 0x0061D914
LOGPRINTF  = 0x005A9A30   # LogPrintf(cstr, ...) cdecl -> appends a line to debug.log
VK_LBUTTON = 1


# ============================ macro-assembler helpers ============================
# Each returns x86 mnemonic TEXT to splice into an asm block (deep6lib.asm.assemble). These hide the
# engine's non-standard eax/edx/ebx/ecx register convention + the recurring cave idioms so a patcher
# reads like intent. Used by the ported patchers (shop/wild/quicksave/gareth/...) AND the `Cave` DSL.

def draw_text(font: int, str_ref, x: int, y: int, color: int, *, color_imm32: bool = False) -> str:
    """Text_FGSTR_(eax=font, edx=&str, ebx=X, ecx=Y; push color) stdcall ret 4. `color` is pushed as
    imm8 unless `color_imm32` (a few call sites push it as a dword)."""
    push_color = asm.push_imm32(color) if color_imm32 else f"push {color}"
    return "\n".join([push_color, f"mov eax, {font}", f"mov edx, {str_ref}",
                      f"mov ebx, {x}", f"mov ecx, {y}", f"call {TEXT_STRXY}"])


def fill_rect(x: int, y: int, w: int, h: int, color: int) -> str:
    """D6_Canvas_FillArea16_(eax=canvas, edx=X, ebx=Y, ecx=W; push H; push color) — H+color as dwords."""
    return "\n".join([asm.push_imm32(color), asm.push_imm32(h),
                      f"mov eax, dword ptr [{CANVAS_PTR}]", f"mov edx, {x}",
                      f"mov ebx, {y}", f"mov ecx, {w}", f"call {FILLAREA}"])


def register_hotspot(x: int, y: int, w: int, h: int) -> str:
    """SetMField_(eax=left, edx=top, ebx=right, ecx=bottom) -> register a clickable ball."""
    return "\n".join([f"mov eax, {x}", f"mov edx, {y}", f"mov ebx, {x + w}", f"mov ecx, {y + h}",
                      f"call {REGHOT}"])


def rect_test(x: int, y: int, w: int, h: int, miss: str) -> str:
    """If the cursor (CURSOR_X/Y) is NOT inside [x,x+w] x [y,y+h], `jmp miss`. Clobbers eax."""
    return "\n".join([f"mov eax, dword ptr [{CURSOR_Y}]", f"cmp eax, {y}", f"jl {miss}",
                      f"cmp eax, {y + h}", f"jg {miss}",
                      f"mov eax, dword ptr [{CURSOR_X}]", f"cmp eax, {x}", f"jl {miss}",
                      f"cmp eax, {x + w}", f"jg {miss}"])


def mark_dirty() -> str:
    """Force a present next frame (set the display-dirty flag)."""
    return f"mov dword ptr [{DIRTY}], 1"


def log(str_ref) -> str:
    """LogPrintf(cstr) -> a debug.log line (cdecl, 1 arg)."""
    return f"push {str_ref}\ncall {LOGPRINTF}\nadd esp, 4"


def logf(str_ref, mems) -> str:
    """LogPrintf(fmt, *mems): push each dword [mem] (reversed), then the fmt ptr; cdecl cleanup."""
    pushes = [f"push dword ptr [{m}]" for m in reversed(mems)]
    return "\n".join(pushes + [f"push {str_ref}", f"call {LOGPRINTF}", f"add esp, {4 * (1 + len(mems))}"])


def subroutine_end(is_subroutine: bool, orig_bytes: bytes, cont_va: int) -> str:
    """Cave tail for a hook that shares a site via a dispatcher: `ret` when built as a chained
    SUBROUTINE, else replay the displaced prologue bytes + `jmp` back to the continuation."""
    if is_subroutine:
        return "ret"
    replay = ", ".join(f"0x{b:02x}" for b in orig_bytes)
    return f".byte {replay}\njmp {cont_va}"
