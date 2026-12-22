"""selftest — prove the fixed-slot invariant that makes toggling safe.

For every feature alone, all of them, and all but one, assert that (a) each feature's slot bytes are byte-identical
wherever that feature is enabled, and (b) a disabled feature leaves its slot zeroed. Also a light
PE structural check (the appended section is D6PATCH). Skips cleanly if the GOG hotfix2 base exe
isn't on disk (it's an evidence file, may be gitignored).

    python -m ww_patcher.selftest
"""
from __future__ import annotations

from deep6lib.files import BASE_SHA, GOG_EXE as BASE_PATH, sha256
from deep6lib.pe import PE
from ww_patcher.build import FEATURE_ORDER, build_fixed
from ww_patcher.layout import SLOTS


def _slot_bytes(out: bytes, name: str) -> bytes:
    off, size = SLOTS[name]
    sec = [s for s in PE(out).sections() if s["name"] == "D6PATCH"][0]
    fo = sec["raw_ptr"] + off              # slot offset from section base == file off from raw_ptr
    return out[fo:fo + size]


def run() -> int:
    if not BASE_PATH.exists():
        print(f"SKIP: base not found ({BASE_PATH.name})")
        return 0
    base = BASE_PATH.read_bytes()
    if sha256(base) != BASE_SHA:
        print(f"SKIP: base sha {sha256(base)[:16]}… != GOG hotfix2")
        return 0

    subsets = {"ALL": set(FEATURE_ORDER)}
    for f in FEATURE_ORDER:
        subsets[f"only {f}"] = {f}
        subsets[f"all but {f}"] = set(FEATURE_ORDER) - {f}

    builds = {}
    for label, en in subsets.items():
        out, _sec, _rep = build_fixed(base, en)
        if PE(out).sections()[-1]["name"] != "D6PATCH":
            print(f"FAIL: {label} last section is not D6PATCH")
            return 1
        builds[label] = (out, en)

    ok = True
    for f in FEATURE_ORDER:
        ref = ref_label = None
        for label, (out, en) in builds.items():
            if f not in en:
                if any(_slot_bytes(out, f)):
                    print(f"FAIL: {f} slot not zeroed when disabled (in {label})")
                    ok = False
                continue
            sb = _slot_bytes(out, f)
            if ref is None:
                ref, ref_label = sb, label
            elif sb != ref:
                d = next(i for i in range(len(sb)) if sb[i] != ref[i])
                print(f"FAIL: {f} differs {label} vs {ref_label} at slot+{d:#x}")
                ok = False
    print("PASS: fixed-slot toggle-independence" if ok else "FAIL: see above")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(run())
