"""patch: building blocks for composing DEEP6 exe patches.

  Alloc        bump allocator over the D6PATCH section (or over one slot of it)
  place        write a blob into the section;  place_cave: measure, allocate, build and place
  jmp / call   5-byte rel32 detours;  hook: install one, checking the original bytes first
  DISPATCHERS  hook sites that several features share. A feature builds a `ret`-terminated routine and
               appends ("name", va) to subs[kind]; one dispatcher per kind calls each in turn.

Site addresses and the rules for each kind: analysis/data/key-functions.md.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass

from . import pe


class Alloc:
    """Bump allocator over the D6PATCH section (VA space)."""

    def __init__(self, sec: dict):
        self.base = self.cur = sec["va"]
        self.end = sec["va"] + sec["vsize"]

    def region(self, size: int, align: int = 16) -> int:
        va = (self.cur + align - 1) // align * align
        if va + size > self.end:
            raise RuntimeError(f"D6PATCH space full: need {size} B at {va:#x}, end {self.end:#x}")
        self.cur = va + size
        return va

    def used(self) -> int:
        return self.cur - self.base


def off(va: int) -> int:                        # BEGTEXT file offset (hooks live in BEGTEXT)
    return 0x400 + (va - 0x410000)


def place(out: bytearray, sec: dict, va: int, blob: bytes) -> None:
    o = pe.va_to_off(sec, va)
    out[o:o + len(blob)] = blob


def place_cave(out: bytearray, sec: dict, alloc: Alloc, build, spare: int = 0):
    """build(va) returns (blob, ...). Build once to measure, then again at the allocated address.
    `spare` covers encodings that change length with the address. Returns (va, build's result)."""
    size = len(build(alloc.base)[0]) + spare
    va = alloc.region(size)
    result = build(va)
    if len(result[0]) > size:
        raise RuntimeError(f"cave grew from {size} to {len(result[0])} B when moved to {va:#x}")
    place(out, sec, va, result[0])
    return va, result


def jmp(site: int, target: int, size: int = 5) -> bytes:
    return b"\xE9" + struct.pack("<i", target - (site + 5)) + b"\x90" * (size - 5)


def call(site: int, target: int) -> bytes:
    return b"\xE8" + struct.pack("<i", target - (site + 5))


def hook(out: bytearray, site: int, orig: bytes, detour: bytes, tag: str) -> None:
    o = off(site)
    cur = bytes(out[o:o + len(orig)])
    if cur != orig:
        raise RuntimeError(f"[{tag}] hook site {site:#x}: expected {orig.hex(' ')} but found "
                           f"{cur.hex(' ')} (already patched? wrong base?)")
    if len(detour) != len(orig):
        raise RuntimeError(f"[{tag}] detour len {len(detour)} != orig len {len(orig)} at {site:#x}")
    out[o:o + len(detour)] = detour


@dataclass(frozen=True)
class Dispatcher:
    """One detour shared by several features.

    Entry kind (prologue set): the site is a function entry. Call each routine, replay the prologue,
    continue after it. Call kind (target set): the sites are `call target`. Call the real target once,
    pass eax through each routine, return."""
    kind: str
    sites: tuple[int, ...]
    prologue: bytes = b""
    target: int = 0

    def original(self, site: int) -> bytes:
        return call(site, self.target) if self.target else self.prologue

    def build(self, va: int, subs) -> bytes:
        b = call(va, self.target) if self.target else b""
        for _, sub in subs:
            b += call(va + len(b), sub)
        if self.target:
            return b + b"\xC3"
        b += self.prologue
        return b + jmp(va + len(b), self.sites[0] + len(self.prologue))

    def install(self, out: bytearray, sec: dict, alloc: Alloc, subs) -> tuple[int, int]:
        """Returns (va, size) of the dispatcher."""
        va, (blob,) = place_cave(out, sec, alloc, lambda v: (self.build(v, subs),))
        for site in self.sites:
            detour = call(site, va) if self.target else jmp(site, va)
            hook(out, site, self.original(site), detour, f"{self.kind}-dispatch")
        return va, len(blob)


DISPATCHERS = (
    # Card_CompleteScene_, the last draw before the picture is shown: overlays drawn here survive.
    # Routines must preserve every register.
    Dispatcher("present", (0x0058E3CC,), prologue=bytes.fromhex("5351525755")),
    # SetModeButtons_, late in each frame's HUD drawing.
    Dispatcher("render", (0x004857DC,), prologue=bytes.fromhex("53515631db")),
    # The two WaveStatus_ polls in CheckSFXQueue_. eax = status; negative ends the clip. Touch nothing else.
    Dispatcher("voice", (0x004D9A0D, 0x004D9ACE), target=0x004DA698),
    # CheckDialogQueue_, once per frame on every screen that can show dialogue. Preserve every register.
    Dispatcher("tick", (0x00589A84,), prologue=bytes.fromhex("5351525657")),
)


def new_subs() -> dict[str, list[tuple[str, int]]]:
    return {d.kind: [] for d in DISPATCHERS}
