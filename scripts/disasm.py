#!/usr/bin/env python3
"""Look around an exe: functions, disassembly, callers, and who touches an address. Read-only.

    syms [regex]              functions by name (case-insensitive)
    dis   NAME|0xVA [n]       disassemble a whole function, or n bytes at an address (default 128)
    calls NAME|0xVA ...       direct calls a function makes, in order
    xref  NAME|0xVA ...       direct callers of a function
    refs  0xVALUE [...]       every use of an absolute address, struct offset or constant:
                              r / W = memory operand read / written, imm = immediate, data = in a data section

Direct calls show the callee (`-> Callee_`). For table contents use scripts/read-data.py. The game's code is
usually quicker to read in the corpus (analysis/disasm, analysis/decompiled/auto).

    python scripts/disasm.py syms "level|skill|exp"
    python scripts/disasm.py dis PCLevelUp_
    python scripts/disasm.py xref GivePCGold_ TakePCGold_
    python scripts/disasm.py refs 0x5d5484                 # the random seed
    python scripts/disasm.py --exe deep6-merged.exe dis 0xdd07f0 64     # patch section
"""
from __future__ import annotations

import argparse
import re
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from deep6lib.files import HP_EXE  # noqa: E402
from deep6lib.image import direct_call_sites, disasm_resync, parse_pe  # noqa: E402
from deep6lib.pe import PE, va_to_off  # noqa: E402
from capstone import Cs, CS_AC_WRITE, CS_ARCH_X86, CS_MODE_32, CS_OP_MEM  # noqa: E402

MD = Cs(CS_ARCH_X86, CS_MODE_32)
MD.detail = True
EXECUTABLE = 0x20000000


def is_direct_call(ins) -> bool:
    return ins.mnemonic == "call" and ins.bytes[0] == 0xE8


def annotate(img, ins) -> str:
    notes = [f"-> {img.name_of(ins.operands[0].imm & 0xFFFFFFFF)}"] if is_direct_call(ins) else []
    for op in ins.operands:
        name = img.name_at.get((op.mem.disp & 0xFFFFFFFF) - img.code_va) if op.type == CS_OP_MEM else None
        if name:
            notes.append(f"{'W' if op.access & CS_AC_WRITE else 'r'}->{name}")
    return "   ; " + "; ".join(notes) if notes else ""


def find(img, target: str, n: int | None):
    """(bytes, VA, title) of a function, or of n bytes at an address in any section."""
    if not target.startswith("0x"):
        syms = img.symbols_by_name().get(target)
        if not syms:
            raise SystemExit(f"{target}: not found (try: syms)")
        s, body = syms[0], img.body(syms[0])
        return body, img.va(s.offset), (f"{s.name}  VA {img.va(s.offset):#010x}  file {img.file_offset(s.offset):#08x}  "
                                        f"size {len(body)} bytes  mod {s.module:#06x}")
    va = int(target, 16)
    for s in PE(img.data).sections():             # raw size: old Borland exes leave the virtual size 0
        if s["raw_ptr"] and s["va"] <= va < s["va"] + s["raw_size"]:
            at = va_to_off(s, va)
            body = img.data[at:min(at + (n or 128), s["raw_ptr"] + s["raw_size"])]
            return body, va, f"VA {va:#010x} ({len(body)} bytes)  {s['name']}  fo={at:#08x}"
    raise SystemExit(f"{target}: not inside a section that is stored in the file")


def cmd_syms(img, pattern=""):
    found = [s for s in img.symbols if re.search(pattern, s.name, re.I)]
    for s in found:
        print(f"{img.va(s.offset):#010x}  fo={img.file_offset(s.offset):#08x}  "
              f"sz={len(img.body(s)):<5}  mod={s.module:#06x}  {s.name}")
    print(f"\n{len(found)} symbol(s)")


def cmd_dis(img, target, n=None):
    body, va, title = find(img, target, int(n, 0) if n else None)
    print(f"; {title}\n;" + "-" * 78)
    for ins in MD.disasm(body, va):
        print(f"{ins.address:08x}  {ins.bytes.hex():<24} {ins.mnemonic:<7} {ins.op_str}{annotate(img, ins)}")


def cmd_calls(img, *targets):
    for target in targets:
        body, va, title = find(img, target, None)
        print(f"=== calls in {title} ===")
        for ins in MD.disasm(body, va):
            if is_direct_call(ins):
                callee = ins.operands[0].imm & 0xFFFFFFFF
                print(f"  {ins.address:08x}  call {callee:#010x}  {img.name_of(callee)}")


def cmd_xref(img, *targets):
    for target in targets:
        syms = ([img.containing_symbol(int(target, 16) - img.code_va)] if target.startswith("0x")
                else img.symbols_by_name().get(target))
        if not syms or syms[0] is None:
            print(f"{target}: not found")
            continue
        sites = direct_call_sites(img, syms[0])
        print(f"=== callers of {syms[0].name} (VA {img.va(syms[0].offset):#010x}): {len(sites)} site(s) ===")
        by_caller: dict[str, list[str]] = {}
        for at, caller in sites:
            by_caller.setdefault(caller.name if caller else "?", []).append(f"{img.va(at):#010x}")
        for name in sorted(by_caller):
            print(f"  {name:<30} @ " + ", ".join(by_caller[name]))


def regions(img):
    """(VA, file offset, size, name, is code) covering the file: each function, and each other section."""
    for s in PE(img.data).sections():
        if s["name"] != "BEGTEXT" and s["raw_ptr"]:
            yield s["va"], s["raw_ptr"], s["raw_size"], s["name"], bool(s["flags"] & EXECUTABLE)
    ends = img.offsets[1:] + [img.code_size]
    for start, end in zip([0] + img.offsets, [img.offsets[0]] + ends):
        yield img.va(start), img.file_offset(start), end - start, img.name_at.get(start, "?"), True


def cmd_refs(img, *values):
    for value in values:
        target = int(value, 0) & 0xFFFFFFFF
        pattern, rows = struct.pack("<I", target), []
        for va, at, size, name, is_code in regions(img):
            body = img.data[at:at + size]
            hits, i = set(), body.find(pattern)
            while i >= 0:
                hits.add(va + i)
                i = body.find(pattern, i + 1)
            for ins in disasm_resync(MD, body, va) if hits and is_code else ():
                if pattern not in ins.bytes:
                    continue
                hits -= set(range(ins.address, ins.address + ins.size))
                kind = next(("W" if op.access & CS_AC_WRITE else "r" for op in ins.operands
                             if op.type == CS_OP_MEM and op.mem.disp & 0xFFFFFFFF == target), "imm")
                rows.append((ins.address, kind, name, f"{ins.mnemonic} {ins.op_str}"))
            rows += [(h, "?" if is_code else "data", name, "(bytes not part of a decoded instruction)" if is_code else "")
                     for h in hits]
        print(f"exe: {img.path.name}   refs to {target:#x}: {len(rows)}")
        for va, kind, name, text in sorted(rows):
            print(f"  {va:#010x} {kind:<4} {name:<28} {text}".rstrip())


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--exe", type=Path, default=HP_EXE)
    ap.add_argument("cmd", choices=["syms", "dis", "calls", "xref", "refs"])
    ap.add_argument("args", nargs="*")
    a = ap.parse_args()
    if a.cmd != "syms" and not a.args:
        ap.error(f"{a.cmd} needs a name or an address")
    globals()[f"cmd_{a.cmd}"](parse_pe(a.exe.resolve()), *a.args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
