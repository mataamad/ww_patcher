#!/usr/bin/env python3
"""apply-serpent-height.py -- let characters through the flooded Serpent Temple tunnel.

THE BUG
-------
World movement goes through `world_move_` 0x52B014. In TEMPLEB the party cannot leave the deep
flooded tunnel: on the underwater slope towards the idol cave everybody stops at local x -3947, y -1600,
at every z across the tunnel (two runs without this fix, 0 crossings). The routine reads the creature's
own model height (entity +0x5C, 0x6283CC + idx*0x2A8, world units); every party member is set to exactly
1536 (InitPCToMonster_ 0x49796C, no matter the race). Lowering that height lets the party through.
WHAT the head runs into is NOT known: replaying the climb offline with the real movement code and the
bare map (world objects and creatures left out) does not stop at 1536 either. See serpent-idol-fix/README.md.

THE FIX
-------
Detour the movement routine's entry. While it runs for a party member (entity 0..5) on map 2, the
height it reads is limited to CAP; the real value is put back before returning. Nothing else sees
the change (combat, camera, other maps, monsters) and no game data is edited.

Wired into scripts/apply-merged.py as feature "serpent-height" (LOG = False: just the fix).
apply-teleport.py --log-moves uses the LOG = True variant, which also writes D6T lines to debug.log; that variant
is the one confirmed in-game (2026-12-22, several crossings).
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from deep6lib import asm, primitives as P  # noqa: E402
from deep6lib.patch import hook, jmp, place_cave  # noqa: E402

SITE, RESUME = 0x0052B014, 0x0052B019
ORIG = bytes.fromhex("5351525657")               # push ebx/ecx/edx/esi/edi
G_TOWN, HEIGHT, POS, STRIDE = 0x005D27DC, 0x006283CC, 0x00628380, 0x2A8
G_BSP1, BSP_ORIGIN = 0x00605174, 0x118EC         # first dungeon segment (TEMPLEB on map 2)
PC_REC, PC_STRIDE = 0x006500F0, 0x27F8           # character record: shorts +0x18, +0x1A, +0x130 (model id)
TEMPLE_MAP = 2
LOG = False                                      # True: also log heights and moves (test builds)
CAP = 80 * 16.0                                  # world units; characters are 96 * 16
CAP_BITS = struct.unpack("<I", struct.pack("<f", CAP))[0]
LOG_BLOCKED, LOG_MOVING = 30, 120                # one debug.log line per this many calls, per character

# debug.log lines (positions are temple-local units, y up):
#   D6T height ...  once per character whenever its height changes, on any map
#   D6T blocked/moved ...  temple only. hit = what stopped the body: 0 = the map itself (walls, floor,
#   ceiling) or a door/prop, 0x2000xxxx = creature slot xxxx, 0x8/0x4 prefixes = items/props
FMT_HEIGHT = b"D6T height pc%d = %d world, %d local (ids %d %d model %d)\0"
FMT_MOVE = b"D6T %s pc%d h%d from %d %d %d want %d %d %d got %d %d %d hit %x\0"


def _clean_source() -> str:
    """The fix alone. EAX = move struct; the original preserves every other register, and so does this."""
    return f"""
    cmp dword ptr [{G_TOWN}], {TEMPLE_MAP}
    jne orig
    push ebx
    mov ebx, dword ptr [eax + 0xc]
    test byte ptr [ebx + 0x73], 0x20
    jz not_pc
    movzx ebx, word ptr [ebx + 0x70]
    cmp ebx, 6
    jae not_pc
    imul ebx, ebx, {STRIDE}
    cmp dword ptr [ebx + {HEIGHT}], {CAP_BITS}
    jle not_pc
    push dword ptr [ebx + {HEIGHT}]
    mov dword ptr [ebx + {HEIGHT}], {CAP_BITS}
    call orig
    pop dword ptr [ebx + {HEIGHT}]
    pop ebx
    ret
not_pc:
    pop ebx
orig:
    push ebx
    push ecx
    push edx
    push esi
    push edi
    jmp {RESUME}
"""


def _source(v: dict) -> str:
    def local(axis: int, src: str) -> str:
        return f"""
    fld dword ptr [{src}]
    fsub dword ptr [edi + {BSP_ORIGIN + 4 * axis}]
    fmul dword ptr [{v['SIXTEENTH']}]
    push eax
    fistp dword ptr [esp]"""

    def triple(fmt: str) -> str:                  # pushed z, y, x so they print x y z
        return "".join(local(a, fmt.format(4 * a)) for a in (2, 1, 0))

    return f"""
    push ebx
    mov ebx, dword ptr [eax + 0xc]
    test byte ptr [ebx + 0x73], 0x20
    jz not_pc
    movzx ebx, word ptr [ebx + 0x70]
    cmp ebx, 6
    jb is_pc
not_pc:
    pop ebx
orig:
    push ebx
    push ecx
    push edx
    push esi
    push edi
    jmp {RESUME}

