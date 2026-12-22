#!/usr/bin/env python3
"""Dump the two dialogue-VM interpreters as per-opcode ANNOTATED handler disassembly.

For each VM it walks the dispatch table and disassembles every opcode handler (bounded
by the next handler entry), labelling VM-global reads/writes, operand-evaluator calls,
debug-asserts, and the shared tail/error targets. Output feeds opcode-semantics RE.

  GM  VM: GMExecuteCode_ 0x54c834, dispatch 0x54c724 (54 ops); operand GMEvalExpr_ 0x54bc1c.
  NPC VM: ExecuteCode_   0x4aa258, dispatch 0x4aa100 (72 ops); operand-eval 0x4a8af4.

Usage:
    python scripts/dump-vm-asm.py --out analysis/scripts-dump/disasm
    python scripts/dump-vm-asm.py --vm NPC --op 0x28   # one handler to stdout

"""
from __future__ import annotations
import argparse, struct, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from deep6lib.files import HP_EXE  # noqa: E402
from deep6lib.gmscript import GM_NAMES, NPC_NAMES  # noqa: E402
from deep6lib.pe import PE  # noqa: E402
import capstone  # noqa: E402

# Symbols worth calling out in the annotation column (VA -> label).
SYMS = {
    0x90803c: "scriptIP", 0x908478: "scriptBase", 0x908054: "stringBase",
    0x908048: "gmCtxPC", 0x90825c: "respSlot", 0x908040: "replyVarBase",
    0x90826c: "traceFlag", 0x908070: "spokeState",
    0x5ab186: "sprintf_(assert)", 0x438d40: "D6Err_(assert)", 0x59d1b0: "D6Debug_",
    0x54bc1c: "GMEvalExpr_", 0x4a8af4: "NpcOpEval_",
    0x660f06: "PCjournal[]", 0x6610c8: "PCflag[]", 0x5d2090: "storyFlags", 0x9692a0: "worldTable",
}


VMS = {
    "GM": dict(name="GMExecuteCode_", fetch=0x54c834, dispatch=0x54c724, count=54,
               tail=0x54ead4, error=0x54eab7, opeval=0x54bc1c,
               names=GM_NAMES),
    "NPC": dict(name="ExecuteCode_", fetch=0x4aa258, dispatch=0x4aa100, count=72,
                tail=0x4acd90, error=0x4acd73, opeval=0x4a8af4,
                names=NPC_NAMES),
}


def annotate(exe, ins, cfg):
    """Return a trailing '; comment' for an instruction, or ''."""
    tags = []
    op = ins.op_str
    for va, label in SYMS.items():
        if f"0x{va:x}" in op:
            tags.append(label)
    if ins.mnemonic == "call":
        try:
            t = int(op, 0)
            if t == cfg["opeval"]:
                tags.append("-> operand evaluator")
            elif t not in SYMS:
                tags.append(f"call sub_{t:x}")
        except ValueError:
            pass
    if ins.mnemonic.startswith("j"):
        try:
            t = int(op, 0)
            if t == cfg["tail"]: tags.append("-> DISPATCH TAIL (next opcode)")
            elif t == cfg["error"]: tags.append("-> BAD-OPCODE / error")
        except ValueError:
            pass
    return ("  ; " + ", ".join(dict.fromkeys(tags))) if tags else ""


def handler_bounds(exe, cfg):
    raw = exe.read(cfg["dispatch"], cfg["count"] * 4)
    addrs = [struct.unpack_from("<I", raw, i * 4)[0] for i in range(cfg["count"])]
    stops = sorted(set(addrs) | {cfg["tail"], cfg["error"]})
    def bound(a):
        for x in stops:
            if x > a:
                return x
        return a + 200
    return addrs, bound


def disasm_handler(exe, md, start, end, cfg):
    out = []
    code = exe.read(start, min(end - start, 4000))
    for ins in md.disasm(code, start):
        if ins.address >= end:
            break
        out.append(f"  {ins.address:#08x}  {ins.mnemonic:8s} {ins.op_str}{annotate(exe, ins, cfg)}")
        if ins.mnemonic == "ret":
            break
    return out


def dump_vm(exe, md, key, out_dir=None, only_op=None):
    cfg = VMS[key]
    addrs, bound = handler_bounds(exe, cfg)
    lines = [f"; {'='*74}",
             f"; {cfg['name']} — {key} dialogue VM interpreter",
             f"; fetch/dispatch @ {cfg['fetch']:#x}, dispatch table @ {cfg['dispatch']:#x} "
             f"({cfg['count']} opcodes)",
             f"; operand evaluator @ {cfg['opeval']:#x}; dispatch tail @ {cfg['tail']:#x}; "
             f"bad-opcode @ {cfg['error']:#x}",
             f"; {'='*74}", ""]
    # fetch/dispatch prologue
    if only_op is None:
        lines.append(f"; ---- fetch / dispatch prologue ----")
        lines += disasm_handler(exe, md, cfg["fetch"], addrs[0] if addrs[0] > cfg["fetch"] else cfg["fetch"] + 80, cfg)
        lines.append("")
    for op in range(cfg["count"]):
        if only_op is not None and op != only_op:
            continue
        a = addrs[op]
        nm = cfg["names"].get(op, "")
        tag = f"  [{nm}]" if nm else ""
        if a == cfg["error"]:
            lines.append(f"; ---- opcode {op:#04x}{tag}  -> shared BAD/unimplemented handler {a:#x} ----")
            continue
        lines.append(f"; ---- opcode {op:#04x}{tag}  handler {a:#x} ----")
        lines += disasm_handler(exe, md, a, bound(a), cfg)
        lines.append("")
    text = "\n".join(lines)
    if out_dir:
        p = Path(out_dir) / f"{key.lower()}-vm.asm.txt"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        print(f"wrote {p}  ({len(lines)} lines)")
    else:
        print(text)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--exe", type=Path, default=HP_EXE)
    ap.add_argument("--out")
    ap.add_argument("--vm", choices=list(VMS))
    ap.add_argument("--op", type=lambda x: int(x, 0))
    args = ap.parse_args()
    exe = PE(args.exe.read_bytes())
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    if args.vm and args.op is not None:
        dump_vm(exe, md, args.vm, only_op=args.op)
    elif args.vm:
        dump_vm(exe, md, args.vm, out_dir=args.out)
    else:
        for key in VMS:
            dump_vm(exe, md, key, out_dir=args.out or "analysis/scripts-dump/disasm")


if __name__ == "__main__":
    main()
