#!/usr/bin/env python3
"""Dump the Deep6 engine's global animation-sequence NAME table.

The engine has a fixed 256-entry animation vocabulary shared by every creature
model: a table of name-string pointers at g_seqNameTable (VA 0x5EABA0), indexed
by sequence id 0..255. AnimSeqSet_ (0x509328, the debug model viewer) walks
it as `%3d %20s`. Each model then declares WHICH of these 256 ids it actually
provides via a per-model presence bitmask at (model+0x68)+0x6D4 (ASetLoaded_).

This resolves the table from the exe and prints `id: NAME`. Read-only.

Usage:
    python scripts/dump-anim-vocab.py [--exe exe_variants/deep6-gog-1.0b-hotfix2.exe]
"""
from __future__ import annotations
import argparse, struct
from pathlib import Path

TABLE_VA = 0x005EABA0            # g_seqNameTable: 256 dwords (name-string pointers)
DGROUP_VA = 0x005C0000
DGROUP_FO = 0x001A5400           # file offset of DGROUP start


def dgroup_fo(va: int) -> int | None:
    if DGROUP_VA <= va < DGROUP_VA + 0x40000:
        return DGROUP_FO + (va - DGROUP_VA)
    return None


def cstr(d: bytes, va: int) -> str | None:
    fo = dgroup_fo(va)
    if fo is None or fo >= len(d):
        return None
    end = d.find(b"\x00", fo)
    try:
        s = d[fo:end].decode("latin1")
    except Exception:
        return None
    return s if s.isprintable() else None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--exe", type=Path,
                    default=Path(__file__).resolve().parent.parent / "exe_variants" / "deep6-gog-1.0b-hotfix2.exe")
    a = ap.parse_args()
    d = a.exe.read_bytes()
    base_fo = dgroup_fo(TABLE_VA)
    named = 0
    for i in range(256):
        ptr = struct.unpack_from("<I", d, base_fo + i * 4)[0]
        nm = cstr(d, ptr) if ptr else None
        if nm and not nm.startswith("UNDEF"):
            named += 1
        print(f"{i:3}: {nm or '(null)'}")
    print(f"\n# {named} real (non-UNDEF) animation names of 256 slots")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
