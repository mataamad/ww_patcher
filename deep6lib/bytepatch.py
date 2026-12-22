"""bytepatch: a patcher that swaps a few bytes at one place, forwards or back. Dry run unless told to write.

Before a write, the bytes at the site and everything around them must be what the patch expects. A file whose
whole hash is not listed needs --force on top; the result of a listed file must match its recorded hash.
"""
from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

from .files import PatchError, sha256, write_result


@dataclass(frozen=True)
class BytePatch:
    site: int                                     # file offset of the changed bytes
    old: bytes
    new: bytes
    old_text: str
    new_text: str
    region: tuple[int, int]                       # (file offset, size) of the routine or script around the site
    region_sha256: str                            # of that region without the site bytes
    targets: tuple[tuple[str, str, str], ...]     # (name, SHA-256 before, SHA-256 after)

    def bytes_at_site(self, data: bytes) -> bytes:
        return data[self.site:self.site + len(self.old)]

    def region_ok(self, data: bytes) -> bool:
        start, size = self.region
        return sha256(data[start:self.site] + data[self.site + len(self.old):start + size]) == self.region_sha256

    def swap(self, data: bytes, restore: bool, force: bool) -> tuple[str, bytes]:
        """(name of the file recognised, the new contents)"""
        frm, to = (self.new, self.old) if restore else (self.old, self.new)
        if not self.region_ok(data):
            raise PatchError(f"the bytes around {self.site:#x} are not the ones this patch is for; nothing to change")
        found = self.bytes_at_site(data)
        if found == to:
            raise PatchError("already in its original state" if restore else "already patched")
        if found != frm:
            raise PatchError(f"bytes at {self.site:#x} are {found.hex(' ')}, expected {frm.hex(' ')}")
        out = data[:self.site] + to + data[self.site + len(to):]
        for name, before, after in self.targets:
            want_in, want_out = (after, before) if restore else (before, after)
            if sha256(data) == want_in:
                if sha256(out) != want_out:
                    raise PatchError(f"internal check failed: produced {sha256(out)}, expected {want_out}")
                return name, out
        if not force:
            raise PatchError(f"unrecognised file (SHA-256 {sha256(data)}). The bytes around the site do match, so it "
                             "is probably a compatible variant: --force patches it.")
        return "UNKNOWN (forced)", out


def main(patch: BytePatch, doc: str) -> int:
    ap = argparse.ArgumentParser(description=doc, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file", type=Path)
    ap.add_argument("--apply", action="store_true", help="write the change (default: dry run)")
    ap.add_argument("--restore", action="store_true", help="put the original bytes back")
    ap.add_argument("--output", type=Path, help="write the result to this new file")
    ap.add_argument("--in-place", action="store_true", help="change the file itself (keeps a .bak)")
    ap.add_argument("--force", action="store_true", help="allow an unlisted file; the site is still checked")
    a = ap.parse_args()
    try:
        data = a.file.read_bytes()
        # A dry run previews whichever direction is possible.
        restore = a.restore or (not a.apply and patch.bytes_at_site(data) == patch.new)
        name, out = patch.swap(data, restore, a.force)
        frm, to = (patch.new, patch.old) if restore else (patch.old, patch.new)
        frm_text, to_text = (patch.new_text, patch.old_text) if restore else (patch.old_text, patch.new_text)
        print(f"  file    : {name}  {sha256(data)}")
        print(f"  {patch.site:#08x}: {frm.hex(' ')}  {frm_text}\n         -> {to.hex(' ')}  {to_text}")
        print(f"  result  : {sha256(out)}")
        if a.apply or (a.restore and (a.output or a.in_place)):
            print(f"{'restored' if restore else 'applied'}: {write_result(a.file, data, out, a.output, a.in_place)}")
        else:
            print(f"dry run: would {'restore' if restore else 'patch'} this file")
        return 0
    except (PatchError, OSError) as exc:
        print(f"error: {a.file}: {exc}", file=sys.stderr)
        return 2
