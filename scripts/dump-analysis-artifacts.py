#!/usr/bin/env python3
"""Generate the annotated-disassembly and cross-reference artifacts under analysis/.

For a curated set of functions relevant to the guild/shop input-lock work, this
writes:

* analysis/disassembly/<name>.asm.txt  - linear disassembly with every known
  global annotated inline (`; g_name`) and every direct call resolved to its
  recovered symbol (`; -> Callee_`);
* analysis/data/gate-global-xref.tsv   - every read/write of the eight gate
  globals, with the referencing function;
* analysis/data/smitreq-callers.tsv    - the 35 gate call sites and their
  post-call cancel branch;
* analysis/data/reward-call-graph.txt  - ordered call targets of the quest /
  Role-Ascension / reward-commit handlers.

Read-only with respect to every executable.

The hand-written C reconstructions in analysis/decompiled/ are built from these
listings; regenerate the listings with:

    python scripts/dump-analysis-artifacts.py
"""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))
from deep6lib.files import HP_EXE  # noqa: E402
from deep6lib.image import direct_call_sites, disasm_resync, parse_pe  # noqa: E402
from capstone import (  # noqa: E402
    Cs, CS_ARCH_X86, CS_MODE_32, CS_OP_MEM, CS_AC_WRITE,
)

OUT = PROJECT / "analysis"


# Friendly names for the globals we have analysed.  Names marked (?) are
# best-guess inferences; see analysis/decompiled/globals.h for the reasoning.
GLOBAL_NAMES = {
    0x5DA92C: "g_inputBlockTimer",       # countdown, armed to 500, ticked by frame delta
    0x6B38B8: "g_pcState[]",             # per-PC 12-byte struct base; +0 word = reply lock
    0x6B72B4: "g_currentPC",             # current character index
    0x6B72B8: "g_pcLoopCount(?)",        # party/PC iteration bound
    0x5D9288: "g_dialogueActive",        # NPC/GM message in progress
    0x5D928C: "g_dialogueAux(?)",        # written -1 alongside g_dialogueActive
    0x903C30: "g_replyBandBase",         # allowed reply/field code base
    0x903C2C: "g_replyBandSpan",         # allowed reply/field code span
    0x5D547C: "g_frameDeltaMs",          # per-frame elapsed time (ms)
    0x6B7408: "g_inputButtons",          # mouse/keyboard button flag byte (_gWipeY)
    0x5D7AB0: "g_replyDirty(?)",         # set 1 by reply arm/release (redraw?)
    0x5F0C60: "g_gmTimer(?)",            # compared to 10,000,000
    0x908E90: "g_gmActive(?)",
    0x5ED438: "g_gmContext(?)",
    0xABD0D0: "g_gmActionQueue",         # GM action/message queue (count at +0x160, 14-byte records at +0x164)
    0xABD0CC: "g_gmQueueCur",            # working copy of the queue pointer
    0xABD0C8: "g_gmReplyValue",          # reply value staged by GMCodeLoop_
}

# Curated functions to dump, grouped for readable filenames.
TARGETS = [
    # (symbol, category, one-line description)
    ("CheckBlockInput_", "gate", "The 124-byte shared input gate. Returns nonzero => caller discards input."),
    ("Deep6Smit_", "gate", "The smithy screen loop; calls the gate CheckBlockInput_ that Patch 1.00 added."),
    ("GMOpReply_", "dialogue", "Arms the block timer to 500 and appends a guildmaster reply button."),
    ("GMPurgeMsgQueue_", "dialogue", "Clears the per-PC reply lock for the whole party."),
    ("Deep6GUILDSpecial_", "reward", "Smith-guild quest turn-in entry (marks state, talks, enters gated request loop)."),
    ("SMITGUILDNewRole_", "reward", "Role Ascension: deducts gold, delegates to the shared worker."),
    ("GetGUILDRolePrice_", "reward", "Shared Role-Ascension worker (no calls; does the state write inline)."),
    ("CreateGuildSpecials_", "reward", "Marks quest/guild special state during turn-in."),
    # --- reward engine: GM action queue + gold primitives ---
    ("GMProcessButton_", "gmqueue", "Appends a talk action {pc,type=6,msgId} to the GM queue. Non-blocking."),
    ("GMUpdate_", "gmqueue", "Snapshots GM context globals and invokes the queue processor."),
    ("GMCodeLoop_", "gmqueue", "Per-frame GM queue processor: dispatch each record by type, run reply scripts (GMExecuteCode_), compact."),
    ("RemovePCGold_", "gold", "Low-level: decrement a PC gold slot / party total (gold is inventory item type 0x32)."),
    ("TakePCGold_", "gold", "Deduct a specific gold amount from a PC (payment). Scans 56 inventory slots."),
    ("GivePCGold_", "gold", "PC RECEIVES gold: merges a gold item stack into inventory (GiveItemToPC_)."),
    ("RemoveAllPCGold_", "gold", "PC SURRENDERS gold: zeroes its gold slots and total."),
    ("PoolPCGold_", "gold", "Pools ALL party gold onto the active PC. Called by every request handler."),
]


