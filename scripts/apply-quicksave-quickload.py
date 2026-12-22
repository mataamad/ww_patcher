#!/usr/bin/env python3
r"""Save/Load quality-of-life patch for DEEP6 (Wizards & Warriors).

Adds, active only while adventuring (single-player):
  * F8 (VK 0x77) = Quick-Save to slot N (default 1) + an audible confirm chime (no visual UI)
  * F9 (VK 0x78) = Quick-Load slot N
F8/F9 are unbound in-game (the .kbd binds only F1-F6). The Config button is left ALONE
(opens Options as normal). To load another slot, quit to the menu and use Load.

apply-merged.py uses this too, with slot 6, a "QUICKSAVED" text and its own code section. The notes on
the code cave below only apply to running this script on its own.

Design + full RE writeup: 21-save-load-system-and-quicksave-load.md, analysis/save-load/.

## Input — GetAsyncKeyState (learned from the wild-skip work, doc 19 §3.5)
The engine is a Quake-style command console; the F-row and most keys are bound to
commands, and the game's own input bytes are cleared/set at fixed points in the frame,
so polling them from an arbitrary hook is unreliable (an earlier version used the
DirectInput array and never fired). The robust method -- confirmed by the wild-NPC skip
-- is the Win32 **GetAsyncKeyState** thunk at `cs:[0x00D8032C]`: `push <VK>; call it;
ax<0 => key down`. We edge-detect (down now AND not down last frame) via a 1-byte
WAS_DOWN flag per key so one press = one action. VK codes (>0x7F) are pushed as imm32.

## Writable code section (learned from the same work)
Our mutable flags (WAS_DOWN x3, QLFLAG, PENDLOAD) live in the code cave, and BEGTEXT is
read-only by default -- writing them FAULTS (that was the Config-button crash). apply()
flips BEGTEXT's IMAGE_SCN_MEM_WRITE bit; restore() clears it (byte-identical revert).

## Quick-Save (F8)  -- independent, self-contained
Set caption ("QUICKSAVE" + date via MakeDate 0x582758) then call SaveCurrentGame_
(0x526F08) to pack the live game into save\gameNN.sav -- the exact call/context the
in-game floppy->save-screen uses, so the result is the same correct, listable save. Then
play the UI confirm sound (Audio__WavePlay_ 0x4DAE88) as feedback (the game shows no
save toast; the slot also shows "QUICKSAVE"+date in the Load list).

## Loading (F9)  -- via the game's OWN clean paths
Loading must tear down + rebuild the world; the only clean "leave the world" path is
ReturnToTown_ (reached when [0x5D21CC] becomes {0xE,0xF,0x12,2,0x63}), which lands at the
menu hub (state 2). The Load screen only renders from that torn-down/menu context
(state 9). So a load trigger sets PENDLOAD + [0x5D21CC]=0xF (the same teardown the Quit
button uses); a redirect hooked at the hub state-dispatch (0x4135C0) then turns the
resulting menu state into 9 (Load). F9 also sets QLFLAG; a hook on the hub's Load-screen
call (0x413985) then skips the screen, points the loader at save\gameNN.sav, and lets the
hub's own Deep6Spoke_ load it (the game's normal "loading" toast shows). Loading tears
the current session down like the menu Restore.

## Hooks (HP 1.00 == GOG hotfix2 byte-for-byte at every site)
  A entry of CheckPartyWipe_ 0x4943B0 -> cave key poll (GetAsyncKeyState); this runs
    every in-world frame regardless of PC mode (Deep6Spoke_ sub-loop @0x49492A).
  B hub `call SaveRestore_Display_` 0x413985            -> quick-load skip-screen
  C hub state-dispatch `mov eax,[0x5D21CC]` 0x4135C0  -> PENDLOAD->Load redirect
Code cave: end-of-BEGTEXT zero padding at 0x005B4E60 (zero-verified before writing).

Reversible (reverts hooks, zeroes the cave, clears the WRITE bit -> byte-identical),
dry-run by default, standard library only. --slot N picks the quick slot.
"""
from __future__ import annotations

