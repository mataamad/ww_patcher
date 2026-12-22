#!/usr/bin/env python3
"""Convert the owner's scroll-arrow BMPs (assets/{skills,traits}_{up,down}.bmp — 32bpp BI_BITFIELDS)
to the plain 24bpp BI_RGB format the game's Bmp16_MaskLoadFromBMP_ (0x44e7cc) expects, and write them to
the game's config/. The game's own BMPs are all 24bpp; 32bpp/BITFIELDS may not load. Alpha is dropped
(the source pixels are all opaque anyway) — the engine blit keys on COLOUR, not alpha. Sizes are
preserved per file (skills 11x11, traits 13x13 — supply the box sizes to build-section.py to match).

Re-run whenever the owner updates the source BMPs.
"""
import struct
from pathlib import Path

GAME = Path(r"C:\Games\Wizards and Warriors - Copy")
HERE = Path(__file__).resolve().parent
NAMES = ["skills_up", "skills_down", "traits_up", "traits_down"]


def read_bmp(fn):
    d = fn.read_bytes()
    dataoff = struct.unpack('<I', d[10:14])[0]
    w, h = struct.unpack('<ii', d[18:26])
    bpp = struct.unpack('<H', d[28:30])[0]
    bypp = bpp // 8
    row = ((w * bypp + 3) // 4) * 4                     # rows 4-byte aligned, bottom-up
    px = {}
    for y in range(h):
        for x in range(w):
            p = dataoff + (h - 1 - y) * row + x * bypp
            px[(x, y)] = (d[p + 2], d[p + 1], d[p])     # BGRA byte order -> (r,g,b)
    return w, h, px


def write_bmp24(fn, w, h, px):
    row = (w * 3 + 3) & ~3
    pd = bytearray(row * h)
    for y in range(h):
        for x in range(w):
            r, g, b = px[(x, y)]
            p = (h - 1 - y) * row + x * 3
            pd[p] = b; pd[p + 1] = g; pd[p + 2] = r
    off = 54
    hdr = bytearray(54)
    hdr[0:2] = b'BM'
    struct.pack_into('<I', hdr, 2, off + len(pd))
    struct.pack_into('<I', hdr, 10, off)
    struct.pack_into('<I', hdr, 14, 40)                 # BITMAPINFOHEADER
    struct.pack_into('<ii', hdr, 18, w, h)
    struct.pack_into('<H', hdr, 26, 1)
    struct.pack_into('<H', hdr, 28, 24)                 # 24bpp
    struct.pack_into('<I', hdr, 30, 0)                  # BI_RGB
    struct.pack_into('<I', hdr, 34, len(pd))
    fn.write_bytes(bytes(hdr) + bytes(pd))


def main():
    # write the 24bpp result to the live game config/ AND a repo mirror (assets/config/) so the
    # exact deployed art is tracked in git alongside the 32bpp sources + this converter.
    outdirs = [GAME / "config", HERE / "config"]
    for od in outdirs:
        od.mkdir(exist_ok=True)
    for n in NAMES:
        src = HERE / (n + ".bmp")
        if not src.exists():
            print(f"  MISSING {src}"); continue
        w, h, px = read_bmp(src)
        for od in outdirs:
            write_bmp24(od / (n + ".bmp"), w, h, px)
        print(f"  {n}: {w}x{h} 32bpp -> {n}.bmp 24bpp  (game config/ + assets/config/)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