def annotate(ins, sym_by_va) -> str:
    """Return an inline comment for globals referenced and calls made."""
    notes = []
    # direct call rel32 -> symbol
    if ins.mnemonic == "call" and ins.bytes and ins.bytes[0] == 0xE8:
        disp = int.from_bytes(ins.bytes[1:5], "little", signed=True)
        tgt = (ins.address + 5 + disp) & 0xFFFFFFFF
        notes.append(f"-> {sym_by_va.get(tgt, f'sub_{tgt:x}')}")
    # memory operands referencing a known global
    for op in ins.operands:
        if op.type == CS_OP_MEM:
            disp = op.mem.disp & 0xFFFFFFFF
            if disp in GLOBAL_NAMES:
                rw = "write" if (op.access & CS_AC_WRITE) else "read"
                notes.append(f"{rw} {GLOBAL_NAMES[disp]}")
    return "  ; " + "; ".join(notes) if notes else ""


def dump_function(img, md, sym, category, desc, sym_by_va) -> str:
    body = img.body(sym)
    base = img.va(sym.offset)
    lines = [
        f"; {sym.name}",
        f"; {desc}",
        f"; VA {base:#010x}   file offset {img.file_offset(sym.offset):#010x}   derived size {len(body)} bytes",
        f"; image: {img.path.name}  sha256 {img.sha256}",
        ";",
        "; Inline notes: '; read/write g_name' for known globals, '; -> Callee_' for direct calls.",
        ";" + "-" * 78,
    ]
    prev_end = base
    for ins in disasm_resync(md, body, base):
        if ins.address > prev_end:
            gap = ins.address - prev_end
            lines.append(f"{prev_end:08x}  {'':<24} ; ---- {gap} byte(s) not decoded (inline data / padding) ----")
        lines.append(f"{ins.address:08x}  {ins.bytes.hex():<24} {ins.mnemonic:<7} {ins.op_str}{annotate(ins, sym_by_va)}")
        prev_end = ins.address + ins.size
    tail = base + len(body) - prev_end
    if tail > 0:
        lines.append(f"{prev_end:08x}  {'':<24} ; ---- {tail} trailing byte(s) not decoded ----")
    return "\n".join(lines) + "\n"