import argparse
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from deep6lib import asm, primitives as P  # noqa: E402
from deep6lib.files import PatchError, check_target, sha256, write_result  # noqa: E402
from deep6lib.patch import call, hook, jmp, off, place_cave  # noqa: E402


# --- hook sites ---------------------------------------------------------------
# Hook A is on CheckPartyWipe_ (0x4943B0), which the in-world sub-loop
# (Deep6Spoke_ @0x49492A) calls EVERY frame regardless of the active PC mode.
# (An earlier version hooked InputKeyStr_ @0x485E08, but that only runs
#  for PC-mode 0x21; normal walking uses MovementLoop_, so the key-poll never ran.)
ENTRY_VA = 0x004943B0
ENTRY_ORIG = b"\x53\x51\x52\x56\x57"                 # push ebx;ecx;edx;esi;edi
CONT_VA = 0x004943B5
SRHOOK_VA = 0x00413985
SRHOOK_ORIG = b"\xE8\x3E\xF9\x16\x00"                # call SaveRestore_Display_
DISP_VA = 0x004135C0
DISP_ORIG = b"\xA1\xCC\x21\x5D\x00"                  # mov eax,[0x5D21CC]
DISP_CONT_VA = 0x004135C5
# optional Quick-Save on-screen toast: entry-detour SetModeButtons_ (the LATE per-frame
# HUD draw, called by every wilderness/dialogue mode handler, just before the present
# Card_CompleteScene_ -- the window the wild-skip notes flag for a visible draw).
# We draw "QUICK SAVED" (on top of the already-rendered world) while a save-timer is >0,
# then run SetModeButtons_'s real body. (An earlier version hooked D6ProcessSystem_'s
# CheckTextQuTxt_ call, but that is the LOGIC phase -- the world was drawn over our text.)
RENDER_VA = 0x004857DC
RENDER_ORIG = b"\x53\x51\x56\x31\xDB"                # push ebx;push ecx;push esi;xor ebx,ebx
RENDER_CONT_VA = 0x004857E1
# Standalone (False): the render stub replays the SetModeButtons_ prologue + jmps to cont.
# Merged (True): the render stub ends with `ret` and is called as a subroutine by apply-merged's
# shared render dispatcher (which owns the RENDER_VA hook + does the one prologue replay + jmp cont),
# so the QUICKSAVED toast can coexist with other features that also draw via SetModeButtons_.
RENDER_SUBROUTINE = False
SAVE_MSG_FRAMES = 90                                 # ~how many frames to show the toast
RENDERERS = {                                        # renderer VA: renderer(eax=strbase, edx=offset)
    "stattext": 0x00505F8C,   # StatTextFormatMsg_ (status line, x~0x178)
    "sctext":   0x004E64F4,   # ScTextFormatMsg_ (text-msg line, x~0x106)
    "scribe":   0x004E5D5C,   # ScribeFormatMsg_ (the combat-log line renderer) -- extra args below
}
# ScribeFormatMsg_(eax=strbase, edx=width, ecx=xbase, bl=color) -- CheckTextQueue_ feeds it
# from these globals; reuse them for a combat-log-style toast.
SCRIBE_EDX_PTR = 0x005DB334
SCRIBE_ECX_PTR = 0x005DB344
SCRIBE_BL_PTR = 0x0096AD00
# 'rect' candidate: the PROVEN-visible draw from the skill-scroll work --
# D6_Canvas_FillArea16_(eax=[CANVAS], edx=X, ebx=Y, ecx=W; push H; push color) stdcall.
FILLAREA_VA = 0x00447DD0
CANVAS_PTR = 0x005D23F0
# real text at an explicit (x,y): Text_FGSTR_(eax=font, edx=str*, ebx=X, ecx=Y; push color) stdcall ret 4.
# color is a PALETTE INDEX byte (0x0F light, 0x12 = the save-screen date colour, ...); -1 in any of
# ebx/ecx/color = "keep previous". Fonts: 3 = save/UI screen, 6 = skill-list body.
TEXT_STRXY_VA = 0x00425114
FONT_DRAWSTRING_VA = 0x00424DCC  # Font_StrWidth_(eax=font, edx=str) -> eax=pixel width (PURE measure, no draw)
TEXT_FONT = 6
TEXT_COLOR = 0x0F
TEXT_ALIGN = "right"           # 'right' = treat RECT_X as the right edge, measure + right-align; 'left' = top-left
TOAST_BG = 0x0000              # RGB565 box behind the text in 'toast' mode (black = max contrast)
RECT_X, RECT_Y, RECT_W, RECT_H, RECT_COLOR = 260, 110, 200, 40, 0xFFFF  # white box, upper world-view
# HUD-region presets (canvas 640x480). RUNTIME FINDING: the central 3D viewport
# (~x100..538, y10..352) is re-rendered every frame by BSP_D3DWaterDraw_ inside the
# present (Card_CompleteScene_ 0x58e3cc), so a canvas draw there is
# occluded during play (only shows once the world is torn down, e.g. mid-F9). The
# HUD border regions are NOT touched by the 3D re-render -> a draw there survives.
REGIONS = {
    "world":     (260, 110, 200, 40),   # original: OVER the 3D viewport (occluded during play; control)
    "msgframe":  (120, 402, 400, 40),   # bottom message/chat frame (where the game shows dialog text)
    "portrait":  (548,  14,  88, 52),   # top of the right-hand party portrait column
    "leftpanel": (  6, 200,  90, 44),   # left HUD column (between compass and the scroll)
    "topbar":    (170,   2, 300, 10),   # thin strip along the very top
}
CAVE_VA = 0x005B4E50    # end-of-BEGTEXT zero pad (starts right after the last import thunk @0x5B4E4E)
CAVE_MAX_VA = 0x005B5000

