#!/usr/bin/env python3
"""verify-build — structural post-build sanity check for a patched DEEP6 exe.

Diff-driven, so it needs no per-feature knowledge: it compares the built exe against the pristine
base and asserts that EVERY difference is one of:
  * a PE-header edit (add_section bumps NumberOfSections / SizeOfImage + the new section entry), or
  * a well-formed DETOUR at a code site (E9 jmp / E8 call) whose target lands in bytes we actually
    wrote (the cave — the appended D6PATCH section, or the BEGTEXT tail cave), or
  * an in-place code patch (e.g. skill-scroll's 20->0x20 count-cap flips), or
  * cave content (the appended section / the written BEGTEXT slack).
Anything else — a changed byte in a data section or the Borland overlay, or a detour pointing
OUTSIDE the cave — is reported as a FAILURE (that's the class of bug that silently corrupts a build).

It also checks every shared dispatcher (deep6lib.patch.DISPATCHERS): it must have the exact form
Dispatcher.build() gives, and each routine it calls must reach a `ret` without jumping to the game's own
continuation (only the dispatcher does that, once).

Usage:
  python scripts/verify-build.py deep6-merged.exe
  python scripts/verify-build.py OUT.exe --base exe_variants/deep6-gog-1.0b-hotfix2.exe
Exit code 0 = clean, 1 = problems found. Read-only.
"""
from __future__ import annotations

import argparse
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from deep6lib import patch, pe  # noqa: E402
from deep6lib.files import NOCD_EXE  # noqa: E402
from capstone import Cs, CS_ARCH_X86, CS_MODE_32  # noqa: E402  (bundled; deep6lib puts it on the path)

_MD = Cs(CS_ARCH_X86, CS_MODE_32)


def sec_of_off(secs, off):
    return next((s for s in secs if s["raw_ptr"] and s["raw_ptr"] <= off < s["raw_ptr"] + s["raw_size"]), None)


def off_to_va(s, off):
    return s["va"] + (off - s["raw_ptr"])


def va_to_off(secs, va):
    s = next((s for s in secs if s["raw_ptr"] and s["va"] <= va < s["va"] + s["raw_size"]), None)
    return s and s["raw_ptr"] + (va - s["va"])


def diff_runs(a: bytes, b: bytes):
    """Contiguous runs of offsets where a != b (over the common prefix)."""
    n = min(len(a), len(b))
    runs, i = [], 0
    while i < n:
        if a[i] != b[i]:
            j = i
            while j < n and a[j] != b[j]:
                j += 1
            runs.append((i, j))
            i = j
        else:
            i += 1
    return runs


def verify(built: bytes, base: bytes) -> int:
    image = pe.PE(built)
    secs, hdr_end = image.sections(), image.sectbl + image.nsec * 40
    d6 = next((s for s in secs if s["name"] == "D6PATCH"), None)
    problems, notes, hooks = [], [], []

    # bytes we WROTE = the common-region diffs + everything appended past the base EOF (the section)
    changed = set()
    for lo, hi in diff_runs(built, base):
        changed.update(range(lo, hi))
    changed.update(range(len(base), len(built)))

    # --- section sanity -------------------------------------------------------------------------
    if d6:
        rwx = 0xE0000020
        if (d6["flags"] & rwx) != rwx:
            problems.append(f"D6PATCH flags {d6['flags']:#010x} not RWX ({rwx:#x})")
        notes.append(f"D6PATCH @ VA {d6['va']:#x} raw {d6['raw_ptr']:#x} "
                     f"({d6['vsize'] // 1024} KB, flags {d6['flags']:#010x})")
    else:
        notes.append("no D6PATCH section (BEGTEXT-cave build)")

    runs = diff_runs(built, base)

    # Detect INJECTED CAVE region(s): cluster the diffs (bridging small zero-init gaps), and treat a
    # big executable cluster (>64 B span) as a BEGTEXT-tail cave — its content (including internal jmps
    # back to game code) is not a hook and must not be scanned. The appended D6PATCH section is a cave
    # too. Hook detours live at scattered SITES outside these regions.
    clusters = []
    for lo, hi in runs:
        if clusters and lo - clusters[-1][1] <= 24:
            clusters[-1][1] = hi
        else:
            clusters.append([lo, hi])
    cave_regions = []
    for lo, hi in clusters:
        s = sec_of_off(secs, lo)
        if s and (s["flags"] & 0x20000020) and (hi - lo) > 64:
            cave_regions.append((lo, hi))
    if d6:
        cave_regions.append((d6["raw_ptr"], d6["raw_ptr"] + d6["raw_size"]))

    def in_cave(off):
        return any(a <= off < b for a, b in cave_regions)

    # --- classify every diff run in the common region -------------------------------------------
    seen_detours = set()
    for lo, hi in runs:
        if lo < hdr_end:
            notes.append(f"header edit @ file {lo:#x} ({hi - lo} B)  [expected: add_section]")
            continue
        s = sec_of_off(secs, lo)
        if s is None:
            problems.append(f"UNEXPECTED change @ file {lo:#x} ({hi - lo} B): not in any section (overlay?)")
            continue
        if not (s["flags"] & 0x20000020):
            problems.append(f"UNEXPECTED change @ {off_to_va(s, lo):#x} in non-exec section {s['name']} ({hi - lo} B)")
            continue
        if in_cave(lo):
            continue  # injected cave content (its internal jmps to game code are legitimate)
        # A detour's E8/E9 opcode may be a few bytes BEFORE the diff (a call/jmp RETARGET leaves the
        # opcode byte unchanged, so only the rel32 differs). Scan back up to 4 bytes for an E8/E9
        # whose 5-byte target lands in written cave bytes.
        site = None
        for p in range(lo, max(lo - 5, s["raw_ptr"]) - 1, -1):
            if built[p] in (0xE8, 0xE9):
                sva = off_to_va(s, p)
                target = sva + 5 + struct.unpack_from("<i", built, p + 1)[0]
                toff = va_to_off(secs, target)
                if toff is not None and toff in changed:
                    site = (sva, "jmp" if built[p] == 0xE9 else "call", target, s["name"])
                    break
        if site:
            if site[0] not in seen_detours:
                seen_detours.add(site[0])
                hooks.append((*site[:3], True, site[3]))
        else:
            # not a resolvable detour — an in-place code patch (e.g. skill-scroll's 20-cell cap flip),
            # OR a detour whose target is bogus: if it opens with E8/E9 but resolved nowhere, flag it.
            va = off_to_va(s, lo)
            op = built[lo]
            if op in (0xE9, 0xE8):
                tgt = va + 5 + struct.unpack_from("<i", built, lo + 1)[0]
                hooks.append((va, "jmp" if op == 0xE9 else "call", tgt, False, s["name"]))
                problems.append(f"detour @ {va:#x} -> {tgt:#x} does NOT land in written cave bytes")
            else:
                notes.append(f"in-place code patch @ {va:#x}: {built[lo:hi].hex(' ')}  (was {base[lo:hi].hex(' ')})")

    for d in patch.DISPATCHERS:
        _check_dispatcher(built, secs, d, problems, notes)

    # --- report ---------------------------------------------------------------------------------
    print(f"hooks: {len(hooks)}")
    for va, kind, tgt, ok, sec in sorted(hooks):
        print(f"  {va:#010x} {kind:4s} -> {tgt:#010x}  {'OK (into cave)' if ok else '** OUT OF CAVE **'}")
    for n in notes:
        print(f"note: {n}")
    if problems:
        print(f"\nFAIL: {len(problems)} problem(s):")
        for p in problems:
            print(f"  ** {p}")
        return 1
    print(f"\nPASS: {len(hooks)} detours all resolve into the cave; no unexpected changes.")
    return 0