is_pc:
    push ebp
    mov ebp, esp
    push esi
    push edi
    mov esi, eax
    mov edi, ebx
    imul ebx, ebx, {STRIDE}
    push dword ptr [ebx + {POS + 8}]
    push dword ptr [ebx + {POS + 4}]
    push dword ptr [ebx + {POS}]
    push dword ptr [ebx + {HEIGHT}]
    cmp dword ptr [{G_TOWN}], {TEMPLE_MAP}
    jne run
    cmp dword ptr [ebx + {HEIGHT}], {CAP_BITS}
    jle run
    mov dword ptr [ebx + {HEIGHT}], {CAP_BITS}
run:
    call orig
    push eax
    mov eax, dword ptr [ebp - 24]
    mov dword ptr [ebx + {HEIGHT}], eax
    pushad
    call report
    popad
    pop eax
    lea esp, [ebp - 8]
    pop edi
    pop esi
    pop ebp
    pop ebx
    ret

report:
    mov eax, dword ptr [ebp - 24]
    cmp eax, dword ptr [edi*4 + {v['LASTH']}]
    je same_height
    mov dword ptr [edi*4 + {v['LASTH']}], eax
    imul ecx, edi, {PC_STRIDE}
    movsx eax, word ptr [ecx + {PC_REC + 0x130}]
    push eax
    movsx eax, word ptr [ecx + {PC_REC + 0x1A}]
    push eax
    movsx eax, word ptr [ecx + {PC_REC + 0x18}]
    push eax
    fld dword ptr [ebp - 24]
    fmul dword ptr [{v['SIXTEENTH']}]
    push eax
    fistp dword ptr [esp]
    fld dword ptr [ebp - 24]
    push eax
    fistp dword ptr [esp]
    push edi
    push {v['FMT_HEIGHT']}
    call {P.LOGPRINTF}
    add esp, 28
same_height:
    cmp dword ptr [{G_TOWN}], {TEMPLE_MAP}
    jne report_done
    fld dword ptr [ebp - 20]
    fsub dword ptr [esi]
    fabs
    fld dword ptr [ebp - 12]
    fsub dword ptr [esi + 8]
    fabs
    faddp st(1), st
    fcom dword ptr [{v['ONE']}]
    fnstsw ax
    sahf
    jb standing
    fld dword ptr [ebx + {POS}]
    fsub dword ptr [esi]
    fabs
    fld dword ptr [ebx + {POS + 8}]
    fsub dword ptr [esi + 8]
    fabs
    faddp st(1), st
    fadd st(0), st(0)
    fcompp
    fnstsw ax
    sahf
    jb blocked
    dec dword ptr [edi*4 + {v['NMOVE']}]
    jg report_done
    mov dword ptr [edi*4 + {v['NMOVE']}], {LOG_MOVING}
    mov edx, {v['S_MOVED']}
    jmp write
standing:
    fstp st(0)
report_done:
    ret
blocked:
    dec dword ptr [edi*4 + {v['NBLOCK']}]
    jg report_done
    mov dword ptr [edi*4 + {v['NBLOCK']}], {LOG_BLOCKED}
    mov edx, {v['S_BLOCKED']}
write:
    mov ecx, edi
    mov edi, dword ptr [{G_BSP1}]
    test edi, edi
    jz report_done
    push dword ptr [esi + 0x28]
{triple(f"ebx + {POS} + {{}}")}
{triple("ebp - 20 + {}")}
{triple("esi + {}")}
    fld dword ptr [ebp - 24]
    push eax
    fistp dword ptr [esp]
    push ecx
    push edx
    push {v['FMT_MOVE']}
    call {P.LOGPRINTF}
    add esp, 56
    ret
"""


def build_cave(va: int):
    """LOG off: just the code. LOG on: [vars][strings][code]. Returns (blob, code_va)."""
    if not LOG:
        return asm.assemble(_clean_source(), va), va
    data, v = bytearray(), {}

    def put(name: str, blob: bytes):
        v[name] = va + len(data)
        data.extend(blob)

    put("LASTH", bytes(24))
    put("NMOVE", bytes(24))
    put("NBLOCK", bytes(24))
    put("SIXTEENTH", struct.pack("<f", 1 / 16))
    put("ONE", struct.pack("<f", 1.0))
    put("FMT_HEIGHT", FMT_HEIGHT)
    put("FMT_MOVE", FMT_MOVE)
    put("S_MOVED", b"moved\0")
    put("S_BLOCKED", b"blocked\0")
    data.extend(b"\0" * (-len(data) % 16))
    code_va = va + len(data)
    src = "\n".join(s for s in (line.strip() for line in _source(v).split("\n")) if s)
    return bytes(data) + asm.assemble(src, code_va), code_va


def feat_serpent_height(out, sec, alloc, subs) -> str:
    va, (blob, code_va) = place_cave(out, sec, alloc, build_cave, spare=16)
    hook(out, SITE, ORIG, jmp(SITE, code_va), "serpent-height")
    return f"serpent-height: {len(blob)} B @ {va:#x}, movement height limited to {CAP:.0f} for party members on map 2{'; logs to debug.log' if LOG else ''}"


if __name__ == "__main__":
    raise SystemExit("feature module: build it with scripts/apply-merged.py (or apply-teleport.py for the test build)")
