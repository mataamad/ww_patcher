#!/usr/bin/env python3
"""apply-teleport.py -- merged build + F7/F11 teleport hotkeys (testing aid).

  F7   pick the next destination (its name shows at the bottom of the screen)
  F11  go there
  F12  remove enemies near the party (testing only; also removes quest enemies in range)

Builds the full merged feature set (scripts/apply-merged.py) from the pristine hotfix2 exe and adds
teleport and the Serpent Temple height fix (apply-serpent-height.py), so one exe has everything. The normal merged build has
the same height fix and no teleport (that is only registered here). Works only while adventuring (outdoors/dungeons),
single-player, and not while the selected PC is in Talk / Disarm mode.

Everything is done with the game's own routines -- see teleport/README.md for the RE:

  poll    hook @0x49492A, the in-world loop's `call CheckPartyWipe_`. Right after that call the
          loop itself runs NewSpokeSegment_ when _gSegLoadSeg != _gSpokeNumber, i.e. changing map is
          just a write to _gSegLoadSeg.
  arrive  hook @0x49416E, NewSpokeSegment_'s `call LoadSpokeSegment_` (loads the world). It
          runs before the party is re-inserted in the object grid, so valid coordinates MUST be
          written here: the party still has coordinates relative to the old dungeon, and the grid
          insert (AddOList_) is a fatal error when a position is off the map.
  finish  on the first frame after arrival: map entrances use AssignPartyCamera_ (the routine that
          places a new party); dungeon spots use 0x4DF578 (the Portal spell's mover).

COORDINATES: x, y, z with **y UP**. Dungeon objects are stored relative to their BSP, whose world
origin is only known at run time: world = [_bspListBSP[seg] + 0x118EC] + local*16. seg is 1-based in
the order LoadSpokeSegment_ loads them (map 2: TEMPLEB = 1, TEMPLEA = 2).

Usage:
    python scripts/apply-teleport.py --output deep6-teleport-v2.exe
    python scripts/apply-teleport.py --list
"""
from __future__ import annotations

import argparse
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
from deep6lib import asm, primitives as P  # noqa: E402
from deep6lib.files import BASE_SHA, NOCD_EXE, atomic_write, load_script, sha256  # noqa: E402
from deep6lib.patch import call, hook, place_cave  # noqa: E402


VK_PICK, VK_GO, VK_CLEAR = 0x76, 0x7A, 0x7B   # F7, F11, F12
POLL_SITE, POLL_TARGET = 0x0049492A, 0x004943B0      # call CheckPartyWipe_
LOAD_SITE, LOAD_TARGET = 0x0049416E, 0x00483038      # call LoadSpokeSegment_

G_STATE, G_NET = 0x005D21CC, 0x005D218F
G_TOWN, G_SPOKE, G_SEGSEG, G_SEGBSP = 0x005D27DC, 0x005D27E0, 0x005D27E4, 0x005D27E8
G_ENTRY_NUM = 0x005D792C                     # _gSpokeEntryNum: which town gate (maps 0, 3, 11)
G_CAMSNAP = 0x005D27C0                       # set by the game's own mover for the followed PC
G_PLAYER = 0x00617980
G_PCCOUNT, G_PARTY = 0x006B729C, 0x0065F180
G_TAC, G_MODE = 0x006B72AC, 0x006B50C0
G_ENTCOUNT = 0x005D280C                      # _gCreaturesN: number of creature slots in use
VIEW_ANGLE = 0x006281E4                      # per PC, stride 12
FN_FACE, FN_REMOVE = 0x0049500C, 0x004A4138  # Monster_UpdateMatrix_ (applies yaw), MonsterClear_
CLEAR_RANGE = 12800.0                        # world units (800 dungeon units)
G_BSPS, BSP_ORIGIN = 0x00605170, 0x118EC
ENTRY_X, ENTRY_Y, ENTRY_Z = 0x006B72CC, 0x006B72D0, 0x006B72C8   # x, height, z (see 0x489D20 stores)
ENT_ACTIVE, ENT_POS, ENT_MOUNT, ENT_STRIDE = 0x00628378, 0x00628380, 0x006285E2, 0x2A8
ENT_NPC = 0x00628488                         # nonzero = talking NPC
FN_ENTRY_COORDS, FN_PLACE_AT_ENTRY, FN_MOVE_ENTITY = 0x00489D20, 0x00489EF8, 0x004DF578
FN_TEXT, FN_TEXTWIDTH = 0x00425114, 0x00424DCC
GETASYNC = 0x00D8032C
TEXT_FONT, TEXT_COLOR, TEXT_RIGHT, TEXT_Y = 6, 0x0F, 509, 425     # same proven spot as the save toast
SHOW_FRAMES = 240