# --- engine / globals ---------------------------------------------------------
SRBUTTONS_VA = 0x005832C8
GETASYNC_THUNK = 0x00D8032C    # USER32 GetAsyncKeyState thunk (push VK; call cs:[thunk]; ax<0 = down)
RESTOREARCH_VA = 0x00526F08    # SLOT SAVE (pack working files -> slot; flushes world)
MAKEDATE_VA = 0x00582758       # fill date string (GetLocalTime; eax=dest, self-contained)
STATE_VA = 0x005D21CC          # game state (9 = Load Game, 0xF = clean teardown -> menu)
DIRTY_VA = 0x00617974          # "display needs a full update" flag -- set=1 to FORCE a present/flush
                               # (else draws sit in the back buffer unflushed; per the skill-scroll work)
SLOTSEL_VA = 0x005EFDBC        # selected slot
NETFLAG_VA = 0x005D218F        # !=0 => network/multiplayer
HUBNAMEBUF_VA = 0x006B7248     # Deep6Spoke_ loader filename buffer
META_BASE = 0x00ACBF74
META_STRIDE = 0x8284
TEARDOWN_STATE = 0x0F          # clean "return to hub/menu" state (what the Quit button uses)
LOAD_STATE = 0x09              # hub "Load Game" state
WAVE2DSTART_VA = 0x004DAE88    # Audio__WavePlay_(eax=sound handle, edx=0) -- UI sound
UISND_PTR = 0x0092A37C         # loaded UI click/confirm sound handle (used by PressOp_/SR_HandleButton_)
LOGPRINTF_VA = 0x005A9A30      # LogPrintf(cstr,...) cdecl -> appends "cstr\n" to debug.log (reopens+flushes each call)
VK_QUICKSAVE = 0x77            # F8 (unbound in-game; .kbd only binds F1-F6)
VK_QUICKLOAD = 0x78            # F9