def main() -> int:
    img = parse_pe(HP_EXE)
    md = Cs(CS_ARCH_X86, CS_MODE_32)
    md.detail = True

    sym_by_va = {}
    for s in img.symbols:
        sym_by_va.setdefault(img.va(s.offset), s.name)
    by_name = img.symbols_by_name()

    (OUT / "disassembly").mkdir(parents=True, exist_ok=True)
    (OUT / "data").mkdir(parents=True, exist_ok=True)

    # 1. Annotated disassembly per curated function.
    for name, category, desc in TARGETS:
        if name not in by_name:
            print(f"  skip {name}: not found")
            continue
        text = dump_function(img, md, by_name[name][0], category, desc, sym_by_va)
        path = OUT / "disassembly" / f"{category}-{name.rstrip('_')}.asm.txt"
        path.write_text(text, encoding="utf-8")
        print(f"  wrote {path.relative_to(PROJECT)}")

    # 2. Gate global cross-reference TSV.
    rows = ["global_addr\tglobal_name\taccess\tva\tfunction\tinstruction"]
    ends = img.offsets[1:] + [img.code_size]
    for (start, fname), end in zip(img.name_at.items(), ends):
        for ins in disasm_resync(md, img.data[img.file_offset(start):img.file_offset(end)], img.va(start)):
            for op in ins.operands:
                if op.type != CS_OP_MEM:
                    continue
                disp = op.mem.disp & 0xFFFFFFFF
                if disp in GLOBAL_NAMES and disp in (
                    0x5DA92C, 0x6B38B8, 0x6B72B4, 0x5D9288, 0x903C30, 0x903C2C, 0x5D547C, 0x6B7408
                ):
                    rw = "W" if (op.access & CS_AC_WRITE) else "r"
                    rows.append(f"{disp:#08x}\t{GLOBAL_NAMES[disp]}\t{rw}\t{ins.address:#010x}\t{fname}\t{ins.mnemonic} {ins.op_str}")
    (OUT / "data" / "gate-global-xref.tsv").write_text("\n".join(rows) + "\n", encoding="utf-8")
    print(f"  wrote analysis/data/gate-global-xref.tsv ({len(rows) - 1} refs)")

    # 3. The 35 CheckBlockInput_ callers with their cancel branch.
    # Deliberately a plain (non-resyncing) decode: this is a 12-byte window that
    # starts at a call's return point, i.e. always real post-call code, and we
    # only want the first three real instructions. Resyncing past a gap here
    # would fabricate garbage "instructions" from data, so truncation is correct.
    smit = by_name["CheckBlockInput_"][0]
    md_plain = Cs(CS_ARCH_X86, CS_MODE_32)
    crows = ["idx\tcall_va\tcaller\tafter_call"]
    for n, (off, caller) in enumerate(direct_call_sites(img, smit), 1):
        insns = list(md_plain.disasm(img.data[img.file_offset(off):img.file_offset(off) + 12], img.va(off)))
        after = "; ".join(f"{i.mnemonic} {i.op_str}".strip() for i in insns[:3])
        crows.append(f"{n}\t{img.va(off):#010x}\t{caller.name if caller else '?'}\t{after}")
    (OUT / "data" / "smitreq-callers.tsv").write_text("\n".join(crows) + "\n", encoding="utf-8")
    print(f"  wrote analysis/data/smitreq-callers.tsv ({len(crows) - 1} sites)")

    # 4. Reward call graph.
    reward_fns = [
        "LoadHALLButtons_", "Deep6GUILDSpecial_", "LoadTEMPLEGUILDButtons_",
        "LoadMAGEGUILDButtons_", "LoadDOJOGUILDButtons_", "LoadPAWNGUILDButtons_", "GetShipPrice_",
        "SMITGUILDNewRole_", "GetGUILDRolePrice_", "MAGEGUILDNewRole_",
        "DOJOGUILDNewRole_", "PAWNGUILDNewRole_",
        "MonsterUpdate_", "CreateGuildSpecials_",
    ]
    glines = []
    for fname in reward_fns:
        if fname not in by_name:
            continue
        sym = by_name[fname][0]
        base = img.va(sym.offset)
        glines.append(f"\n=== {fname}  VA {base:#010x} ({len(img.body(sym))} bytes) ===")
        found = False
        for ins in disasm_resync(md_plain, img.body(sym), base):
            if ins.mnemonic == "call" and ins.bytes and ins.bytes[0] == 0xE8:
                disp = int.from_bytes(ins.bytes[1:5], "little", signed=True)
                tgt = (ins.address + 5 + disp) & 0xFFFFFFFF
                glines.append(f"  {ins.address:08x}  call {sym_by_va.get(tgt, f'sub_{tgt:x}')}")
                found = True
        if not found:
            glines.append("  (no direct calls - does its work inline; disassemble to see the writes)")
    (OUT / "data" / "reward-call-graph.txt").write_text("\n".join(glines).lstrip() + "\n", encoding="utf-8")
    print("  wrote analysis/data/reward-call-graph.txt")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
