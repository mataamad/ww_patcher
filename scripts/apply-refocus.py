"""apply-refocus.py -- repaint the whole screen after alt-tab (feature "refocus" in apply-merged.py).

Why it went black: leaving the game loses the video surfaces. The game restores them (Card_RenderScene_)
but never repaints, and most menus only show a new picture when [0x617974] says something changed.
An earlier fix set that flag from the dialogue tick only, so the spell and
skill pickers, save screen, character sheet, journal, map and item boxes stayed black.

Now: when Windows says the game gained or lost focus, changed size or display mode, or when the game
finds its surfaces lost, the next 3 seconds repaint everything. The message pump (0x44CB00), which every
screen loop calls each frame, asks for a full repaint through the game's own Screen_Update_ (it leaves the
3D view alone where there is one) and sets the flag. Town screens clear the flag after the pump, so the
dialogue tick, which they all run next, sets it again.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from deep6lib import asm, primitives as P  # noqa: E402
from deep6lib.patch import hook, jmp, place_cave  # noqa: E402

WNDPROC_SITE, WNDPROC_ORIG = 0x004391F5, bytes.fromhex("3d00010000")      # cmp eax, 0x100 (eax = message)
PUMP_SITE, PUMP_ORIG = 0x0044CB5B, bytes.fromhex("83c41c5a59")            # add esp,0x1c; pop edx; pop ecx
RESTORE_SITES, RESTORE_ORIG = (0x0058BD40, 0x0058BEF2), bytes.fromhex("a130adb200")
HARDWARE, CANVAS, SCREEN_OPEN = 0x005F0C88, 0x005D23F0, 0x00423A48
TIMEGETTIME = 0x00D804C0
MESSAGES = (0x1C, 0x06, 0x05, 0x7E)              # ACTIVATEAPP, ACTIVATE, SIZE, DISPLAYCHANGE
REPAINT_MS = 3000


def _parts(va: int):
    asked, until = va, va + 4
    checks = "".join(f"\n    cmp eax, {m}\n    je ask" for m in MESSAGES)
    yield "wndproc", f"""{checks}
back:
    cmp eax, 0x100
    jmp {WNDPROC_SITE + 5}
ask:
    mov dword ptr [{asked}], 1
    jmp back
"""
    for i, site in enumerate(RESTORE_SITES):
        yield f"restore{i}", f"""
    mov dword ptr [{asked}], 1
    mov eax, dword ptr [0xB2AD30]
    jmp {site + 5}
"""
    yield "pump", f"""
    mov ecx, dword ptr [{asked}]
    or ecx, dword ptr [{until}]
    jz out
    pushad
    call dword ptr cs:[{TIMEGETTIME}]
    cmp dword ptr [{asked}], 0
    je running
    mov dword ptr [{asked}], 0
    lea ecx, [eax + {REPAINT_MS}]
    or ecx, 1
    mov dword ptr [{until}], ecx
running:
    sub eax, dword ptr [{until}]
    jns expired
    cmp dword ptr [{HARDWARE}], 0
    je done
    cmp dword ptr [{CANVAS}], 0
    je done
    call {SCREEN_OPEN}
    {P.mark_dirty()}
    jmp done
expired:
    mov dword ptr [{until}], 0
done:
    popad
out:
    add esp, 0x1c
    pop edx
    pop ecx
    jmp {PUMP_SITE + 5}
"""
    yield "tick", f"""
    cmp dword ptr [{until}], 0
    je quiet
    {P.mark_dirty()}
quiet:
    ret
"""


def build_cave(va: int) -> tuple[bytes, dict[str, int]]:
    blob, at = bytearray(8), {}
    for name, src in _parts(va):
        blob += b"\0" * (-len(blob) % 16)
        at[name] = va + len(blob)
        blob += asm.assemble(src, at[name])
    return bytes(blob), at


def feat_refocus(out, sec, alloc, subs) -> str:
    va, (blob, at) = place_cave(out, sec, alloc, build_cave, spare=32)
    hook(out, WNDPROC_SITE, WNDPROC_ORIG, jmp(WNDPROC_SITE, at["wndproc"]), "refocus/wndproc")
    hook(out, PUMP_SITE, PUMP_ORIG, jmp(PUMP_SITE, at["pump"]), "refocus/pump")
    for i, site in enumerate(RESTORE_SITES):
        hook(out, site, RESTORE_ORIG, jmp(site, at[f"restore{i}"]), f"refocus/restore{i}")
    subs["tick"].append(("refocus", at["tick"]))
    return f"refocus (alt-tab repaint): {len(blob)} B @ {va:#x}, 4 hooks + tick"