def _dis(built, secs, va, n):
    off = va_to_off(secs, va)
    return list(_MD.disasm(bytes(built[off:off + n]), va)) if off is not None else []


def _check_dispatcher(built, secs, d, problems, notes):
    """Follow the hook at d's site(s) to the dispatcher and check it and every routine it calls."""
    def at(va, n):
        off = va_to_off(secs, va)
        return bytes(built[off:off + n]) if off is not None else b""

    vas = set()
    for site in d.sites:
        code = at(site, 5)
        if code != d.original(site):
            if code[:1] not in (b"\xE8", b"\xE9"):
                problems.append(f"{d.kind} site {site:#x} holds neither its original bytes nor a detour")
                return
            vas.add(site + 5 + struct.unpack_from("<i", code, 1)[0])
        elif d.target:
            vas.add(None)
    if vas <= {None}:
        return                                   # not hooked in this build
    if len(vas) != 1:
        problems.append(f"{d.kind}: only some of its sites are hooked, or they go to different places")
        return
    va = vas.pop()
    calls = []
    for ins in _dis(built, secs, va, 0x80):
        if ins.mnemonic != "call":
            break
        calls.append(_safe_hex(ins.op_str))
    subs = calls[1:] if d.target else calls
    if not subs:
        notes.append(f"{d.kind} hook -> {va:#x} is one feature's own code (standalone build), not a dispatcher")
        return
    want = d.build(va, [("", s) for s in subs])
    if at(va, len(want)) != want:
        problems.append(f"{d.kind} dispatcher @ {va:#x} is not what Dispatcher.build() makes")
    cont = None if d.target else d.sites[0] + len(d.prologue)
    for sub in subs:
        for ins in _dis(built, secs, sub, 0x400):
            if ins.mnemonic == "ret":
                break
            if ins.mnemonic == "jmp" and cont is not None and _safe_hex(ins.op_str) == cont:
                problems.append(f"{d.kind} routine @ {sub:#x} jumps to the continuation {cont:#x}; it must end in ret")
                break
        else:
            problems.append(f"{d.kind} routine @ {sub:#x}: no ret found")
    notes.append(f"{d.kind} dispatcher @ {va:#x}: {len(subs)} routine(s) checked")


def _safe_hex(s):
    try:
        return int(s, 16)
    except ValueError:
        return None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("exe", type=Path)
    ap.add_argument("--base", type=Path, default=NOCD_EXE)
    a = ap.parse_args(argv)
    built = a.exe.read_bytes()
    base = a.base.read_bytes()
    print(f"verify-build: {a.exe.name}  (base {a.base.name}, {len(built) - len(base):+} B)")
    return verify(built, base)


if __name__ == "__main__":
    raise SystemExit(main())