# (name, map, gate) for map entrances;
# (name, map, seg, (x, y, z) dungeon-local y up, yaw 0..0x3FF: 0x200 = towards -x, 0x300 = towards -z) for spots.
DESTINATIONS = [
    ("SERPENT TEMPLE - BEFORE THE TIGHT SPOT", 2, 1, (-3780.0, -1672.0, 864.0), 0x200),
    ("SERPENT TEMPLE - PAST THE TIGHT SPOT", 2, 1, (-4448.0, -1532.0, 784.0), 0x300),
    ("SERPENT TEMPLE - OUTSIDE", 2, 0),
    ("BRIMLOCH ROON - LAND GATE", 3, 0),
    ("BRIMLOCH ROON - PORT SIDE", 11, 1),
    ("SHRINE OF ANEPHAS", 10, 0),
    ("ISHAD N'HA - BRIMLOCH SIDE", 3, 1),
    ("ISHAD N'HA - VALEIA SIDE", 0, 2),
    ("VALEIA - GATE 1", 0, 0),
    ("VALEIA - GATE 2", 0, 1),
    ("CRYPT", 1, 0),
    ("SHURUGEON", 4, 0),
    ("MINES", 5, 0),
    ("OGRE CAVES", 6, 0),
    ("DRAGON CAVES", 7, 0),
    ("LICH", 8, 0),
    ("SUNKEN CITY", 9, 0),
    ("PYRAMID", 12, 0),
]
LIVE_MARK = b"D6T teleport-v4 live"
ENTRY_SIZE = 28              # name ptr, map, seg (0 = entrance), gate or yaw (float), x, y, z


def _table(base: int):
    """[entries][strings]; returns (blob, busy-string VA, cleared-string VA)."""
    strings, ptrs = bytearray(), []
    sbase = base + ENTRY_SIZE * len(DESTINATIONS)
    for d in DESTINATIONS:
        ptrs.append(sbase + len(strings))
        strings += b"F11 > " + d[0].encode("ascii") + b"\0"
    busy = sbase + len(strings)
    strings += b"LEAVE TALK MODE FIRST\0"
    cleared = sbase + len(strings)
    strings += b"NEARBY ENEMIES REMOVED\0"
    logs = {}
    for key, text in (("L_LIVE", LIVE_MARK), ("L_GO", b"D6T go: %s"),
                      ("L_SLOT", b"D6T removing creature slot %d"), ("L_CLEAR", b"D6T removed %d creatures")):
        logs[key] = sbase + len(strings)
        strings += text + b"\0"
    rows = bytearray()
    for d, p in zip(DESTINATIONS, ptrs):
        if len(d) == 5:
            _, town, seg, xyz, yaw = d
            rows += struct.pack("<3i4f", p, town, seg, yaw, *(v * 16.0 for v in xyz))
        else:
            _, town, gate = d
            rows += struct.pack("<4i3f", p, town, 0, gate, 0, 0, 0)
    return bytes(rows + strings), busy, cleared, logs


def _edge(vk: int, flag: int, tag: str, no: str) -> str:
    return f"""
    push {vk}
    call dword ptr cs:[{GETASYNC}]
    xor edx, edx
    test ax, ax
    jns up_{tag}
    inc edx
up_{tag}:
    mov cl, byte ptr [{flag}]
    mov byte ptr [{flag}], dl
    test dl, dl
    jz {no}
    test cl, cl
    jnz {no}
"""