def _strcpy_loop(tag: str) -> str:
    """byte strcpy [esi]->[edi] until NUL (mov al,[esi]; mov [edi],al; inc esi; inc edi; test al,al; jnz)."""
    return "\n".join([f"{tag}:", "mov al, byte ptr [esi]", "mov byte ptr [edi], al",
                      "inc esi", "inc edi", "test al, al", f"jnz {tag}"])


def _key_edge(vk: int, wasdown_addr: int, skip_label: str, tag: str) -> str:
    """GetAsyncKeyState rising-edge; fall through on a fresh press else jmp skip_label. Uses eax/ecx/edx.
    VK pushed as imm32 (matches the hand-rolled forced 0x68 form). `tag` makes the internal label unique."""
    ni = f".ke_ni_{tag}"
    return "\n".join([
        asm.push_imm32(vk), f"call dword ptr cs:[{GETASYNC_THUNK}]",
        "xor edx, edx", "test ax, ax", f"jns {ni}", "inc edx", f"{ni}:",   # dl=1 if down
        f"mov cl, byte ptr [{wasdown_addr}]", f"mov byte ptr [{wasdown_addr}], dl",
        f"test dl, dl", f"jz {skip_label}", "test cl, cl", f"jnz {skip_label}",  # rising edge only
    ])


def _log(str_addr: int) -> str:  # LogPrintf(cstr) -> debug.log (cdecl, 1 arg)
    return P.log(str_addr)


