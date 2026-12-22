#!/usr/bin/env python3
"""pe -- add / remove / locate a code+data section in the W&W PE (reusable).

Why: the merged final patch needs far more room than the single ~432 B end-of-BEGTEXT
cave, and several feature stubs already collide there. Rather than fight for caves we
append ONE new **RWX** section ("D6PATCH") and let every feature allocate its stub+data
from it (see the bump allocator in apply-merged.py). Being writable, it also removes the
"flip BEGTEXT writable" hack every current patch needs for its mutable flags.

Verified layout of exe_variants/deep6-gog-1.0b-hotfix2.exe (== GOG/no-CD hotfix2):
  6 sections; section table 0x178..0x268; first raw data @0x400 -> 408 free header bytes.
  ImageBase 0x400000, SectionAlignment 0x10000, FileAlignment 0x200, SizeOfImage 0x9d0000
  (image ends VA 0xdd0000). Last file-backed section .rsrc ends @0x1fc600; then ~216 KB of
  appended **Borland debug symbols** (PE debug-dir is empty; no code references that offset;
  32-bit PE => no VROOMM runtime overlay) -> the running game never reads it, so appending
  our section's raw data at EOF is safe and does not move it.

New section (defaults): VA **0xdd0000** (next 64K-aligned RVA after the image), raw data
appended at aligned EOF (**0x232a00**), 64 KB, characteristics **0xE0000020**
(CNT_CODE|MEM_EXECUTE|MEM_READ|MEM_WRITE).

API:
  find_section(data, name)            -> dict|None  (name<=8 chars)
  add_section(data, name, vsize=..., raw_init=b"", characteristics=..., raw_size=None)
                                      -> (new_bytes, sec)   # idempotent: returns existing if present
  remove_section(data, name)          -> new_bytes          # byte-inverse of add (for a clean revert)
  va_to_off(sec, va)                  -> file offset of VA inside that section
CLI (python -m deep6lib.pe EXE): --add/--remove/--info [--name D6PATCH] [--size 0x10000] [--output PATH|--in-place]

Standard library only; dry-run by default; refuses to touch an unrecognised build w/o --force.
"""
from __future__ import annotations

import argparse
import struct
import sys
from pathlib import Path

from .files import PatchError, SUPPORTED, check_target, sha256, write_result

# section characteristics
IMAGE_SCN_CNT_CODE = 0x00000020
IMAGE_SCN_MEM_EXECUTE = 0x20000000
IMAGE_SCN_MEM_READ = 0x40000000
IMAGE_SCN_MEM_WRITE = 0x80000000
RWX = IMAGE_SCN_CNT_CODE | IMAGE_SCN_MEM_EXECUTE | IMAGE_SCN_MEM_READ | IMAGE_SCN_MEM_WRITE  # 0xE0000020

DEFAULT_NAME = "D6PATCH"
DEFAULT_VSIZE = 0x10000  # 64 KB -- dwarfs every planned feature; bump freely if ever needed


class PEError(PatchError):
    pass


def _align(x: int, a: int) -> int:
    return (x + a - 1) // a * a


