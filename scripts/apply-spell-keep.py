"""apply-spell-keep.py -- keep each character's spell history through towns, map changes and loading.

Replaces an earlier version that kept its own copy of the last
spell, which (a) overwrote the history the save had just restored with a stale spell after loading,
(b) never noticed spells picked with the history arrows, and (c) still lost the other four entries.

The game already has what is needed: a five-spell history per character, stored in the save. It is only
wiped when a map unloads (InitSpoke_), along with the quick-cast slot, which is not saved. So:
  1. the unload keeps the history, minus spells the character does not know (all of it is still cleared
     the first time, when the memory has never been filled)
  2. clicking the magic button with an empty quick-cast slot uses the newest history entry instead of
     opening the spell list. If that entry is empty or not known, the list opens as before.
Loading a save replaces the history after the unload, so the save's own history wins.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from deep6lib import asm  # noqa: E402
from deep6lib.patch import hook, jmp, place_cave  # noqa: E402

HISTORY, ENTRIES, QUICK = 0x006B3DC8, 5, 0x006B4448        # dwords; -1 = empty. 0x14 bytes / 4 per character
WIPE_SITE, WIPE_ORIG, WIPE_DONE = 0x004840E5, bytes.fromhex("8b5424086bc714"), 0x004840F9
CAST_SITE, CAST_ORIG = 0x0048DE9D, bytes.fromhex("8baf48446b00")   # mov ebp, [edi + QUICK]
BOOK, BOOK_ENTRY, BOOK_SIZE, PC_STRIDE = 0x006500F0 + 0x296 + 2, 0x56, 56, 0x27F8
SPELL_TABLE = 0x005D7D9E                                    # 0x30 per spell; high word = spellbook id
MAX_SPELL = 0xFF


def _source(first: int) -> dict[str, str]:
    known = f"""
known:                                  # esi = character, eax = spell; ZF set if in the spellbook
    cmp eax, {MAX_SPELL}
    ja known_out
    push ecx
    push edx
    imul edx, eax, 0x30
    movzx edx, word ptr [edx + {SPELL_TABLE + 2}]
    test edx, edx
    jz unknown
    push edi
    imul edi, esi, {PC_STRIDE}
    mov ecx, {BOOK_SIZE}
scan:
    cmp dx, word ptr [edi + {BOOK}]
    je found
    add edi, {BOOK_ENTRY}
    dec ecx
    jnz scan
    dec ecx
found:
    pop edi
    pop edx
    pop ecx
    ret
unknown:
    or edx, 1
    pop edx
    pop ecx
known_out:
    ret
"""
    return {
        "wipe": f"""
    push ebx
    push esi
    push edi
    push ebp
    mov esi, edi
    imul ebp, esi, 0x14
    add ebp, {HISTORY}
    xor ebx, ebx
    xor edi, edi
next:
    mov eax, dword ptr [ebp + ebx*4]
    mov dword ptr [ebp + ebx*4], -1
    cmp dword ptr [{first}], 0
    je drop
    call known
    jne drop
    mov dword ptr [ebp + edi*4], eax
    inc edi
drop:
    inc ebx
    cmp ebx, {ENTRIES}
    jb next
    cmp esi, 5
    jb more
    mov dword ptr [{first}], 1
more:
    pop ebp
    pop edi
    pop esi
    pop ebx
    jmp {WIPE_DONE}
{known}""",
        "cast": f"""
    mov ebp, dword ptr [edi + {QUICK}]
    cmp ebp, -1
    jne out
    push eax
    imul eax, esi, 0x14
    mov eax, dword ptr [eax + {HISTORY}]
    call known
    jne none
    mov ebp, eax
    mov dword ptr [edi + {QUICK}], eax
none:
    pop eax
out:
    jmp {CAST_SITE + len(CAST_ORIG)}
{known}"""}


def _asm(src: str, va: int) -> bytes:
    return asm.assemble("\n".join(line.split("#")[0] for line in src.splitlines()), va)


def build_cave(va: int) -> tuple[bytes, dict[str, int]]:
    blob, at = bytearray(4), {}
    for name, src in _source(va).items():
        blob += b"\0" * (-len(blob) % 16)
        at[name] = va + len(blob)
        blob += _asm(src, at[name])
    return bytes(blob), at


def feat_spell_keep(out, sec, alloc, subs) -> str:
    va, (blob, at) = place_cave(out, sec, alloc, build_cave, spare=32)
    for site, orig, name in ((WIPE_SITE, WIPE_ORIG, "wipe"), (CAST_SITE, CAST_ORIG, "cast")):
        hook(out, site, orig, jmp(site, at[name], len(orig)), f"spell-keep/{name}")
    return f"spell-keep: {len(blob)} B @ {va:#x}, 2 hooks"
