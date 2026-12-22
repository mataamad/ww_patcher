#!/usr/bin/env python3
"""Phase 2 static state analysis of the Patch 1.00 input gate.

Reproduces the evidence behind the Phase 2 finding that the shared gate is a
dialogue / reply lock, not a reward lock:

1. disassembles the 124-byte CheckBlockInput_ helper (VA 0x004d29c8);
2. classifies every read/write of the eight globals the helper touches, grouped
   by the recovered function that references them (this is what identifies each
   global's role from the writer's name);
3. confirms all 35 gate call sites use `call; test eax,eax; je <skip-cancel>`,
   so a zero return means "accept this input" everywhere.

It modifies nothing; Markdown-ish text goes to stdout.
"""

from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))
from deep6lib.files import HP_EXE  # noqa: E402
from deep6lib.image import direct_call_sites, disasm_resync, parse_pe  # noqa: E402
from capstone import (  # noqa: E402
    Cs, CS_ARCH_X86, CS_MODE_32, CS_OP_MEM, CS_AC_WRITE,
)


# Globals read by CheckBlockInput_, with the role inferred in Phase 2 (see analysis/decompiled/input-gate.c).
GATE_GLOBALS = {
    0x5DA92C: "countdown  (block timer; armed to 500 by GMOpReply_)",
    0x6B38B8: "perPC reply word  (curPC*12 stride; NPC/GM engaged-with-this-PC)",
    0x6B72B4: "curPC index",
    0x5D9288: "dialogue-active state  (NPC/GM message in progress)",
    0x903C30: "reply-band base",
    0x903C2C: "reply-band span",
    0x5D547C: "frame time delta (ms)",
    0x6B7408: "shared input/button flag byte",
}


def analyse(exe: Path) -> str:
    img = parse_pe(exe)
    md = Cs(CS_ARCH_X86, CS_MODE_32)
    md.detail = True

    out: list[str] = []
    w = out.append

    w("# Phase 2 gate state analysis (generated)")
    w("")
    w(f"Image: `{exe.name}`  SHA-256 `{img.sha256}`")
    w(f"BEGTEXT raw `{img.code_raw:#x}` size `{img.code_size:#x}` VA `{img.code_va:#x}`")
    w("")

    # 1. Disassemble the helper.
    smit = img.symbols_by_name()["CheckBlockInput_"][0]
    body = img.body(smit)
    w("## 1. CheckBlockInput_ helper disassembly")
    w("")
    w(f"VA `{img.va(smit.offset):#010x}`  file offset `{img.file_offset(smit.offset):#010x}`  {len(body)} bytes")
    w("")
    w("```")
    md_plain = Cs(CS_ARCH_X86, CS_MODE_32)
    for ins in md_plain.disasm(body, img.va(smit.offset)):
        w(f"{ins.address:08x}  {ins.bytes.hex():<20} {ins.mnemonic} {ins.op_str}")
    w("```")
    w("")

    # 2. Trace the globals to referencing functions.
    refs = {a: {"W": [], "r": []} for a in GATE_GLOBALS}
    ends = img.offsets[1:] + [img.code_size]
    for (start, fname), end in zip(img.name_at.items(), ends):
        for ins in disasm_resync(md, img.data[img.file_offset(start):img.file_offset(end)], img.va(start)):
            for op in ins.operands:
                if op.type != CS_OP_MEM:
                    continue
                disp = op.mem.disp & 0xFFFFFFFF
                if disp in GATE_GLOBALS:
                    kind = "W" if (op.access & CS_AC_WRITE) else "r"
                    refs[disp][kind].append((ins.address, fname, f"{ins.mnemonic} {ins.op_str}"))

    w("## 2. Gate global cross-reference (writers name the state)")
    w("")
    for addr, role in GATE_GLOBALS.items():
        ws = refs[addr]["W"]
        rs = refs[addr]["r"]
        writers = sorted({fn for _, fn, _ in ws})
        w(f"### `{addr:#08x}` - {role}")
        w(f"- {len(ws)} write(s), {len(rs)} read(s)")
        w(f"- writer functions: " + (", ".join(f"`{n}`" for n in writers) if writers else "(none)"))
        w("")

    # 3. Verify the caller cancel pattern.
    sites = direct_call_sites(img, smit)
    good = 0
    rows = []
    for off, caller in sites:
        insns = list(md_plain.disasm(img.data[img.file_offset(off):img.file_offset(off) + 12], img.va(off)))
        ok = (
            len(insns) >= 3
            and insns[0].mnemonic == "call"
            and insns[1].mnemonic in ("test", "or")
            and "eax, eax" in insns[1].op_str
            and insns[2].mnemonic.startswith("j")
        )
        good += ok
        rows.append((img.va(off), caller.name if caller else "?",
                     "; ".join(f"{i.mnemonic} {i.op_str}".strip() for i in insns[:3]), ok))
    w("## 3. Caller cancel pattern")
    w("")
    w(f"{good}/{len(sites)} sites match `call; test eax,eax; je <skip-cancel>` "
      "(a zero return skips the cancel, i.e. accepts the input).")
    w("")
    for va, name, text, ok in rows:
        w(f"- {'OK ' if ok else '!! '}`{va:#010x}` [{name}] `{text}`")
    w("")
    return "\n".join(out)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--exe", type=Path, default=HP_EXE)
    args = parser.parse_args()
    print(analyse(args.exe.resolve()))


if __name__ == "__main__":
    main()
