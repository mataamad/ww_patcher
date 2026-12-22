#!/usr/bin/env python3
"""Corpus-wide quest/flag dependency audit for the GMDATA town scripts.

Extracts every quest-state READ (IF/IFNOT over a GMEvalExpr query) and WRITE (the state-setting
opcodes) across all 21 town guildmaster scripts, then cross-references reader<->writer per flag and
flags the patterns that cause quest-order bugs. Uses a raw opcode scan with the handlers' own range
checks as validity filters (so it also catches the reply-dispatch handlers the control-flow walker
can't reach — where the accept writes live). See analysis/quests/.

State systems (bases are per-PC unless noted; see analysis/scripts-dump/notes/gm-journal-writes.md):
  journal[key]   per-PC byte  0x660f06   READ  GMEvalExpr 0x1c   WRITE op 0x23/0x24/0x25
  PCflag[idx].b  per-PC bit   0x6610c8   READ  GMEvalExpr 0x09   WRITE op 0x13
  world[w1][w2]  GLOBAL byte  0x9692a0   READ  GMEvalExpr 0x0a   WRITE op 0x14
  story[bit]     GLOBAL bit   0x5d2090   READ  GMEvalExpr 0x1e   WRITE op 0x35

Read-only, stdlib only. `python`, not python3.

Usage:
    python scripts/quest-graph.py                 # full cross-reference + anomalies
    python scripts/quest-graph.py --xref world    # one system's reader/writer table
    python scripts/quest-graph.py --md <path>     # write the report as markdown
    python scripts/quest-graph.py --block 15      # one script: dir[15] = Miruth, Rogue guild
"""
from __future__ import annotations
import argparse, struct, sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from deep6lib.gmscript import CMP, GAME, GMVM, pair_strings, parse_pak, read_strings  # noqa: E402


def strings_of(data, code_dir):
    """The text lines of a script, by the loader's fixed offset."""
    by_dir = {i: (o, l) for i, o, l in parse_pak(data)[1]}
    s1, _ = pair_strings(GMVM, code_dir, by_dir)
    return read_strings(data, *by_dir[s1]) if s1 is not None else []


def w16(b, p):  return b[p] | (b[p + 1] << 8)
def s16(b, p):  return struct.unpack_from("<h", b, p)[0]


def scan_block(b):
    """Yield (kind, detail) for every valid-looking read/write in the block (raw scan + range filters)."""
    reads, writes = [], []
    n = len(b)
    for p in range(n - 8):
        op = b[p]
        # ---- reads: IF/IFNOT with a GMEvalExpr query as a1 ----
        if op in (0x03, 0x04):
            a1 = b[p + 1]
            if a1 == 0x1c:      # journal[key] == val
                key, val = w16(b, p + 2), w16(b, p + 4)
                if key < 0x100:
                    reads.append(("journal", key, f"journal[{key:#x}]=={val}", p, b[p + 6]))
            elif a1 == 0x09:    # PCflag[idx].bit
                idx, bit = w16(b, p + 2), w16(b, p + 4)
                if idx < 0xc0 and bit < 0x20:
                    reads.append(("PCflag", (idx, bit), f"PCflag[{idx}].bit{bit}", p, None))
            elif a1 == 0x0a:    # world[w1][w2]
                w1, w2 = w16(b, p + 2), w16(b, p + 4)
                if w1 < 0x10:
                    reads.append(("world", (w1, w2), f"world[{w1:#x}][{w2:#x}]", p, None))
            elif a1 == 0x1e:    # story[bit]
                bit = w16(b, p + 2)
                if bit <= 0x1f:
                    reads.append(("story", bit, f"story[{bit:#x}]", p, None))
        # ---- writes ----
        if op in (0x23, 0x24, 0x25):   # journal[key] := value   (pcSel|key|c-sel|value)
            pcSel, key, c = s16(b, p + 1), w16(b, p + 3), b[p + 5]
            if key < 0x100 and c in (0, 1) and pcSel in (-1, -2, 0, 1, 2, 3, 4, 5):
                val = s16(b, p + 6) if c == 0 else None
                who = "gmCtxPC" if pcSel == -1 else ("party" if pcSel == -2 else f"pc{pcSel}")
                writes.append(("journal", key, f"journal[{key:#x}]:={val if val is not None else 'expr'}", p, who))
        elif op == 0x13:               # PCflag[idx].bit := val
            idx, bit, val = w16(b, p + 1), w16(b, p + 3), w16(b, p + 5)
            if idx < 0xc0 and bit < 0x20 and val <= 1:
                writes.append(("PCflag", (idx, bit), f"PCflag[{idx}].bit{bit}:={val}", p, None))
        elif op == 0x14:               # world[w1][w2] := val
            w1, w2, val = w16(b, p + 1), w16(b, p + 3), w16(b, p + 5)
            if w1 < 0x10 and val < 0x100:
                writes.append(("world", (w1, w2), f"world[{w1:#x}][{w2:#x}]:={val}", p, None))
        elif op == 0x35:               # story[bit] := val
            bit, val = w16(b, p + 1), w16(b, p + 3)
            if bit <= 0x1f and val <= 1:
                writes.append(("story", bit, f"story[{bit:#x}]:={val}", p, None))
    return reads, writes


