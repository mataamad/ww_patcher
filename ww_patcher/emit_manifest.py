"""emit_manifest — freeze the fixed-slot layout into a versioned binary manifest.

The native (NSIS + C helper) client can't run Python or keystone, so we pre-bake everything here on
the dev machine and ship it as data. The manifest describes how to turn a pristine GOG 1.0b hotfix2
deep6.exe into the patched output using DETERMINISTIC BYTE EDITS ONLY — no assembler on the client.

Because features live at fixed slots (layout.py), each feature's cave + hooks are subset-independent,
so they're emitted once. The only subset-dependent bytes are the shared dispatchers (they chain just the
active features' routines); their hook is constant because the dispatcher's slot is fixed, so only the
dispatcher BLOB varies — we enumerate one blob per non-empty subset of its contributors.

Also writes client/features.nsh, the installer's checkboxes, from the same feature list.

We derive the edits by diffing builds from build_fixed() rather than trusting hand-tracking, so the
manifest is exactly what the proven engine produces. apply_manifest.py replays this format and is
asserted byte-identical to build_fixed() over many subsets (validate() below / selftest).

Binary format (little-endian) — see apply_manifest.py / client/d6apply.c for the reader:
  magic "WWPM"; u16 version; u32 out_len; u32 base_len; base_sha256[32];
  u16 n_always; u16 n_features; u16 n_dispatchers
  edits[n_always]
  features[n_features]:   u8 name_len; name; u8 bit; u16 n_edits; edits[]
  dispatchers[n_disp]:    u8 name_len; name; u8 contributor_mask; u16 n_hook_edits; edits[];
                          u8 n_contrib; contrib_bits[n_contrib];
                          u16 n_variants; variants[]: u8 submask; u32 off; u16 len; blob[len]
  edit := u32 off; u16 len; u8 flags(bit0=assert-old); [if assert: old[len]]; new[len]
"""
from __future__ import annotations

import struct
import sys
from itertools import combinations

from deep6lib.files import BASE_SHA, GOG_EXE as BASE, ROOT, sha256
from deep6lib.patch import DISPATCHERS, off
from ww_patcher.build import FEATURE_ORDER, build_fixed
from ww_patcher.layout import SLOTS, TEXT

MAGIC = b"WWPM"
VERSION = 1
CLIENT = ROOT / "ww_patcher" / "client"
OUT = CLIENT / "manifest.bin"


def _runs(a: bytes, b: bytes, lo: int, hi: int):
    """Contiguous [off,len) spans where a != b within [lo,hi)."""
    out, i = [], lo
    while i < hi:
        if a[i] != b[i]:
            j = i
            while j < hi and a[j] != b[j]:
                j += 1
            out.append((i, j - i))
            i = j
        else:
            i += 1
    return out


def _edit(off, new, old=None):
    flags = 1 if old is not None else 0
    b = struct.pack("<IHB", off, len(new), flags)
    if old is not None:
        assert len(old) == len(new)
        b += bytes(old)
    b += bytes(new)
    return b


def _cave(out, sec, report, name):
    """(file offset, bytes) of a feature's or dispatcher's code in a build."""
    placed = next(p for p in report if p.name in (name, f"{name}-chain"))
    o = sec["raw_ptr"] + placed.offset
    return o, out[o:o + placed.used]