def _poll(A) -> str:
    return f"""
    pushad
    cmp byte ptr [{G_NET}], 0
    jne out
    cmp dword ptr [{G_STATE}], 4
    jne out
    cmp byte ptr [{A['LIVE']}], 0
    jne marked
    mov byte ptr [{A['LIVE']}], 1
    {P.log(A['L_LIVE'])}
marked:
    mov eax, dword ptr [{A['PEND']}]
    mov dword ptr [{A['PEND']}], 0
    cmp eax, 2
    jne keys
    call entry_esi
    call finish
    jmp out
keys:
{_edge(VK_PICK, A['WD1'], 'pick', 'no_pick')}
    mov eax, dword ptr [{A['CUR']}]
    inc eax
    cmp eax, {len(DESTINATIONS)}
    jb pick_ok
    xor eax, eax
pick_ok:
    mov dword ptr [{A['CUR']}], eax
    call entry_esi
    mov eax, dword ptr [esi]
    call show
no_pick:
{_edge(VK_CLEAR, A['WD3'], 'clear', 'no_clear')}
    call clear_near
    mov eax, {A['CLEARED']}
    call show
no_clear:
{_edge(VK_GO, A['WD2'], 'go', 'out')}
    mov eax, dword ptr [{G_TAC}]
    mov eax, dword ptr [eax*4 + {G_MODE}]
    cmp eax, 0x21
    je busy
    cmp eax, 0x24
    je busy
    cmp dword ptr [{A['CUR']}], 0
    jge go_ok
    mov dword ptr [{A['CUR']}], 0
go_ok:
    call entry_esi
    mov eax, dword ptr [esi]
    call show
    {P.logf(A['L_GO'], ['esi'])}
    mov eax, dword ptr [esi + 4]
    cmp eax, dword ptr [{G_TOWN}]
    jne other_map
    call finish
    jmp out
other_map:
    mov dword ptr [{G_SPOKE}], eax
    mov dword ptr [{G_SEGSEG}], -1
    mov dword ptr [{G_SEGBSP}], -1
    mov dword ptr [{A['PEND']}], 1
    jmp out
busy:
    mov eax, {A['BUSY']}
    call show
out:
    popad
    jmp {POLL_TARGET}

show:
    mov dword ptr [{A['MSG']}], eax
    mov dword ptr [{A['TIMER']}], {SHOW_FRAMES}
    ret

entry_esi:
    mov esi, dword ptr [{A['CUR']}]
    imul esi, esi, {ENTRY_SIZE}
    add esi, {A['TABLE']}
    ret

finish:
    cmp dword ptr [esi + 8], 0
    jne spot
    push dword ptr [{G_ENTRY_NUM}]
    mov eax, dword ptr [esi + 12]
    mov dword ptr [{G_ENTRY_NUM}], eax
    mov eax, dword ptr [{G_PLAYER}]
    call {FN_PLACE_AT_ENTRY}
    pop dword ptr [{G_ENTRY_NUM}]
    mov dword ptr [{G_CAMSNAP}], 1
    ret
spot:
    call spot_pos
    test eax, eax
    jz spot_done
    xor edi, edi
spot_next:
    cmp edi, dword ptr [{G_PCCOUNT}]
    jge spot_done
    mov eax, dword ptr [edi*4 + {G_PARTY}]
    imul ecx, eax, {ENT_STRIDE}
    cmp word ptr [ecx + {ENT_ACTIVE}], 0
    je spot_skip
    mov edx, dword ptr [esi + 12]
    mov dword ptr [ecx + {ENT_POS + 12}], 0
    mov dword ptr [ecx + {ENT_POS + 16}], edx
    mov dword ptr [ecx + {ENT_POS + 20}], 0
    lea ebx, [eax + eax*2]
    mov dword ptr [ebx*4 + {VIEW_ANGLE}], edx
    mov dword ptr [ebx*4 + {VIEW_ANGLE - 4}], 0
    mov dword ptr [ebx*4 + {VIEW_ANGLE + 4}], 0
    mov ebx, eax
    lea eax, [ecx + {ENT_POS - 16}]
    call {FN_FACE}
    mov eax, ebx
    imul ecx, eax, {ENT_STRIDE}
    mov ecx, dword ptr [ecx + {ENT_MOUNT}]
    sar ecx, 16
    cmp ecx, -1
    je on_foot
    mov eax, ecx
on_foot:
    mov edx, {A['POS']}
    call {FN_MOVE_ENTITY}
spot_skip:
    inc edi
    jmp spot_next
spot_done:
    ret

clear_near:
    mov dword ptr [{A['COUNT']}], 0
    mov ebx, dword ptr [{G_PARTY}]
    imul ebx, ebx, {ENT_STRIDE}
    mov esi, 6
clear_next:
    cmp esi, dword ptr [{G_ENTCOUNT}]
    jge clear_done
    imul edi, esi, {ENT_STRIDE}
    cmp word ptr [edi + {ENT_ACTIVE}], 0
    je clear_skip
    cmp dword ptr [edi + {ENT_ACTIVE - 8}], 0
    je clear_skip
    cmp dword ptr [edi + {ENT_ACTIVE - 4}], 0
    je clear_skip
    cmp dword ptr [edi + {ENT_NPC}], 0
    jne clear_skip
    xor ecx, ecx
clear_axis:
    fld dword ptr [edi + ecx*4 + {ENT_POS}]
    fsub dword ptr [ebx + ecx*4 + {ENT_POS}]
    fabs
    fcomp dword ptr [{A['RANGE']}]
    fnstsw ax
    sahf
    ja clear_skip
    inc ecx
    cmp ecx, 3
    jb clear_axis
    inc dword ptr [{A['COUNT']}]
    push ebx
    push esi
    push esi
    push {A['L_SLOT']}
    call {P.LOGPRINTF}
    add esp, 8
    mov eax, esi
    call {FN_REMOVE}
    pop esi
    pop ebx
clear_skip:
    inc esi
    jmp clear_next
clear_done:
    {P.logf(A['L_CLEAR'], [A['COUNT']])}
    ret

spot_pos:
    mov eax, dword ptr [esi + 8]
    mov eax, dword ptr [eax*4 + {G_BSPS}]
    test eax, eax
    jz no_bsp
    fld dword ptr [esi + 16]
    fadd dword ptr [eax + {BSP_ORIGIN}]
    fstp dword ptr [{A['POS']}]
    fld dword ptr [esi + 20]
    fadd dword ptr [eax + {BSP_ORIGIN + 4}]
    fstp dword ptr [{A['POS'] + 4}]
    fld dword ptr [esi + 24]
    fadd dword ptr [eax + {BSP_ORIGIN + 8}]
    fstp dword ptr [{A['POS'] + 8}]
no_bsp:
    ret

arrive:
    call {LOAD_TARGET}
    cmp dword ptr [{A['PEND']}], 1
    jne arrive_ret
    pushad
    call entry_esi
    mov dword ptr [{A['PEND']}], 0
    mov eax, dword ptr [{G_TOWN}]
    cmp eax, dword ptr [esi + 4]
    jne arrive_end
    cmp dword ptr [esi + 8], 0
    je at_gate
    call spot_pos
    test eax, eax
    jnz put_party
at_gate:
    push dword ptr [{G_ENTRY_NUM}]
    mov eax, dword ptr [esi + 12]
    mov dword ptr [{G_ENTRY_NUM}], eax
    call {FN_ENTRY_COORDS}
    pop dword ptr [{G_ENTRY_NUM}]
    fild dword ptr [{ENTRY_X}]
    fstp dword ptr [{A['POS']}]
    fild dword ptr [{ENTRY_Y}]
    fstp dword ptr [{A['POS'] + 4}]
    fild dword ptr [{ENTRY_Z}]
    fstp dword ptr [{A['POS'] + 8}]
put_party:
    xor edi, edi
put_next:
    cmp word ptr [edi + {ENT_ACTIVE}], 0
    je put_skip
    mov eax, dword ptr [{A['POS']}]
    mov dword ptr [edi + {ENT_POS}], eax
    mov eax, dword ptr [{A['POS'] + 4}]
    mov dword ptr [edi + {ENT_POS + 4}], eax
    mov eax, dword ptr [{A['POS'] + 8}]
    mov dword ptr [edi + {ENT_POS + 8}], eax
put_skip:
    add edi, {ENT_STRIDE}
    cmp edi, {ENT_STRIDE * 6}
    jb put_next
    mov dword ptr [{G_SEGSEG}], -1
    mov dword ptr [{G_SEGBSP}], -1
    mov dword ptr [{A['PEND']}], 2
arrive_end:
    popad
arrive_ret:
    ret
"""