class PE:
    """Thin view over the PE header fields we touch."""

    def __init__(self, data: bytes):
        self.d = data
        if data[:2] != b"MZ":
            raise PEError("not an MZ/PE file")
        self.pe = struct.unpack_from("<I", data, 0x3C)[0]
        if data[self.pe:self.pe + 4] != b"PE\0\0":
            raise PEError("bad PE signature")
        self.nsec = struct.unpack_from("<H", data, self.pe + 6)[0]
        self.optsz = struct.unpack_from("<H", data, self.pe + 20)[0]
        self.opt = self.pe + 24
        if struct.unpack_from("<H", data, self.opt)[0] != 0x10B:
            raise PEError("not PE32 (expected optional-header magic 0x10b)")
        self.image_base = struct.unpack_from("<I", data, self.opt + 28)[0]
        self.sect_align = struct.unpack_from("<I", data, self.opt + 32)[0]
        self.file_align = struct.unpack_from("<I", data, self.opt + 36)[0]
        self.size_of_image = struct.unpack_from("<I", data, self.opt + 56)[0]
        self.size_of_headers = struct.unpack_from("<I", data, self.opt + 60)[0]
        self.sectbl = self.opt + self.optsz

    def sections(self):
        out = []
        for i in range(self.nsec):
            o = self.sectbl + i * 40
            name = self.d[o:o + 8].rstrip(b"\0").decode("latin1")
            vs, va, rs, rp = struct.unpack_from("<IIII", self.d, o + 8)
            ch = struct.unpack_from("<I", self.d, o + 36)[0]
            out.append({"index": i, "hdr_off": o, "name": name, "vsize": vs,
                        "va": self.image_base + va, "rva": va, "raw_size": rs,
                        "raw_ptr": rp, "flags": ch})
        return out

    def read(self, va: int, n: int) -> bytes:
        """n bytes at an address, from any section stored in the file (raw size: Borland leaves vsize 0)"""
        for s in self.sections():
            if s["raw_ptr"] and s["va"] <= va < s["va"] + s["raw_size"]:
                at = va_to_off(s, va)
                return self.d[at:min(at + n, s["raw_ptr"] + s["raw_size"])]
        raise PEError(f"VA {va:#x} is not stored in the file")


def find_section(data: bytes, name: str = DEFAULT_NAME):
    for s in PE(data).sections():
        if s["name"] == name:
            return s
    return None


def va_to_off(sec: dict, va: int) -> int:
    if not (sec["va"] <= va < sec["va"] + sec["raw_size"]):
        raise PEError(f"VA {va:#x} not inside section {sec['name']} "
                      f"({sec['va']:#x}..{sec['va'] + sec['raw_size']:#x})")
    return sec["raw_ptr"] + (va - sec["va"])


def add_section(data: bytes, name: str = DEFAULT_NAME, vsize: int = DEFAULT_VSIZE,
                raw_init: bytes = b"", characteristics: int = RWX, raw_size: int | None = None):
    """Append a new section. Idempotent: if `name` already exists, returns (data, that section).
    raw_size defaults to align(vsize, file_align); raw_init seeds the start of the raw data."""
    existing = find_section(data, name)
    if existing is not None:
        return data, existing

    pe = PE(data)
    if len(name.encode()) > 8:
        raise PEError("section name must be <= 8 bytes")
    if raw_size is None:
        raw_size = _align(vsize, pe.file_align)
    if len(raw_init) > raw_size:
        raise PEError("raw_init larger than raw_size")

    # 1) header slot must be free (zero) and fit before the first raw data / SizeOfHeaders
    new_hdr = pe.sectbl + pe.nsec * 40
    first_raw = min((s["raw_ptr"] for s in pe.sections() if s["raw_ptr"] > 0), default=pe.size_of_headers)
    if new_hdr + 40 > min(first_raw, pe.size_of_headers):
        raise PEError(f"no room for a new section header (slot {new_hdr:#x}+40 > {min(first_raw, pe.size_of_headers):#x})")
    if data[new_hdr:new_hdr + 40] != b"\0" * 40:
        raise PEError(f"section-header slot {new_hdr:#x} is not zero; refusing")

    # 2) placement: VA after the image (section-aligned), raw data at aligned EOF
    va_rva = _align(pe.size_of_image, pe.sect_align)
    raw_ptr = _align(len(data), pe.file_align)

    out = bytearray(data)
    out.extend(b"\0" * (raw_ptr - len(out)))            # pad to aligned EOF
    body = bytearray(raw_size)
    body[:len(raw_init)] = raw_init
    out.extend(body)                                     # the section's raw data

    # 3) write the section header
    hdr = bytearray(40)
    hdr[0:len(name)] = name.encode()
    struct.pack_into("<IIII", hdr, 8, vsize, va_rva, raw_size, raw_ptr)
    struct.pack_into("<I", hdr, 36, characteristics)
    out[new_hdr:new_hdr + 40] = hdr

    # 4) fix up the file header (nsec) + optional header (SizeOfImage)
    struct.pack_into("<H", out, pe.pe + 6, pe.nsec + 1)
    struct.pack_into("<I", out, pe.opt + 56, _align(va_rva + vsize, pe.sect_align))

    sec = find_section(bytes(out), name)
    return bytes(out), sec


