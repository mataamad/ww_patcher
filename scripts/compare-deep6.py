#!/usr/bin/env python3
"""Report exact changed-byte counts and contiguous runs between two binaries."""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def changed_runs(left: bytes, right: bytes) -> list[tuple[int, int]]:
    changed = [index for index, pair in enumerate(zip(left, right)) if pair[0] != pair[1]]
    if not changed:
        return []
    runs: list[tuple[int, int]] = []
    start = previous = changed[0]
    for index in changed[1:]:
        if index != previous + 1:
            runs.append((start, previous))
            start = index
        previous = index
    runs.append((start, previous))
    return runs


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("left", type=Path)
    parser.add_argument("right", type=Path)
    parser.add_argument("--show-bytes", action="store_true")
    args = parser.parse_args()

    left = args.left.read_bytes()
    right = args.right.read_bytes()
    runs = changed_runs(left, right)
    changed_count = sum(end - start + 1 for start, end in runs)

    print(f"left:  {args.left} ({len(left)} bytes, {sha256(left)})")
    print(f"right: {args.right} ({len(right)} bytes, {sha256(right)})")
    print(f"changed in common length: {changed_count} bytes in {len(runs)} runs")
    print(f"length delta: {len(right) - len(left):+d} bytes")

    for start, end in runs:
        label = f"0x{start:08x}" if start == end else f"0x{start:08x}-0x{end:08x}"
        if args.show_bytes:
            left_bytes = left[start : end + 1].hex(" ")
            right_bytes = right[start : end + 1].hex(" ")
            print(f"{label}: {left_bytes} -> {right_bytes}")
        else:
            print(label)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