def _render(A) -> str:
    return f"""
    cmp dword ptr [{A['TIMER']}], 0
    jle render_done
    pushad
    mov eax, {TEXT_FONT}
    mov edx, dword ptr [{A['MSG']}]
    call {FN_TEXTWIDTH}
    mov ebx, {TEXT_RIGHT}
    sub ebx, eax
    mov edx, dword ptr [{A['MSG']}]
    mov ecx, {TEXT_Y}
    mov eax, {TEXT_FONT}
    push {TEXT_COLOR}
    call {FN_TEXT}
    popad
    dec dword ptr [{A['TIMER']}]
    {P.mark_dirty()}
render_done:
    ret
"""


def _clean(src: str) -> str:
    return "\n".join(s for s in (line.strip() for line in src.split("\n")) if s)


def build_cave(va: int):
    """[vars 0x30][table+strings][poll/arrive code][render]. Returns (blob, poll_va, arrive_va, render_va)."""
    names = ["PEND", "CUR", "MSG", "TIMER", "WD1", "WD2", "WD3", "LIVE", "POS", "RANGE", "COUNT"]
    offs = [0, 4, 8, 12, 16, 17, 18, 19, 20, 32, 36]
    A = {n: va + o for n, o in zip(names, offs)}
    A["TABLE"] = va + 0x30
    table, A["BUSY"], A["CLEARED"], logs = _table(A["TABLE"])
    A.update(logs)
    head = bytearray(0x30)
    struct.pack_into("<i", head, 4, -1)                       # CUR = none picked yet
    struct.pack_into("<f", head, 32, CLEAR_RANGE)
    head += table
    head += b"\0" * (-len(head) % 16)
    poll_va = va + len(head)
    src = _clean(_poll(A))
    code = asm.assemble(src, poll_va)
    # `arrive` = everything from its label on: its length alone gives the offset
    head_src, tail_src = src.split("\narrive:\n")
    stub = head_src + "\narrive:\nnop"
    arrive_off = len(asm.assemble(stub, poll_va)) - 1
    code += b"\xCC" * (-len(code) % 16)
    render_va = poll_va + len(code)
    blob = bytes(head) + code + asm.assemble(_clean(_render(A)), render_va)
    return blob, poll_va, poll_va + arrive_off, render_va


