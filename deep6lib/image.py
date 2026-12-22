"""image: an exe with its functions: names and bodies from the debug info, callers, disassembly."""
from __future__ import annotations

import bisect
import collections
import re
import struct
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

from . import debuginfo
from .files import sha256
from .pe import PE

NAME_RE = re.compile(r"[A-Za-z_?$@][A-Za-z0-9_?$@:.<>~]*\Z")


@dataclass(frozen=True, order=True)
class CodeSymbol:
    offset: int
    name: str
    module: int
    record_file_offset: int


@dataclass
class Image:
    path: Path
    data: bytes
    code_va: int
    code_raw: int
    code_size: int
    overlay_base: int
    symbols: list[CodeSymbol]

    @property
    def sha256(self) -> str:
        return sha256(self.data)

    def file_offset(self, symbol_offset: int) -> int:
        return self.code_raw + symbol_offset

    def va(self, symbol_offset: int) -> int:
        return self.code_va + symbol_offset

    def symbols_by_name(self) -> dict[str, list[CodeSymbol]]:
        result: dict[str, list[CodeSymbol]] = collections.defaultdict(list)
        for symbol in self.symbols:
            result[symbol.name].append(symbol)
        return result

    @cached_property
    def name_at(self) -> dict[int, str]:
        """offset -> first name there, in address order"""
        first: dict[int, str] = {}
        for s in self.symbols:                    # sorted by offset, preferred name first
            first.setdefault(s.offset, s.name)
        return first

    @cached_property
    def offsets(self) -> list[int]:
        return list(self.name_at)

    def name_of(self, va: int) -> str:
        """Function starting exactly at va."""
        return self.name_at.get(va - self.code_va, f"sub_{va:x}")

    def body(self, symbol: CodeSymbol) -> bytes:
        index = bisect.bisect_right(self.offsets, symbol.offset)
        end = self.offsets[index] if index < len(self.offsets) else self.code_size
        start_file = self.file_offset(symbol.offset)
        return self.data[start_file : self.file_offset(end)]

    def containing_symbol(self, symbol_offset: int) -> CodeSymbol | None:
        index = bisect.bisect_right(self.offsets, symbol_offset) - 1
        if index < 0:
            return None
        return next(symbol for symbol in self.symbols if symbol.offset == self.offsets[index])


def parse_pe(path: Path) -> Image:
    data = path.read_bytes()
    code = next((s for s in PE(data).sections() if s["name"] == "BEGTEXT"), None)
    if code is None:
        raise ValueError(f"{path}: BEGTEXT section not found")
    code_size = code["raw_size"]

    info = debuginfo.parse(data)
    symbols = {
        CodeSymbol(r.off, r.name, r.mod, r.file_off)
        for r in info.records
        if (r.seg, r.kind) == debuginfo.PUBLIC_CODE and 0x100 <= r.off < code_size and NAME_RE.fullmatch(r.name)
    }

    return Image(
        path=path,
        data=data,
        code_va=code["va"],
        code_raw=code["raw_ptr"],
        code_size=code_size,
        overlay_base=info.overlay,
        # at a shared address, list the plain name before its _underscored twin
        symbols=sorted(symbols, key=lambda s: (s.offset, s.name.startswith("_"), s.name)),
    )


def one_symbol(image: Image, name: str) -> CodeSymbol:
    matches = image.symbols_by_name().get(name, [])
    if len(matches) != 1:
        raise ValueError(f"{image.path.name}: expected one {name}, found {len(matches)}")
    return matches[0]


def direct_call_sites(image: Image, target: CodeSymbol) -> list[tuple[int, CodeSymbol | None]]:
    """(offset of the call, function it is in) for every `call rel32` to target."""
    sites: list[tuple[int, CodeSymbol | None]] = []
    code = image.data[image.code_raw:image.code_raw + image.code_size]
    at = code.find(b"\xE8")
    while 0 <= at < len(code) - 5:
        if at + 5 + struct.unpack_from("<i", code, at + 1)[0] == target.offset:
            sites.append((at, image.containing_symbol(at)))
        at = code.find(b"\xE8", at + 1)
    return sites


def disasm_resync(md, code: bytes, base_va: int):
    """Every decodable instruction. Capstone stops at the first byte it cannot decode (jump tables, padding
    between functions); this carries on one byte further each time."""
    view, pos = memoryview(code), 0
    while pos < len(code):
        last = pos
        for ins in md.disasm(view[pos:], base_va + pos):
            yield ins
            last = ins.address - base_va + ins.size
        pos = last + 1 if last == pos else last
