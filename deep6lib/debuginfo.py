"""Watcom debug-info reader for deep6.exe: the single parser for symbol names.

The info sits after the last original PE section. Layout (all little-endian):

    ov+0x00  "C\\0CPP\\0" language table, 10 bytes in all
    base = ov+0x0a: section header
        u32 modules_off, u32 globals_off, u32 addr_off, u32 size      (relative to base)
    modules  [u16 lang][3 x (u32 off, u16 count)][u8 len][path]
    globals  [u32 off][u16 seg][u16 mod][u8 kind][u8 len][name]
    addr     [u32 off][u16 seg][u16 count] then count x [u32 size][u16 mod]

Every fixed part comes BEFORE its name. Until 2026-12-22 the project read [len][name][fields], which
gave each name the address of the NEXT symbol; notes written before then may carry shifted names.
"""
from __future__ import annotations

import struct
from bisect import bisect_right
from dataclasses import dataclass
from pathlib import Path

MAGIC = b"C\0CPP\0"
HEADER = 0x0A

# (seg, kind) -> class. Segment 1 is code (BEGTEXT), segment 2 is data (DGROUP and .bss).
PUBLIC_CODE, STATIC_CODE = (1, 4), (1, 5)


@dataclass(frozen=True)
class Record:
    name: str
    off: int
    seg: int
    mod: int
    kind: int
    file_off: int


@dataclass(frozen=True)
class DebugInfo:
    overlay: int
    end: int
    seg_base: dict[int, int]
    modules: list[tuple[int, str, str]]        # file offset, path, fixed fields as hex
    records: list[Record]
    ranges: dict[int, list[tuple[int, int, int]]]  # seg -> sorted (start, end, module index)

    def module_at(self, seg: int, off: int) -> int | None:
        """Module that owns an address, from the linker's own address table."""
        spans = self.ranges.get(seg, [])
        i = bisect_right(spans, (off, 0xFFFFFFFF, 0xFFFF)) - 1
        return spans[i][2] if i >= 0 and spans[i][0] <= off < spans[i][1] else None


def locate(data: bytes) -> tuple[int, int, dict[int, int]]:
    """(overlay start, overlay end, {segment: base VA}). Works with a section appended after it."""
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    if data[:2] != b"MZ" or data[pe:pe + 4] != b"PE\0\0":
        raise ValueError("not a PE file")
    count, opt = struct.unpack_from("<H", data, pe + 6)[0], struct.unpack_from("<H", data, pe + 20)[0]
    image_base = struct.unpack_from("<I", data, pe + 24 + 28)[0]
    va, starts, ends = {}, [], []
    for i in range(count):
        entry = pe + 24 + opt + i * 40
        rva, size, raw = struct.unpack_from("<III", data, entry + 12)
        va[data[entry:entry + 8].rstrip(b"\0")] = image_base + rva
        if raw and size:
            starts.append(raw)
            ends.append(raw + size)
    ov = next((e for e in sorted(set(ends), reverse=True) if data[e:e + 6] == MAGIC), None)
    if ov is None:
        raise ValueError("Watcom debug info not found")
    return ov, min((s for s in starts if s > ov), default=len(data)), {1: va[b"BEGTEXT"], 2: va[b"DGROUP"]}


def _name(data: bytes, pos: int, end: int) -> tuple[str, int]:
    stop = pos + 1 + data[pos]
    raw = data[pos + 1:stop]
    if not raw or stop > end or not all(32 <= b < 127 for b in raw):
        raise ValueError(f"bad name at file offset 0x{pos:x}")
    return raw.decode("ascii"), stop


def parse(data: bytes) -> DebugInfo:
    """Walk all three tables. Raises rather than resyncing: a table must end exactly on the next."""
    ov, limit, seg_base = locate(data)
    base = ov + HEADER
    mod_off, gbl_off, addr_off, size = struct.unpack_from("<4I", data, base)
    if not 0 < mod_off < gbl_off < addr_off < size <= limit - base:
        raise ValueError("implausible debug section header")

    modules, pos, end = [], base + mod_off, base + gbl_off
    while pos < end:
        fields = data[pos:pos + 20].hex()
        path, nxt = _name(data, pos + 20, end)
        modules.append((pos, path, fields))
        pos = nxt

    records, end = [], base + addr_off
    while pos < end:
        off, seg, mod, kind = struct.unpack_from("<IHHB", data, pos)
        name, nxt = _name(data, pos + 9, end)
        if mod >= len(modules):
            raise ValueError(f"bad module index at file offset 0x{pos:x}")
        records.append(Record(name, off, seg, mod, kind, pos))
        pos = nxt

    ranges: dict[int, list[tuple[int, int, int]]] = {}
    end = base + size
    while pos + 8 <= end:
        off, seg, count = struct.unpack_from("<IHH", data, pos)
        pos += 8
        if count == 0 or pos + count * 6 > end:
            break
        for _ in range(count):
            length, mod = struct.unpack_from("<IH", data, pos)
            pos += 6
            ranges.setdefault(seg, []).append((off, off + length, mod))
            off += length
    for spans in ranges.values():
        spans.sort()
    return DebugInfo(ov, limit, seg_base, modules, records, ranges)


def load(path: str | Path) -> DebugInfo:
    return parse(Path(path).read_bytes())