def feat_teleport(out, sec, alloc, subs) -> str:
    va, (blob, poll_va, arrive_va, render_va) = place_cave(out, sec, alloc, build_cave, spare=16)
    hook(out, POLL_SITE, call(POLL_SITE, POLL_TARGET), call(POLL_SITE, poll_va), "teleport/poll")
    hook(out, LOAD_SITE, call(LOAD_SITE, LOAD_TARGET), call(LOAD_SITE, arrive_va), "teleport/arrive")
    subs["render"].append(("teleport-text", render_va))
    return (f"teleport: {len(blob)} B @ {va:#x} (poll {poll_va:#x}, arrive {arrive_va:#x}, render {render_va:#x}), "
            f"{len(DESTINATIONS)} destinations")


def load_merged(height_fix: bool = True, log_moves: bool = False):
    global LIVE_MARK
    m = load_script(HERE / "apply-merged.py")
    if height_fix and not log_moves:                          # exactly the normal build, plus teleport
        m.FEATURES = [*m.FEATURES, ("teleport", feat_teleport)]
        return m
    LIVE_MARK = b"D6T teleport-v2 live"
    height = load_script(HERE / "apply-serpent-height.py")
    height.LOG = True
    if not height_fix:                                        # control build: same code and logging, no limit
        height.CAP = 65536.0
        height.CAP_BITS = struct.unpack("<I", struct.pack("<f", height.CAP))[0]
        LIVE_MARK = b"D6T NO HEIGHT FIX live"
    # the normal build's silent height fix hooks the same place, so the logging one replaces it
    m.FEATURES = [*(f for f in m.FEATURES if f[0] != "serpent-height"), ("teleport", feat_teleport),
                  ("serpent-height", height.feat_serpent_height)]
    return m


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--exe", type=Path, default=NOCD_EXE, help="pristine hotfix2 exe")
    ap.add_argument("--output", type=Path)
    ap.add_argument("--list", action="store_true", help="list destinations")
    ap.add_argument("--no-height-fix", action="store_true",
                    help="control build for comparing: Serpent Temple height fix off, its logging kept")
    ap.add_argument("--log-moves", action="store_true",
                    help="swap in the logging variant of the height fix (deep6-teleport-v2)")
    a = ap.parse_args()
    if a.list:
        for i, d in enumerate(DESTINATIONS, 1):
            print(f"{i:2} map {d[1]:2}  {d[0]}")
        return 0
    m = load_merged(not a.no_height_fix, a.log_moves)
    base = a.exe.read_bytes()
    if sha256(base) != BASE_SHA:
        raise SystemExit("base is not the pristine hotfix2 exe; refusing")
    out, _, report = m.build(base)
    m.print_report(report)
    if a.output:
        atomic_write(a.output, out)
        print(f"wrote {a.output}  sha256 {sha256(out)}")
    else:
        print("(dry run: pass --output to write)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
