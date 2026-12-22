#!/usr/bin/env python3
"""Derive the GM-script VM opcode/operand lengths straight from the DEEP6 handlers.

The guildmaster/NPC dialogue VM has two dispatch tables:
  * GMExecuteCode_  dispatch @ 0x54c724 — 54 main opcodes (0x00..0x35)
  * GMEvalExpr_    dispatch @ 0x54bba0 — 31 operand-evaluator types (0x00..0x1e)

Each handler advances the persistent script IP (global 0x90803c) by exactly the
number of operand bytes it consumes. This tool disassembles every handler and
tracks that advance, so the operand-length tables in deep6lib/gmscript.py can be
regenerated for any exe build (or re-checked after edits).

Key subtlety that tripped up an earlier attempt: several handlers do a range
check with a *debug-assert* call (sprintf_ 0x5ab186 / D6Err_ 0x438d40 /
D6Debug_ 0x59d1b0) on a bad operand value, then continue reading more
operand words on the normal path. A naive "stop at the first call" walk stops at
that assert and under-counts (e.g. it reports GMEvalExpr type 0x09 = 2 when it is
really 4). This tool treats those three calls as no-ops and keeps going; it stops
at a real work-call, a `ret`, a backward branch, or the next handler.

Read-only.

Usage:
    python scripts/gm-opcode-lengths.py                # both tables, default exe
    python scripts/gm-opcode-lengths.py --exe <path>   # a specific build
    python scripts/gm-opcode-lengths.py --py           # emit as Python dict literals
"""
from __future__ import annotations
import argparse, re, struct, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from deep6lib.files import HP_EXE  # noqa: E402
from deep6lib.pe import PE  # noqa: E402
import capstone  # noqa: E402

IP = "0x90803c"                       # persistent script instruction pointer
GMEVAL_DISPATCH = 0x54c724            # 54 entries
GMOPTALK_DISPATCH = 0x54bba0          # 31 entries
GMOPTALK_CALL = 0x54bc1c              # main opcodes that embed a GMEvalExpr operand call this
DEBUG_ASSERTS = {0x5ab186, 0x438d40, 0x59d1b0}   # sprintf_ / D6Err_ / D6Debug_
REGS = ("eax", "ebx", "ecx", "edx", "esi", "edi", "ebp")


def operand_len(exe, va, bound, md):
    """Net advance of [0x90803c] along the handler's operand-reading prologue.

    Returns (length, embeds_gmoptalk). `embeds_gmoptalk` is True for handlers that
    call GMEvalExpr_ (their full length is variable = fixed prefix + a GMEvalExpr operand)."""
    code = exe.read(va, 700)
    regoff = {}      # reg -> IP-entry-relative offset it currently holds
    cur = 0          # last value stored back to [IP]
    last = 0
    for ins in md.disasm(code, va):
        if ins.address >= bound:
            break
        m, op = ins.mnemonic, ins.op_str
        if m == "ret":
            break
        if m == "call":
            try:
                tgt = int(op, 0)
            except ValueError:
                tgt = -1
            if tgt in DEBUG_ASSERTS:
                continue                      # assert on bad operand; normal path continues
            if tgt == GMOPTALK_CALL:
                return last, True             # variable tail begins here
            break                             # real work call -> operands done
        if m.startswith("j"):
            try:
                if int(op, 0) <= ins.address:
                    break                     # backward branch = loop, prologue over
            except ValueError:
                pass
            continue
        if m == "mov":
            dst = op.split(",")[0].strip()
            src = op.split(",", 1)[1].strip()
            if "dword ptr [" + IP in dst:                 # store to IP
                if src in regoff:
                    cur = regoff[src]; last = cur
                continue
            if dst in REGS and "[" + IP in src:           # load IP
                regoff[dst] = cur; continue
            if dst in REGS and src in regoff:             # reg <- reg (offset carry)
                regoff[dst] = regoff[src]; continue
            if dst in REGS:
                regoff.pop(dst, None)
            continue
        if m == "lea":
            dst = op.split(",")[0].strip()
            mm = re.search(r"\[(e[a-z]{2})\s*([+-]\s*0x[0-9a-f]+|[+-]\s*\d+)?\]", op)
            if mm and mm.group(1) in regoff:
                delta = int(mm.group(2).replace(" ", ""), 0) if mm.group(2) else 0
                regoff[dst] = regoff[mm.group(1)] + delta
            else:
                regoff.pop(dst, None)
            continue
        if m in ("add", "inc"):
            parts = [x.strip() for x in op.split(",")]
            r = parts[0]
            if r in regoff:
                if m == "inc":
                    regoff[r] += 1
                else:
                    try:
                        regoff[r] += int(parts[1], 0)
                    except ValueError:
                        regoff.pop(r, None)
    return last, False


def table(exe, dispatch, count, md):
    raw = exe.read(dispatch, count * 4)
    addrs = sorted({struct.unpack_from("<I", raw, i * 4)[0] for i in range(count)})

    def next_bound(a):
        for x in addrs:
            if x > a:
                return x
        return a + 300

    out = {}
    for i in range(count):
        a = struct.unpack_from("<I", raw, i * 4)[0]
        out[i] = operand_len(exe, a, next_bound(a), md)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--exe", type=Path, default=HP_EXE)
    ap.add_argument("--py", action="store_true", help="emit Python dict literals")
    args = ap.parse_args()
    exe = PE(args.exe.read_bytes())
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)

    gmt = table(exe, GMOPTALK_DISPATCH, 31, md)
    main_ops = table(exe, GMEVAL_DISPATCH, 54, md)

    if args.py:
        print("GMTLEN = {" + ", ".join(f"{i:#04x}:{gmt[i][0]}" for i in range(31)) + "}")
        print("MAINLEN = {" + ", ".join(
            f"{i:#04x}:{main_ops[i][0]}" + ("+GMT" if main_ops[i][1] else "") for i in range(54)) + "}")
        return

    print(f"exe: {args.exe.name}\n")
    print("GMEvalExpr_ operand-evaluator lengths (dispatch 0x54bba0, 31 types):")
    for i in range(31):
        ln, _ = gmt[i]
        print(f"  type {i:#04x}: {ln} byte(s)")
    print("\nGMEvalExpr_ main-opcode operand lengths (dispatch 0x54c724, 54 ops):")
    for i in range(54):
        ln, gmtflag = main_ops[i]
        tag = "  (+ a GMEvalExpr operand — variable)" if gmtflag else ""
        print(f"  op {i:#04x}: {ln} byte(s) fixed{tag}")


if __name__ == "__main__":
    main()
