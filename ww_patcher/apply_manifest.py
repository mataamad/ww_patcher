"""apply_manifest — reference reader/applier for the binary manifest (mirrors client/d6apply.c).

This is the EXACT algorithm the native C helper runs, written in Python so we can prove the manifest
is correct without a compiler: validate_against_engine() asserts apply_manifest(...) reproduces
build_fixed(...) byte-for-byte over a spread of feature subsets. Keep this and d6apply.c in lock
step — if you change one, change the other and re-run the validation.

    python -m ww_patcher.apply_manifest --validate
    python -m ww_patcher.apply_manifest BASE.exe --only quicksave,refocus --output out.exe
"""
from __future__ import annotations

import struct
from itertools import combinations
from pathlib import Path

from deep6lib.files import GOG_EXE, sha256

MANIFEST = Path(__file__).resolve().parent / "client" / "manifest.bin"


def _rd_edit(d, p):
    off, ln, flags = struct.unpack_from("<IHB", d, p); p += 7
    old = None
    if flags & 1:
        old = bytes(d[p:p + ln]); p += ln
    new = bytes(d[p:p + ln]); p += ln
    return (off, ln, old, new), p


def parse(d: bytes) -> dict:
    if d[:4] != b"WWPM":
        raise ValueError("bad manifest magic")
    ver, out_len, base_len = struct.unpack_from("<HII", d, 4); p = 14
    base_sha = d[p:p + 32].hex(); p += 32
    n_always, n_feat, n_disp = struct.unpack_from("<HHH", d, p); p += 6
    always = []
    for _ in range(n_always):
        e, p = _rd_edit(d, p); always.append(e)
    features = []
    for _ in range(n_feat):
        nl = d[p]; p += 1; name = d[p:p + nl].decode(); p += nl
        bit = d[p]; p += 1; ne = struct.unpack_from("<H", d, p)[0]; p += 2
        edits = []
        for _ in range(ne):
            e, p = _rd_edit(d, p); edits.append(e)
        features.append((name, bit, edits))
    dispatchers = []
    for _ in range(n_disp):
        nl = d[p]; p += 1; kind = d[p:p + nl].decode(); p += nl
        mask = d[p]; p += 1; nh = struct.unpack_from("<H", d, p)[0]; p += 2
        hooks = []
        for _ in range(nh):
            e, p = _rd_edit(d, p); hooks.append(e)
        nc = d[p]; p += 1; contrib = list(d[p:p + nc]); p += nc
        nv = struct.unpack_from("<H", d, p)[0]; p += 2
        variants = []
        for _ in range(nv):
            submask, boff, blen = struct.unpack_from("<BIH", d, p); p += 7
            variants.append((submask, boff, bytes(d[p:p + blen]))); p += blen
        dispatchers.append((kind, mask, hooks, contrib, variants))
    if p != len(d):
        raise ValueError(f"manifest trailing bytes: parsed {p} of {len(d)}")
    return dict(version=ver, out_len=out_len, base_len=base_len, base_sha=base_sha,
                always=always, features=features, dispatchers=dispatchers)


def _apply(out: bytearray, edits):
    for off, ln, old, new in edits:
        if old is not None and bytes(out[off:off + ln]) != old:
            raise RuntimeError(f"assert failed at {off:#x}: base not as expected (wrong/patched exe?)")
        out[off:off + ln] = new


def apply_manifest(manifest: bytes, base: bytes, selected) -> bytes:
    m = parse(manifest)
    if len(base) != m["base_len"]:
        raise RuntimeError(f"base length {len(base)} != expected {m['base_len']}")
    if sha256(base) != m["base_sha"]:
        raise RuntimeError("base sha256 mismatch (not GOG 1.0b hotfix2)")
    bit_of = {name: bit for name, bit, _ in m["features"]}
    sel_bits = {bit_of[n] for n in selected}

    out = bytearray(m["out_len"])
    out[0:len(base)] = base
    _apply(out, m["always"])
    for name, bit, edits in m["features"]:
        if bit in sel_bits:
            _apply(out, edits)
    for kind, mask, hooks, contrib, variants in m["dispatchers"]:
        if not any(cb in sel_bits for cb in contrib):
            continue
        _apply(out, hooks)
        submask = sum(1 << i for i, cb in enumerate(contrib) if cb in sel_bits)
        blob = next((b for sm, bo, b in variants if sm == submask), None)
        boff = next((bo for sm, bo, b in variants if sm == submask), None)
        if blob is None:
            raise RuntimeError(f"{kind}: no variant for submask {submask:#x}")
        out[boff:boff + len(blob)] = blob
    return bytes(out)


def validate_against_engine(manifest: bytes, base: bytes) -> bool:
    """Assert apply_manifest == build_fixed over many subsets. Returns True on full pass."""
    from ww_patcher.build import FEATURE_ORDER, build_fixed
    subsets = [set(), set(FEATURE_ORDER)]
    subsets += [{f} for f in FEATURE_ORDER]
    subsets += [set(c) for c in combinations(FEATURE_ORDER, 2)]
    subsets += [set(c) for c in combinations(FEATURE_ORDER, 5)]   # many-on cases
    ok = True
    for en in subsets:
        want, _sec, _rep = build_fixed(base, en)
        got = apply_manifest(manifest, base, en)
        if got != want:
            i = next(k for k in range(min(len(got), len(want))) if got[k] != want[k])
            print(f"  MISMATCH {sorted(en) or '{}'} at {i:#x}")
            ok = False
    print(f"apply_manifest == build_fixed over {len(subsets)} subsets: {'PASS' if ok else 'FAIL'}")
    return ok


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="ww_patcher.apply_manifest")
    ap.add_argument("base", type=Path, nargs="?", default=GOG_EXE)
    ap.add_argument("--validate", action="store_true", help="compare with the engine over many selections")
    ap.add_argument("--only", help="comma-separated features (default: all)")
    ap.add_argument("--output", type=Path)
    ap.add_argument("--manifest", type=Path, default=MANIFEST)
    a = ap.parse_args(argv)
    if a.validate:
        return 0 if validate_against_engine(a.manifest.read_bytes(), a.base.read_bytes()) else 1
    if not a.output:
        ap.error("--output is needed")
    from ww_patcher.build import FEATURE_ORDER
    sel = set(a.only.split(",")) if a.only else set(FEATURE_ORDER)
    out = apply_manifest(a.manifest.read_bytes(), a.base.read_bytes(), sel)
    a.output.write_bytes(out)
    print(f"[ok] {a.output} ({len(out)} B, sha {sha256(out)[:16]})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