def remove_section(data: bytes, name: str = DEFAULT_NAME) -> bytes:
    """Drop the LAST section + its raw data. Restores a functionally-identical PE, but may leave
    up to FileAlignment-1 (511) zero bytes of alignment padding at EOF -- add() had to pad the
    base exe's unaligned length up to a FileAlignment boundary for PointerToRawData, and we can't
    tell that padding from the base's own trailing zeros. Not for byte-identical revert; always
    build merged exes FROM the pristine exe_variants base, not by removing from a built one."""
    pe = PE(data)
    secs = pe.sections()
    target = next((s for s in secs if s["name"] == name), None)
    if target is None:
        raise PEError(f"no section named {name}")
    if target["index"] != pe.nsec - 1:
        raise PEError("only the last section can be cleanly removed")
    out = bytearray(data)
    # truncate the section's raw data (it is the tail of the file)
    if target["raw_ptr"] + target["raw_size"] != len(data):
        raise PEError("section raw data is not the file tail; refusing to truncate")
    del out[target["raw_ptr"]:]
    # recompute SizeOfImage as the max section extent among the REMAINING sections
    remaining = [s for s in secs if s["index"] != target["index"]]
    new_soi = max(_align(s["rva"] + (s["vsize"] or s["raw_size"]), pe.sect_align) for s in remaining)
    struct.pack_into("<I", out, pe.opt + 56, new_soi)
    struct.pack_into("<H", out, pe.pe + 6, pe.nsec - 1)
    out[target["hdr_off"]:target["hdr_off"] + 40] = b"\0" * 40
    return bytes(out)


# --------------------------------------------------------------------------- CLI
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("exe", type=Path)
    ap.add_argument("--add", action="store_true")
    ap.add_argument("--remove", action="store_true")
    ap.add_argument("--info", action="store_true")
    ap.add_argument("--name", default=DEFAULT_NAME)
    ap.add_argument("--size", type=lambda s: int(s, 0), default=DEFAULT_VSIZE)
    ap.add_argument("--output", type=Path)
    ap.add_argument("--in-place", action="store_true")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args(argv)
    try:
        data = a.exe.read_bytes()
        pe = PE(data)
        if a.info or not (a.add or a.remove):
            print(f"{a.exe}  ({SUPPORTED.get(sha256(data), 'unknown')})")
            print(f"  ImageBase {pe.image_base:#x}  SectAlign {pe.sect_align:#x}  FileAlign {pe.file_align:#x}"
                  f"  SizeOfImage {pe.size_of_image:#x}  nsec {pe.nsec}")
            for s in pe.sections():
                print(f"  {s['name']:<9} VA {s['va']:#010x} vsz {s['vsize']:#08x} "
                      f"raw {s['raw_ptr']:#08x}+{s['raw_size']:#08x} flags {s['flags']:#010x}")
            got = find_section(data, a.name)
            print(f"  section {a.name!r}: {'PRESENT @ VA %#x' % got['va'] if got else 'absent'}")
            return 0
        if a.add:
            check_target(data, a.force)                 # only gate the pristine base; --remove reverts a patched exe
            new, sec = add_section(data, a.name, a.size)
            what = f"added {a.name!r}: VA {sec['va']:#x} vsize {sec['vsize']:#x} raw {sec['raw_ptr']:#x}+{sec['raw_size']:#x} RWX"
        else:
            new = remove_section(data, a.name)
            what = f"removed {a.name!r}"
        if not (a.in_place or a.output):
            print(f"[dry run] {a.exe}: would {what} (need --output/--in-place)")
            return 0
        dest = write_result(a.exe, data, new, a.output, a.in_place)
        print(f"[ok] {dest}: {what}")
        print(f"  output SHA-256: {sha256(new)}")
        return 0
    except PatchError as e:
        print(f"error: {e}", file=sys.stderr); return 2


if __name__ == "__main__":
    raise SystemExit(main())