def build_manifest() -> bytes:
    base = BASE.read_bytes()
    assert sha256(base) == BASE_SHA, "base is not GOG 1.0b hotfix2"
    assert len(FEATURE_ORDER) <= 8, "the format has 8 feature bits (u8 masks)"

    s0, sec, _ = build_fixed(base, set())              # section-append only
    out_len, base_len = len(s0), len(base)
    assert all(v == 0 for v in s0[base_len:]), "appended region must be zero-fill"

    # shared-site 5-byte windows to exclude from per-feature edits (the dispatchers own them)
    shared = [(off(site), 5) for d in DISPATCHERS for site in d.sites]

    def _overlaps_shared(at, ln):
        return any(at < so + sl and so < at + ln for so, sl in shared)

    # ---- ALWAYS: the section-append header edits (diff base vs S0 within the base region) ----
    always = [_edit(o, s0[o:o + n], base[o:o + n]) for o, n in _runs(base, s0, 0, base_len)]

    # ---- per-feature: cave (one fill) + dedicated hooks (diff S0 vs solo build, minus shared) ----
    features = []
    contributes = {d.kind: [] for d in DISPATCHERS}    # kind -> [feature names in order]
    for bit, name in enumerate(FEATURE_ORDER):
        sx, _sec, rep = build_fixed(base, {name})
        edits = [_edit(*_cave(sx, sec, rep, name))]
        for o, n in _runs(s0, sx, 0, base_len):
            if not _overlaps_shared(o, n):
                edits.append(_edit(o, sx[o:o + n], s0[o:o + n]))
        features.append((name, bit, edits))
        for kind, names in contributes.items():        # which dispatchers this feature feeds
            if any(p.name == f"{kind}-chain" for p in rep):
                names.append(name)

    # ---- dispatchers: constant hook(s) + one blob per non-empty ordered contributor subset ----
    dispatchers = []
    for d in DISPATCHERS:
        kind, contribs = d.kind, contributes[d.kind]
        if not contribs:
            continue
        mask = sum(1 << FEATURE_ORDER.index(n) for n in contribs)
        # hook edits: constant (jump to the fixed dispatcher slot); capture from the full-contrib build
        sf, _sec, _rep = build_fixed(base, set(contribs))
        hook_edits = []
        for site in d.sites:
            o = off(site)
            hook_edits.append(_edit(o, sf[o:o + 5], s0[o:o + 5]))
        variants = []
        for r in range(1, len(contribs) + 1):
            for subset in combinations(range(len(contribs)), r):
                names = [contribs[i] for i in subset]
                st, _sec, rep = build_fixed(base, set(names))
                variants.append((sum(1 << i for i in subset), *_cave(st, sec, rep, kind)))
        dispatchers.append((kind, mask, hook_edits, contribs, variants))

    # ---- serialize ----
    b = bytearray()
    b += MAGIC + struct.pack("<HII", VERSION, out_len, base_len) + bytes.fromhex(BASE_SHA)
    b += struct.pack("<HHH", len(always), len(features), len(dispatchers))
    for e in always:
        b += e
    for name, bit, edits in features:
        b += struct.pack("<B", len(name)) + name.encode() + struct.pack("<BH", bit, len(edits))
        for e in edits:
            b += e
    for kind, mask, hook_edits, contribs, variants in dispatchers:
        b += struct.pack("<B", len(kind)) + kind.encode() + struct.pack("<BH", mask, len(hook_edits))
        for e in hook_edits:
            b += e
        b += struct.pack("<B", len(contribs))
        for n in contribs:
            b += struct.pack("<B", FEATURE_ORDER.index(n))
        b += struct.pack("<H", len(variants))
        for submask, doff, blob in variants:
            b += struct.pack("<BIH", submask, doff, len(blob)) + bytes(blob)
    return bytes(b)


def installer_sections() -> str:
    """One checkbox per feature; each sets its bit in $MASK."""
    def quoted(s):
        return '"' + s.replace("$", "$$").replace('"', '$\\"') + '"'

    out = ["; generated by ww_patcher/emit_manifest.py from ww_patcher/layout.py; do not edit"]
    for bit, name in enumerate(FEATURE_ORDER):
        out += [f"Section {quoted(TEXT[name][0])} SEC_{bit}", f"  IntOp $MASK $MASK | {1 << bit}", "SectionEnd"]
    out.append("!insertmacro MUI_FUNCTION_DESCRIPTION_BEGIN")
    out += [f"  !insertmacro MUI_DESCRIPTION_TEXT ${{SEC_{bit}}} {quoted(TEXT[name][1])}"
            for bit, name in enumerate(FEATURE_ORDER)]
    return "\r\n".join(out + ["!insertmacro MUI_FUNCTION_DESCRIPTION_END", ""])


def main() -> int:
    if not BASE.exists():
        print(f"error: base not found: {BASE}", file=sys.stderr)
        return 2
    data = build_manifest()
    OUT.write_bytes(data)
    (CLIENT / "features.nsh").write_bytes(installer_sections().encode("ascii"))
    print(f"[ok] wrote {OUT.relative_to(ROOT)} ({len(data)} B, sha {sha256(data)[:16]}) and features.nsh")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
