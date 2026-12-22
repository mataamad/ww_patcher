#!/usr/bin/env python3
"""Section-aware VA reader + typed table dumper for DEEP6. Read-only.

For the tables in DGROUP; code is scripts/disasm.py. Works on any address stored in the file
(not .bss, which only exists while the game runs).

Subcommands:
    sections                    list PE sections with VA/raw ranges
    hex   <0xVA> [n]            hex+ascii dump of n bytes (default 64)
    dw    <0xVA> [count]        dump `count` dwords (hex, signed)
    w     <0xVA> [count]        dump `count` 16-bit words (hex, signed)
    recs  <0xVA> <stride> <f0,f1,..> <n>   dump n records of `stride` bytes,
                                          reading a signed dword at each field offset

Usage:
    python scripts/read-data.py recs 0x5d4858 12 0x0,0x4,0x8 15   # XP threshold table
    python scripts/read-data.py recs 0x5d4c58 8 0x0,0x4 15        # HP die table
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from deep6lib.files import HP_EXE  # noqa: E402
from deep6lib.pe import PE  # noqa: E402


def main() -> int:
    argv = sys.argv[1:]
    exe = HP_EXE
    if argv and argv[0] == "--exe":
        exe = Path(argv[1]); argv = argv[2:]
    img = PE(exe.read_bytes())
    cmd, rest = argv[0], argv[1:]

    if cmd == "sections":
        print(f"image_base={img.image_base:#x}")
        for s in img.sections():
            print(f"  {s['name']:<10} VA {s['va']:#010x}  vsize={s['vsize']:#08x}  "
                  f"raw@{s['raw_ptr']:#08x} rawsz={s['raw_size']:#08x}")
    elif cmd == "hex":
        va = int(rest[0], 16); n = int(rest[1]) if len(rest) > 1 else 64
        body = img.read(va, n)
        for i in range(0, len(body), 16):
            chunk = body[i:i + 16]
            hx = " ".join(f"{b:02x}" for b in chunk)
            asc = "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)
            print(f"{va + i:08x}  {hx:<48}  {asc}")
    elif cmd == "dw":
        va = int(rest[0], 16); count = int(rest[1]) if len(rest) > 1 else 16
        body = img.read(va, count * 4)
        for i in range(count):
            v = struct.unpack_from("<i", body, i * 4)[0]
            print(f"{va + i * 4:08x}  [{i:2}]  {v & 0xffffffff:#010x}  {v:>12}")
    elif cmd == "w":
        va = int(rest[0], 16); count = int(rest[1]) if len(rest) > 1 else 16
        body = img.read(va, count * 2)
        for i in range(count):
            v = struct.unpack_from("<h", body, i * 2)[0]
            print(f"{va + i * 2:08x}  [{i:2}]  {v & 0xffff:#06x}  {v:>7}")
    elif cmd == "recs":
        va = int(rest[0], 16); stride = int(rest[1], 0)
        offs = [int(x, 0) for x in rest[2].split(",")]; nrec = int(rest[3])
        print(f"rec@{va:#x} stride={stride} nrec={nrec}   idx  " +
              "  ".join(f"+{o:#x}" for o in offs))
        for r in range(nrec):
            base = va + r * stride
            vals = [struct.unpack_from("<i", img.read(base + o, 4), 0)[0] for o in offs]
            print(f"  [{r:2}] {base:08x}  " + "  ".join(f"{v:>10}" for v in vals))
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
