#!/usr/bin/env python3
"""Play the Brimloch Roon guild quests on the real GMDATA script bytes, before and after apply-quest-fix.

A tiny interpreter for the opcodes those two scripts use. Talking = run from +0 (greeting). "Ask for
quests" = the 820 reply handler. Accepting = the quest's accept handler. Run: python tests/quest_sim.py
"""
import struct, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from deep6lib.files import load_script
from deep6lib.gmscript import GMVM, instr_len
qf = load_script(ROOT / "scripts/apply-quest-fix.py")
W = lambda b, p: struct.unpack_from("<h", b, p)[0]
NO_EFFECT = (0x08, 0x0e, 0x0f, 0x11, 0x27, 0x28, 0x2b, 0x2f)   # opcodes that do not matter here


class World:
    def __init__(s, pak, off, size):
        s.b = pak[off:off + size]; s.j = {}; s.flag = {}; s.world = {}; s.items = set(); s.idx = {}
        s.rank = 7; s.xp = 0; s.log = []

    def val(s, t, p):
        b = s.b
        if t == 0x00: return s.idx.get(W(b, p), 0)
        if t == 0x09: return s.flag.get(("pc", W(b, p), W(b, p + 2)), 0)
        if t == 0x0a: return s.world.get((W(b, p), W(b, p + 2)), 0)
        if t == 0x0b: return int(W(b, p) in s.items)
        if t == 0x17: return s.j.get(W(b, p + 2), 0)
        if t == 0x18: return s.rank
        if t == 0x19: return 0x7f                # no class training pending
        if t == 0x1e: return s.flag.get(W(b, p), 0)
        raise RuntimeError(f"operand {t:#x}")

    def run(s, ip):
        s.log = []; b = s.b
        for _ in range(2000):
            op = b[ip]
            if op in (3, 4):
                t = b[ip + 1]; q = ip + 2 + GMVM.tlen(t); sel = b[q]
                assert b[q + 1] == 0
                l, r = s.val(t, ip + 2), W(b, q + 2)
                ok = [l == r, l != r, l < r, l > r][sel] ^ (op == 4)
                ip = q + 4 + (3 if ok else 0)
            elif op == 7: ip = struct.unpack_from("<H", b, ip + 1)[0]
            elif op == 1: return s.log
            elif op == 0x0b: s.idx[W(b, ip + 1)] = W(b, ip + 4); ip += 6
            elif op == 0x23: s.j[W(b, ip + 3)] = W(b, ip + 6); ip += 8
            elif op == 0x35: s.flag[W(b, ip + 1)] = W(b, ip + 3); ip += 5
            elif op == 0x33: s.xp += struct.unpack_from("<H", b, ip + 4)[0]; ip += 6
            elif op == 0x0d: s.items.discard(W(b, ip + 1)); ip += 3
            elif op == 0x0c: s.items.add(W(b, ip + 1)); ip += 3
            elif op == 0x2a: s.log.append(W(b, ip + 1)); ip += 3
            elif op == 9: return s.log           # yes/no question: an offer
            elif op in NO_EFFECT: ip += instr_len(GMVM, b, ip)
            else: raise RuntimeError(f"op {op:#x} @ +{ip:#x}")
        raise RuntimeError("script loops")

    def talk(s): s.run(0); s.idx = {}; return s.run(0x2f)


def miruth(pak):
    w = World(pak, qf.MIRUTH, 0x77c); ask = lambda: w.run(0x5a8)
    r = {}
    w.j[0x2d] = 2; r["leprechaun offered"] = 138 in ask()
    w.run(0x6c6); w.items.add(0x105); w.talk(); r["leprechaun xp"] = w.xp
    w.talk(); r["xp after another visit"] = w.xp
    r["talon offered"] = 148 in ask()
    if r["talon offered"]:
        w.run(0x6e5); w.items.add(0x354); x = w.xp; w.talk(); r["talon xp"] = w.xp - x
        w.talk(); r["talon paid once"] = w.xp - x == 5000 and 148 not in ask()
    return r


def stuck_save(pak):
    w = World(pak, qf.MIRUTH, 0x77c); w.j.update({0x2d: 2, 0x2e: 1}); w.flag[9] = 1
    w.talk(); return {"talon offered on old stuck save": 148 in w.run(0x5a8)}


def sabastio(pak):
    w = World(pak, qf.SABASTIO, 0x73a); ask = lambda: w.run(0x52f); r = {}
    w.j[0x47] = 1; w.world[(8, 0xc8)] = 1; w.talk(); w.talk()           # quest 1: Mada Mabbig killed
    r["mabbig finished"] = w.j[0x47] == 3
    r["seed offered"] = 128 in ask()
    w.run(0x67d); w.world[(0xb, 0x19)] = 1; w.items.add(0xfa); w.talk()  # shrine opened to reach seed
    r["aegis offered, shrine open"] = 137 in ask()
    v = World(pak, qf.SABASTIO, 0x73a); v.j.update({0x47: 3, 0x33: 2}); v.world[(8, 0xc8)] = 1
    r["aegis offered, shrine shut"] = 137 in v.run(0x52f)
    w.run(0x68e); x = w.xp; w.talk(); r["aegis xp"] = w.xp - x
    w.talk(); r["aegis xp after another visit"] = w.xp - x
    r["aegis offered again"] = 137 in ask()
    return r


if __name__ == "__main__":
    pak = Path(sys.argv[1] if len(sys.argv) > 1 else qf.DEFAULT_PAK).read_bytes()
    bad = bytearray(pak)
    for o, _, n in qf.WITHDRAWN: bad[o] = n
    fixed = qf.patch(pak)[0]
    assert qf.patch(bytes(bad))[0] == fixed and qf.patch(fixed)[0] == fixed
    out = {n: {**miruth(p), **stuck_save(p), **sabastio(p)} for n, p in
           (("original", pak), ("withdrawn patch", bytes(bad)), ("fixed", fixed))}
    keys = list(dict.fromkeys(k for r in out.values() for k in r))
    print(f"{'':34}" + "".join(f"{n:>17}" for n in out))
    for k in keys: print(f"{k:34}" + "".join(f"{str(r.get(k, '-')):>17}" for r in out.values()))
    f = out["fixed"]
    assert f["talon offered"] and f["talon paid once"] and f["talon offered on old stuck save"]
    assert f["leprechaun xp"] == f["xp after another visit"] == 5000
    assert f["aegis offered, shrine open"] and f["aegis offered, shrine shut"] and not f["aegis offered again"]
    assert f["aegis xp"] == f["aegis xp after another visit"] == 5000
    assert not out["original"]["talon offered"] and not out["original"]["aegis offered, shrine open"]
    print("PASS")
