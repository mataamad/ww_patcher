#!/usr/bin/env python3
"""Gareth intro cutscene — restore retail 1.0's talk-gesture cadence, SCOPED TO GARETH ONLY.

THE REGRESSION (confirmed retail-disc1 vs GOG/HP, see analysis/cutscene-anim/README-anim-sync.md):
ShopMsgStartDialog_ (0x54AB28) sizes the number of talk gestures per dialogue line from a text-derived
"display time" `disp`, gated against fixed thresholds (2nd gesture at disp>2500ms=0x9C4, 3rd at
disp>5000ms=0x1388). A patch HALVED the formula:
    retail 1.0 :  disp = strlen*50 + 1000   (out-of-line helper 0x4A526C)
    patched    :  disp = strlen*25 + 500    (inlined @0x54ABAA..0x54ABB8)  <-- half
so patched builds queue HALF the gestures per line -> Gareth does one gesture then stands for the
rest of a long voice line. The halving was almost certainly deliberate for guild/shop NPCs (they
were over-gesturing), so we DON'T want to undo it globally.

THE FIX (Gareth-only): the Gareth cutscene is bracketed EXACTLY by g_animType (0x90A2A0) == 0x18
(the intro helper @0x4FEA1F hard-codes `mov eax,0x18` before LoadAnim_; guild/shop models pass a
base+offset model id, never the fixed 0x18; the engine's own cutscene slot-clamp keys on ==0x18).
So we DOUBLE `disp` back to the retail value ONLY when g_animType==0x18. Guild/shop dialogue is
untouched (keeps the patched, fewer-gesture behaviour).

Because the restore is conditional it can't be a plain immediate edit; it's a 5-byte detour at
ShopMsgStartDialog_+0x96 (0x54ABBE, the `mov eax,[0x908C8C]` right after `disp` is computed into ECX) into
a ~21-byte cave on the RWX D6PATCH section (deep6lib/pe.py). The cave:
    cmp  dword [0x90A2A0], 0x18     ; Gareth cutscene?
    jne  .skip
    add  ecx, ecx                  ; ecx (disp) *= 2  == retail strlen*50+1000
  .skip:
    mov  eax, [0x908C8C]           ; displaced original instruction
    jmp  0x54ABC3                  ; back (next insn `mov esi,ecx` propagates the doubled disp to ESI)
ECX holds disp on entry (from `lea ecx,[eax+0x1F4]` @0x54ABB8); AnimRandSeq_ preserves ECX/ESI
(push/pop), so both thresholds (cmp ecx,0x9C4 @0x54ABE9; cmp esi,0x1388 @0x54ABF9) see the doubled
value. Flags are clobbered harmlessly (the next flag consumer follows a fresh `cmp eax,-1`).

Wired into scripts/apply-merged.py as feature "cutscene-anim". Dry-run default. --restore reverts the detour and drops the section (NOT byte-identical: the
appended section leaves alignment padding — always build from the pristine exe_variants base).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from deep6lib import asm, pe  # noqa: E402
from deep6lib.files import PatchError, check_target, sha256, write_result  # noqa: E402
from deep6lib.patch import Alloc, hook, jmp, off, place_cave  # noqa: E402


# --- hook site + globals -----------------------------------------------------
HOOK_VA = 0x0054ABBE                     # `mov eax,[0x908C8C]` (5 bytes) — right after disp -> ECX
HOOK_ORIG = b"\xA1\x8C\x8C\x90\x00"      # mov eax, dword ptr [0x908C8C]
CONT_VA = 0x0054ABC3                     # `mov esi, ecx` — resume here (NOT displaced)
ANIM_TYPE = 0x0090A2A0                   # g_animType; ==0x18 while Gareth's cutscene model is loaded
GARETH_ANIM_TYPE = 0x18
GREETID_VA = 0x00908C8C                  # operand of the displaced instruction

def build_cave(base_va: int) -> bytes:
    """The conditional-double cave (entry at offset 0). Assembled via keystone (deep6lib.asm);
    byte-for-byte equivalent to the former hand-encoded build."""
    return asm.assemble("\n".join([
        f"cmp dword ptr [{ANIM_TYPE}], {GARETH_ANIM_TYPE}",   # Gareth cutscene?
        "jne skip",
        "add ecx, ecx",                                       # disp *= 2 (retail strlen*50+1000)
        "skip:",
        f"mov eax, dword ptr [{GREETID_VA}]",                 # displaced original instruction
        f"jmp {CONT_VA}",                                     # back (next insn propagates doubled disp)
    ]), base_va)


def feat_cutscene_anim(out, sec, alloc, subs) -> str:
    va, (body,) = place_cave(out, sec, alloc, lambda v: (build_cave(v),))
    hook(out, HOOK_VA, HOOK_ORIG, jmp(HOOK_VA, va), "cutscene-anim")
    return f"cutscene-anim: {len(body)} B @ {va:#x}, Gareth's retail gesture count (hook {HOOK_VA:#x})"


def is_patched(data: bytes) -> bool:
    return data[off(HOOK_VA)] == 0xE9


def apply(data: bytes) -> bytes:
    new, sec = pe.add_section(data)
    out = bytearray(new)
    feat_cutscene_anim(out, sec, Alloc(sec), {})
    return bytes(out)


def restore(data: bytes) -> bytes:
    if not is_patched(data):
        raise PatchError("hook site is not this patch's detour; nothing to restore.")
    if pe.find_section(data) is None:
        raise PatchError("no D6PATCH section; not an exe this script built.")
    out = bytearray(data)
    out[off(HOOK_VA):off(HOOK_VA) + 5] = HOOK_ORIG
    clean = pe.remove_section(bytes(out))
    if apply(clean) != data:          # the section holds every feature's code, not only this one's
        raise PatchError("this exe contains other patches too (a merged build?). Removing the section would "
                         "break them; go back to the .bak or the original exe instead.")
    return clean


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("exe", type=Path)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--restore", action="store_true")
    ap.add_argument("--output", type=Path)
    ap.add_argument("--in-place", action="store_true")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args(argv)

    try:
        data = args.exe.read_bytes()
        name = "patched build" if is_patched(data) else check_target(data, args.force)
        if not (args.apply or args.restore):
            state = "already patched (--restore to revert)" if is_patched(data) else "ready (--apply to write)"
            print(f"[dry run] {args.exe}  ({name}): {state}")
            return 0
        new = restore(data) if args.restore else apply(data)
        dest = write_result(args.exe, data, new, args.output, args.in_place)
        print(f"[{'restored' if args.restore else 'patched'}] {dest}  sha256={sha256(new)}")
        return 0
    except RuntimeError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