def build(data):
    towns = [c for c in parse_pak(data)[0] if c[2] > 0x100]
    # the "town" numbers in this report are dir - 3, as in the older notes
    per = []
    xref = defaultdict(lambda: {"R": [], "W": []})   # (system, id) -> readers/writers
    for (d, o, l) in towns:
        b = data[o:o + l]
        r, w = scan_block(b)
        town_n = d - 3
        label = f"town{town_n}(dir{d}) {(strings_of(data, d) or [''])[0][:30]!r}"
        per.append((town_n, d, label, r, w))
        for (sys, key, desc, p, extra) in r:
            xref[(sys, key)]["R"].append((town_n, d, p, desc, extra))
        for (sys, key, desc, p, extra) in w:
            xref[(sys, key)]["W"].append((town_n, d, p, desc, extra))
    return per, xref


def one(data, block):
    d, o, l = next(c for c in parse_pak(data)[0] if c[0] == block)
    b, lines = data[o:o + l], strings_of(data, d)
    reads, writes = scan_block(b)
    print(f"dir[{d}] @ {o:#x} len {l:#x}, {len(lines)} text lines, greeting {(lines or [''])[0]!r}")
    rows = [(p, "IF" if b[p] == 3 else "IFNOT", desc if cmp is None else f"{desc} {CMP.get(cmp, '?')}")
            for _, _, desc, p, cmp in reads]
    rows += [(p, "SET", desc + (f"  ({who})" if who else "")) for _, _, desc, p, who in writes]
    rows += [(p, "JOURNAL", f"{w}  {lines[w]!r}") for p in range(len(b) - 3)
             if b[p] == 0x2a and (w := w16(b, p + 1)) < len(lines)]
    for p, what, text in sorted(rows):
        print(f"  +{p:#06x}  {what:<8}{text}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pak", type=Path, default=GAME / "GMDATA.PAK")
    ap.add_argument("--xref", choices=["journal", "PCflag", "world", "story"])
    ap.add_argument("--md", type=Path)
    ap.add_argument("--block", type=int, help="one script's quest reads, writes and journal lines")
    args = ap.parse_args()
    data = args.pak.read_bytes()
    if args.block is not None:
        return one(data, args.block)
    per, xref = build(data)

    out = []
    pr = out.append
    pr(f"# GMDATA quest/flag dependency audit\n")
    pr(f"{len(per)} town scripts scanned. Reads = IF/IFNOT queries; Writes = state-set opcodes.\n")

    # --- cross-town global-flag couplings (world/story) ---
    pr("## Global-flag couplings (world/story)")
    pr("(world/story are GLOBAL, so a flag written in one town and read in another is a cross-town")
    pr(" quest-order dependency — the usual home of ordering bugs.)")
    for sys in ("story", "world"):
        pr(f"\n### {sys}")
        for key in sorted(k for (s, k) in xref if s == sys):
            e = xref[(sys, key)]
            wt = sorted({t for (t, *_) in e["W"]}); rt = sorted({t for (t, *_) in e["R"]})
            if not wt and rt:
                pr(f"  {sys}{key}: read by {rt}, NO GMDATA writer -> set by exe/world event")
            elif wt and not rt:
                pr(f"  {sys}{key}: written by {wt}, never read in GMDATA (dead write / exe-read?)")
            elif set(wt) != set(rt):
                pr(f"  {sys}{key}: written by {wt}, read by {rt}  <- CROSS-TOWN")
            else:
                pr(f"  {sys}{key}: self-contained in town(s) {wt}")
    if args.xref:
        pr(f"\n## {args.xref} full reader/writer table")
        for key in sorted(k for (s, k) in xref if s == args.xref):
            e = xref[(args.xref, key)]
            pr(f"  {args.xref}{key}:")
            for (t, d, p, desc, ex) in e["W"]:
                pr(f"     W town{t} +{p:#06x}  {desc}" + (f" ({ex})" if ex else ""))
            for (t, d, p, desc, ex) in e["R"]:
                pr(f"     R town{t} +{p:#06x}  {desc}")

    # --- anomaly: quest offer gated on ANOTHER quest's journal (the Talon's Fang pattern) ---
    pr("\n## Offer-gate anomalies (IF journal[X] near a journal[Y]:=1 accept, X!=Y)")
    for (town_n, d, label, r, w) in per:
        accepts = [(key, p) for (sys, key, desc, p, ex) in w if sys == "journal" and ":=1" in desc]
        jreads = [(key, p, desc) for (sys, key, desc, p, ex) in r if sys == "journal"]
        for (akey, ap_) in accepts:
            near = [(k, rp, dsc) for (k, rp, dsc) in jreads if k != akey and abs(rp - ap_) < 0x120]
            if near:
                pr(f"  {label}: accept journal[{akey:#x}]:=1 @+{ap_:#06x} gated near "
                   + ", ".join(f"{dsc}@+{rp:#x}" for (k, rp, dsc) in near))

    text = "\n".join(out)
    if args.md:
        args.md.write_text(text, encoding="utf-8"); print(f"wrote {args.md}")
    else:
        print(text)


if __name__ == "__main__":
    main()
