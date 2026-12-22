#!/usr/bin/env python3
"""Disassemble the Wizards & Warriors dialogue scripts (GMDATA.PAK and NPCDATA.PAK). Decoder: deep6lib/gmscript.py.

Usage:
    python scripts/dump-scripts.py --measure                 # coverage + opcode stats, both PAKs
    python scripts/dump-scripts.py --dump  --out analysis/scripts-dump   # write every block
    python scripts/dump-scripts.py --pak GMDATA --block 22   # one block to stdout (Gareth intro)
    python scripts/dump-scripts.py --pak GMDATA --block 15 --strings     # its text lines

Block numbers are directory indexes; analysis/scripts-dump/INDEX.md lists them all. Read-only.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from deep6lib.gmscript import GAME, PAKS, classify_errors, describe, pair_strings, parse_pak, read_strings, walk  # noqa: E402


def measure():
    for key, (fname, vm) in PAKS.items():
        data = (GAME / fname).read_bytes()
        code, strs = parse_pak(data)
        gops = Counter(); gap_ops = Counter(); tail_n = 0
        clean = 0; tb = 0; tc = 0
        for (i, o, l) in code:
            b = data[o:o + l]
            seen, ops, errors = walk(vm, b)
            gops.update(ops); tb += l; tc += sum(L for (L, _, _) in seen.values())
            gaps, tail = classify_errors(vm, errors)
            tail_n += len(tail)
            if not gaps: clean += 1
            for (ip, op) in gaps: gap_ops[op] += 1
        print(f"\n{'='*66}\n{fname}  [{key} VM]  — {len(code)} code blocks\n{'='*66}")
        print(f"  blocks with no genuine decode gap: {clean}/{len(code)}")
        print(f"  reachable byte coverage: {tc}/{tb} ({100*tc/tb:.1f}%)")
        print(f"  genuine gaps (in-range opcode, no length model): {sum(gap_ops.values())}")
        print(f"  benign tail hits (ran into trailing data, op>{vm.max_op:#x}): {tail_n}")
        if gap_ops:
            print("  gap opcodes to resolve:")
            for op in sorted(gap_ops):
                print(f"     {op:#04x} ({vm.names.get(op,'?')}) x{gap_ops[op]}")
        line = "  opcodes seen: "
        for op in sorted(gops):
            line += f"{op:#04x}:{gops[op]} "
            if len(line) > 92: print(line); line = "    "
        if line.strip(): print(line)


def dump(outdir):
    outdir = Path(outdir); index = []
    for key, (fname, vm) in PAKS.items():
        data = (GAME / fname).read_bytes()
        code, strs = parse_pak(data)
        strs_by_dir = {s[0]: s for s in strs}
        d = outdir / key.lower(); d.mkdir(parents=True, exist_ok=True)
        for n, (i, o, l) in enumerate(code):
            b = data[o:o + l]
            s1d, s2d = pair_strings(vm, i, strs_by_dir)
            s1 = read_strings(data, *strs_by_dir[s1d][1:]) if s1d else []
            s2 = read_strings(data, *strs_by_dir[s2d][1:]) if s2d else []
            seen, ops, errors = walk(vm, b)
            cov = sum(L for (L, _, _) in seen.values())
            gaps, tail = classify_errors(vm, errors)
            gapset = {ip for ip, _ in gaps}
            greet = s1[0][:48] if s1 else ""
            sline = f"; strings dir[{s1d}] ({len(s1)} lines)" if s1d else "; (no strings paired)"
            if s2d: sline += f" + keyword strings dir[{s2d}] ({len(s2)} lines)"
            if s1d: sline += f"  greet={greet!r}"
            lines = [f"; {fname} code dir[{i}] @ {o:#x} len {l:#x} ({key} VM)",
                     sline,
                     f"; reachable {len(seen)} instrs, {cov}/{l} bytes ({100*cov/l:.0f}%); "
                     f"{len(gaps)} genuine gap(s), {len(tail)} data-tail hit(s)",
                     ""]
            for ip in sorted(seen):
                L, op, err = seen[ip]
                if not err:
                    lines.append(describe(vm, b, ip, L, op, s1, s2))
                elif ip in gapset:
                    lines.append(f"  +{ip:#06x}  <unresolved opcode {op:#x} ({vm.names.get(op,'?')}): {err}>")
                # tail hits (op>max_op = data) are suppressed from the listing
            if tail:
                lines += ["", f"; ({len(tail)} decode-error site(s) beyond the code — the block's "
                          f"trailing data/jump-table region, not script)"]
            (d / f"dir{i:03d}.txt").write_text("\n".join(lines), encoding="utf-8")
            index.append({"pak": key, "dir": i, "off": o, "len": l, "vm": key,
                          "strings_dir": s1d, "kw_strings_dir": s2d,
                          "nstrings": len(s1), "greet": greet,
                          "instrs": len(seen), "cov_pct": round(100*cov/l, 1),
                          "gaps": len(gaps), "tail_hits": len(tail),
                          "file": f"{key.lower()}/dir{i:03d}.txt"})
    (outdir / "index.json").write_text(json.dumps(index, indent=1), encoding="utf-8")
    # human-readable markdown index
    md = ["# Script corpus index",
          "",
          "Auto-generated by `scripts/dump-scripts.py --dump`. One row per code block.",
          "`cov%` = bytes reached by recursive descent / block size. `gap` = genuine decode gaps",
          "(in-range opcode we can't length yet — worth fixing). `tail` = benign hits where the walk",
          "ran off the end of code into the block's trailing data/jump-table region (not a failure).",
          ""]
    for key in ("GMDATA", "NPCDATA"):
        rows = [r for r in index if r["pak"] == key]
        md += [f"## {key}.PAK ({len(rows)} code blocks)", "",
               "| file | dir | bytes | strings | cov% | gap | tail | greet |",
               "|---|---|---|---|---|---|---|---|"]
        for r in rows:
            g = r["greet"].replace("|", "\\|")
            md.append(f"| {r['file']} | {r['dir']} | {r['len']} | dir[{r['strings_dir']}]"
                      f" ({r['nstrings']}) | {r['cov_pct']} | {r['gaps']} | {r['tail_hits']} | {g} |")
        md.append("")
    (outdir / "INDEX.md").write_text("\n".join(md), encoding="utf-8")
    print(f"wrote {len(index)} script dumps + index.json + INDEX.md under {outdir}")


def one(pak, blk, strings):
    fname, vm = PAKS[pak]
    data = (GAME / fname).read_bytes()
    code, strs = parse_pak(data)
    rec = next((c for c in code if c[0] == blk), None)
    if not rec: print(f"no code block dir[{blk}]"); return
    i, o, l = rec; b = data[o:o + l]
    strs_by_dir = {s[0]: s for s in strs}
    s1d, s2d = pair_strings(vm, i, strs_by_dir)
    s1 = read_strings(data, *strs_by_dir[s1d][1:]) if s1d else []
    s2 = read_strings(data, *strs_by_dir[s2d][1:]) if s2d else []
    if strings:
        for table in (s1, s2):
            for k, text in enumerate(table):
                print(f"[{k:3d}] {text!r}")
        return
    seen, ops, errors = walk(vm, b)
    gaps, tail = classify_errors(vm, errors); gapset = {ip for ip, _ in gaps}
    kw = f" + kw dir[{s2d}] ({len(s2)})" if s2d else ""
    print(f"=== {fname} dir[{i}] @ {o:#x} len {l:#x} ({pak} VM), strings dir[{s1d}] ({len(s1)}){kw} ===")
    for ip in sorted(seen):
        L, op, err = seen[ip]
        if not err:
            print(describe(vm, b, ip, L, op, s1, s2))
        elif ip in gapset:
            print(f"  +{ip:#06x}  <unresolved opcode {op:#x} ({vm.names.get(op,'?')}): {err}>")
    if tail:
        print(f"; ({len(tail)} data-tail hit(s) beyond the code, suppressed)")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--measure", action="store_true")
    ap.add_argument("--dump", action="store_true")
    ap.add_argument("--out", default="analysis/scripts-dump")
    ap.add_argument("--pak", choices=list(PAKS))
    ap.add_argument("--block", type=int)
    ap.add_argument("--strings", action="store_true", help="with --block: its text lines instead of its code")
    args = ap.parse_args()
    if args.measure: measure()
    elif args.dump: dump(args.out)
    elif args.pak is not None and args.block is not None: one(args.pak, args.block, args.strings)
    else: measure()


if __name__ == "__main__":
    main()