def build_cave(slot: int, savemsg: str | None = None, dolog: bool = False):
    """Assemble the quicksave/quickload cave at CAVE_VA via keystone (deep6lib.asm). Layout:
    [QSQL entry-poll][SR skip-screen][DISPATCH redirect][RENDER toast?][data]. Byte-for-byte
    equivalent to the former hand-`db()` build (verified vs golden: standalone none/slot1 + merged text)."""
    meta = META_BASE + slot * META_STRIDE
    fname = ("save\\game%02d.sav" % slot).encode("latin-1") + b"\x00"

    # --- data layout (conditional on savemsg/dolog), matching the original section ---
    data = bytearray()
    off: dict[str, int] = {}

    def emit(name, b):
        off[name] = len(data)
        data.extend(b)

    emit("QLFLAG", b"\x00\x00\x00\x00")
    emit("PENDLOAD", b"\x00\x00\x00\x00")
    emit("WD_QS", b"\x00")
    emit("WD_QL", b"\x00")
    if savemsg:
        emit("SAVE_TIMER", b"\x00\x00\x00\x00")
    if dolog:
        emit("LOG_PENDING", b"\x00\x00\x00\x00")
        emit("LOG_F8", b"WWQS: F8 quicksave fired\x00")
        emit("LOG_REND", b"WWQS: render hook drew toast\x00")
    emit("FNAME", fname)
    emit("QSNAME", b"QUICKSAVED\x00")

    def qsql_src(A):
        lines = ["pushad",
                 f"cmp byte ptr [{NETFLAG_VA}], 0", asm.force_jcc("jne", "EXIT"),  # single-player only
                 # F8 -> Quick-Save slot
                 _key_edge(VK_QUICKSAVE, A["WD_QS"], "nqs", "qs"),
                 f"mov dword ptr [{SLOTSEL_VA}], {slot}",
                 f"mov esi, {A['QSNAME']}", f"mov edi, {meta + 4}", _strcpy_loop("qs_cp"),
                 f"mov eax, {meta + 0x54}", f"call {MAKEDATE_VA}",
                 f"mov eax, {A['FNAME']}", f"mov edx, {meta + 4}", f"mov ebx, {meta + 0x54}",
                 f"call {RESTOREARCH_VA}",
                 f"mov dword ptr [{meta}], 1",
                 f"mov eax, dword ptr [{UISND_PTR}]", "xor edx, edx", f"call {WAVE2DSTART_VA}"]
        if savemsg:
            lines.append(f"mov dword ptr [{A['SAVE_TIMER']}], {SAVE_MSG_FRAMES}")
        if dolog:
            lines.append(_log(A["LOG_F8"]))
            if savemsg:
                lines.append(f"mov dword ptr [{A['LOG_PENDING']}], 1")
        lines += ["nqs:",
                  # F9 -> Quick-Load slot
                  _key_edge(VK_QUICKLOAD, A["WD_QL"], "nql", "ql"),
                  f"mov dword ptr [{A['QLFLAG']}], 1", f"mov dword ptr [{A['PENDLOAD']}], 1",
                  f"mov dword ptr [{STATE_VA}], {TEARDOWN_STATE}",
                  "nql:", "EXIT:", "popad",
                  P.subroutine_end(False, ENTRY_ORIG, CONT_VA)]   # replay CheckPartyWipe_ prologue + jmp cont
        return "\n".join(lines)

    def sr_src(A):
        return "\n".join([
            f"cmp dword ptr [{A['QLFLAG']}], 0", "je sr_normal",
            f"mov dword ptr [{A['QLFLAG']}], 0", "pushad",
            f"mov esi, {A['FNAME']}", f"mov edi, {HUBNAMEBUF_VA}", _strcpy_loop("sr_cp"),
            "popad", "xor eax, eax", "ret",
            "sr_normal:", f"jmp {SRBUTTONS_VA}"])

    def disp_src(A):
        return "\n".join([
            f"cmp dword ptr [{A['PENDLOAD']}], 0", "je disp_go",
            f"mov dword ptr [{A['PENDLOAD']}], 0", f"mov dword ptr [{STATE_VA}], {LOAD_STATE}",
            "disp_go:", f"mov eax, dword ptr [{STATE_VA}]", f"jmp {DISP_CONT_VA}"])

    def render_src(A):
        def emit_box(bg):
            return P.fill_rect(RECT_X, RECT_Y, RECT_W, RECT_H, bg)

        def emit_text(x, y):
            if TEXT_ALIGN == "right":  # measure via Font_StrWidth_ + right-align (bespoke; not draw_text)
                return "\n".join([
                    "xor eax, eax", f"mov al, {TEXT_FONT}", f"mov edx, {A['QSNAME']}", "push edx",
                    f"call {FONT_DRAWSTRING_VA}", f"mov ebx, {x}", "sub ebx, eax", "pop edx",
                    f"mov ecx, {y}", "xor eax, eax", f"mov al, {TEXT_FONT}",
                    f"push {TEXT_COLOR}", f"call {TEXT_STRXY_VA}"])
            return P.draw_text(TEXT_FONT, A["QSNAME"], x, y, TEXT_COLOR, color_imm32=True)

        lines = [f"cmp dword ptr [{A['SAVE_TIMER']}], 0", "jle rdone", "pushad"]
        if savemsg == "rect":
            lines.append(emit_box(RECT_COLOR))
        elif savemsg == "text":
            lines.append(emit_text(RECT_X, RECT_Y))
        elif savemsg == "toast":
            lines.append(emit_box(TOAST_BG))
            lines.append(emit_text(RECT_X + 8, RECT_Y + max(2, (RECT_H - 12) // 2)))
        else:  # scribe / stattext / sctext renderers
            lines.append(f"mov eax, {A['QSNAME']}")
            if savemsg == "scribe":
                lines += [f"mov edx, dword ptr [{SCRIBE_EDX_PTR}]", f"mov ecx, dword ptr [{SCRIBE_ECX_PTR}]",
                          f"mov bl, byte ptr [{SCRIBE_BL_PTR}]"]
            else:
                lines.append("xor edx, edx")
            lines.append(f"call {RENDERERS[savemsg]}")
        if dolog:
            lines += [f"cmp dword ptr [{A['LOG_PENDING']}], 0", "je nolog",
                      _log(A["LOG_REND"]), f"mov dword ptr [{A['LOG_PENDING']}], 0", "nolog:"]
        lines += ["popad", f"dec dword ptr [{A['SAVE_TIMER']}]", P.mark_dirty(), "rdone:",
                  P.subroutine_end(RENDER_SUBROUTINE, RENDER_ORIG, RENDER_CONT_VA)]
        return "\n".join(lines)

    # measure (data-address choice is length-invariant), then assemble each stub at its real VA
    dummy = {k: CAVE_VA + v for k, v in off.items()}
    L0 = len(asm.assemble(qsql_src(dummy), CAVE_VA))
    L1 = len(asm.assemble(sr_src(dummy), CAVE_VA + L0))
    L2 = len(asm.assemble(disp_src(dummy), CAVE_VA + L0 + L1))
    L3 = len(asm.assemble(render_src(dummy), CAVE_VA + L0 + L1 + L2)) if savemsg else 0
    data_base = CAVE_VA + L0 + L1 + L2 + L3
    A = {k: data_base + v for k, v in off.items()}
    body = (asm.assemble(qsql_src(A), CAVE_VA)
            + asm.assemble(sr_src(A), CAVE_VA + L0)
            + asm.assemble(disp_src(A), CAVE_VA + L0 + L1)
            + (asm.assemble(render_src(A), CAVE_VA + L0 + L1 + L2) if savemsg else b"")
            + bytes(data))
    if CAVE_VA + len(body) > CAVE_MAX_VA:
        raise PatchError(f"cave overflows end-of-BEGTEXT window ({len(body)} B)")
    render_off = (L0 + L1 + L2) if savemsg else None
    return body, L0, L0 + L1, render_off


def entry_detour() -> bytes:
    return jmp(ENTRY_VA, CAVE_VA)


def sr_detour(sr_off: int) -> bytes:
    return call(SRHOOK_VA, CAVE_VA + sr_off)


def disp_detour(disp_off: int) -> bytes:
    return jmp(DISP_VA, CAVE_VA + disp_off)


def render_detour(render_off: int) -> bytes:
    return jmp(RENDER_VA, CAVE_VA + render_off)


def feat_quicksave(out, sec, alloc, subs) -> str:
    """For apply-merged: slot 6, with the "QUICKSAVED" text right-aligned at canvas x 509, y 425."""
    global CAVE_MAX_VA, RENDER_SUBROUTINE, RECT_X, RECT_Y
    CAVE_MAX_VA, RENDER_SUBROUTINE, RECT_X, RECT_Y = alloc.end, True, 509, 425

    def build(va):
        global CAVE_VA
        CAVE_VA = va
        return build_cave(6, "text", False)

    va, (cave, sr_off, disp_off, render_off) = place_cave(out, sec, alloc, build)
    hook(out, ENTRY_VA, ENTRY_ORIG, entry_detour(), "quicksave/entry")
    hook(out, SRHOOK_VA, SRHOOK_ORIG, sr_detour(sr_off), "quicksave/sr")
    hook(out, DISP_VA, DISP_ORIG, disp_detour(disp_off), "quicksave/disp")
    subs["render"].append(("quicksave-toast", va + render_off))
    return f"quicksave: {len(cave)} B @ {va:#x}, 3 hooks (F8 save / F9 load) + toast render-sub"


def _begtext_char_off(buf) -> int:
    pe = struct.unpack_from("<I", buf, 0x3c)[0]
    nsec = struct.unpack_from("<H", buf, pe + 6)[0]
    opt = struct.unpack_from("<H", buf, pe + 20)[0]
    sect = pe + 24 + opt
    for i in range(nsec):
        o = sect + i * 40
        if bytes(buf[o:o + 8]).rstrip(b"\0") == b"BEGTEXT":
            return o + 36
    raise PatchError("BEGTEXT section not found")


def set_code_writable(buf: bytearray, writable: bool):
    ch_off = _begtext_char_off(buf)
    ch = struct.unpack_from("<I", buf, ch_off)[0]
    ch = (ch | 0x80000000) if writable else (ch & ~0x80000000)
    struct.pack_into("<I", buf, ch_off, ch)


def verify_patchable(data: bytes, cave: bytes, savemsg: str | None) -> None:
    sites = [(ENTRY_VA, ENTRY_ORIG, "entry"), (SRHOOK_VA, SRHOOK_ORIG, "sr-hook"),
             (DISP_VA, DISP_ORIG, "dispatch")]
    if savemsg:
        sites.append((RENDER_VA, RENDER_ORIG, "render"))
    for va, orig, what in sites:
        if data[off(va):off(va) + len(orig)] != orig:
            raise PatchError(f"{what} site {va:#x} unexpected -- already patched or wrong build.")
    if data[off(CAVE_VA):off(CAVE_VA) + len(cave)] != b"\x00" * len(cave):
        raise PatchError(f"code cave {CAVE_VA:#x} is not zero-fill; refusing (another patch here?).")


def apply(data: bytes, slot: int, savemsg: str | None = None, dolog: bool = False) -> bytes:
    cave, sr_off, disp_off, render_off = build_cave(slot, savemsg, dolog)
    verify_patchable(data, cave, savemsg)
    out = bytearray(data)
    out[off(ENTRY_VA):off(ENTRY_VA) + 5] = entry_detour()
    out[off(SRHOOK_VA):off(SRHOOK_VA) + 5] = sr_detour(sr_off)
    out[off(DISP_VA):off(DISP_VA) + 5] = disp_detour(disp_off)
    if savemsg:
        out[off(RENDER_VA):off(RENDER_VA) + 5] = render_detour(render_off)
    out[off(CAVE_VA):off(CAVE_VA) + len(cave)] = cave
    set_code_writable(out, True)     # cave holds mutable flags (WAS_DOWN/QLFLAG/PENDLOAD/SAVE_TIMER)
    return bytes(out)


def restore(data: bytes, slot: int, savemsg: str | None = None, dolog: bool = False) -> bytes:
    cave, _, _, _ = build_cave(slot, savemsg, dolog)
    if data[off(ENTRY_VA):off(ENTRY_VA) + 5] != entry_detour():
        raise PatchError("entry site is not this patch's detour; nothing to restore (match --slot).")
    out = bytearray(data)
    out[off(ENTRY_VA):off(ENTRY_VA) + 5] = ENTRY_ORIG
    out[off(SRHOOK_VA):off(SRHOOK_VA) + 5] = SRHOOK_ORIG
    out[off(DISP_VA):off(DISP_VA) + 5] = DISP_ORIG
    if data[off(RENDER_VA):off(RENDER_VA) + 5] != RENDER_ORIG:
        out[off(RENDER_VA):off(RENDER_VA) + 5] = RENDER_ORIG   # revert render hook if present
    out[off(CAVE_VA):off(CAVE_VA) + len(cave)] = b"\x00" * len(cave)
    set_code_writable(out, False)
    return bytes(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("exe", type=Path)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--restore", action="store_true")
    ap.add_argument("--output", type=Path)
    ap.add_argument("--in-place", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--slot", type=int, default=1, help="quick-save/-load slot (default 1 => save\\game01.sav)")
    ap.add_argument("--savemsg", choices=["none", "rect", "text", "toast"] + list(RENDERERS), default="none",
                    help="on-screen save feedback: none|rect(box)|text('QUICK SAVED')|toast(box+text)|stattext|sctext|scribe")
    ap.add_argument("--text-font", type=int, default=None, help="Text_FGSTR_ font index (default 6)")
    ap.add_argument("--text-color", type=lambda s: int(s, 0), default=None, help="text palette-index colour (default 0x0F)")
    ap.add_argument("--text-align", choices=["left", "right"], default=None,
                    help="text/toast: 'right' treats --rect-x as the RIGHT edge (measure+right-align); 'left'=top-left")
    ap.add_argument("--log", action="store_true",
                    help="write diagnostic lines to debug.log on F8 / render-hook (via LogPrintf 0x5A9A30)")
    # --- toast box placement (canvas is 640x480, 16bpp; 3D viewport ~x100..538,y10..352) ---
    ap.add_argument("--region", choices=list(REGIONS), default=None,
                    help="preset rect location for --savemsg rect: "
                         + " | ".join(f"{k}{REGIONS[k]}" for k in REGIONS))
    ap.add_argument("--rect-x", type=int, default=None)
    ap.add_argument("--rect-y", type=int, default=None)
    ap.add_argument("--rect-w", type=int, default=None)
    ap.add_argument("--rect-h", type=int, default=None)
    ap.add_argument("--rect-color", type=lambda s: int(s, 0), default=None, help="16bpp RGB565 (default 0xFFFF white)")
    args = ap.parse_args(argv)
    if not 0 <= args.slot <= 99:
        print("error: --slot must be 0..99", file=sys.stderr); return 2
    savemsg = None if args.savemsg == "none" else args.savemsg
    # resolve rect placement: --region preset first, then explicit --rect-* overrides
    global RECT_X, RECT_Y, RECT_W, RECT_H, RECT_COLOR, TEXT_FONT, TEXT_COLOR, TEXT_ALIGN
    if args.region:
        RECT_X, RECT_Y, RECT_W, RECT_H = REGIONS[args.region]
    for name, val in (("RECT_X", args.rect_x), ("RECT_Y", args.rect_y),
                      ("RECT_W", args.rect_w), ("RECT_H", args.rect_h), ("RECT_COLOR", args.rect_color),
                      ("TEXT_FONT", args.text_font), ("TEXT_COLOR", args.text_color), ("TEXT_ALIGN", args.text_align)):
        if val is not None:
            globals()[name] = val

    try:
        data = args.exe.read_bytes()
        cave, sr_off, disp_off, render_off = build_cave(args.slot, savemsg, args.log)
        already = data[off(ENTRY_VA):off(ENTRY_VA) + 5] == entry_detour()
        writing = args.apply or (args.restore and (args.in_place or args.output))

        if not writing:
            name = "patched build" if already else check_target(data, args.force)
            print(f"[dry run] {args.exe}  ({name})  slot={args.slot}  savemsg={args.savemsg}  cave {CAVE_VA:#x}..{CAVE_VA+len(cave):#x} ({len(cave)} B)")
            hooks = [(ENTRY_VA, ENTRY_ORIG, "A entry     "), (SRHOOK_VA, SRHOOK_ORIG, "B sr-skip   "),
                     (DISP_VA, DISP_ORIG, "C dispatch  ")]
            if savemsg:
                hooks.append((RENDER_VA, RENDER_ORIG, "D render    "))
            for va, orig, what in hooks:
                print(f"  hook {what} {va:#x}: {data[off(va):off(va)+len(orig)].hex(' ')[:23]}...")
            toast = f" + on-screen '{'QUICK SAVED'}' via {args.savemsg}" if savemsg else ""
            print(f"  keys(GetAsyncKeyState)  F8=Quick-Save (+chime{toast})   F9=Quick-Load   -> save\\game{args.slot:02d}.sav")
            print("  note: apply flips BEGTEXT writable (cave holds mutable flags); restore clears it")
            if already:
                print("  status: already patched (--restore to revert)")
            else:
                try:
                    verify_patchable(data, cave, savemsg); print("  status: ready (--apply to write)")
                except PatchError as e:
                    print(f"  status: NOT patchable ({e})")
            return 0

        new = restore(data, args.slot, savemsg, args.log) if args.restore else (check_target(data, args.force), apply(data, args.slot, savemsg, args.log))[1]
        dest = write_result(args.exe, data, new, args.output, args.in_place)
        print(f"[{'restored' if args.restore else 'applied'}] {dest}   (slot {args.slot})")
        print(f"  input  SHA-256: {sha256(data)}")
        print(f"  output SHA-256: {sha256(new)}")
        return 0
    except PatchError as e:
        print(f"error: {e}", file=sys.stderr); return 2


if __name__ == "__main__":
    raise SystemExit(main())
