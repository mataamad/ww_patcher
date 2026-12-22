#!/usr/bin/env python3
"""Fetch the vendored heavy binaries for the DEEP6 RE pipeline into tools/.

Downloads + extracts, into this `tools/` directory:
  * Ghidra 12.1.2 (public release)      -> tools/ghidra_12.1.2_PUBLIC/
  * Eclipse Temurin JDK 21.0.11+10 (x64) -> tools/jdk-21.0.11+10/

Ghidra 12.x requires a JDK 21 runtime; the system JDK on the build box is Java 8,
so we bundle our own JDK and point Ghidra at it (see tools/README.md). Use `py`/`python`.

Idempotent: skips a download whose target folder already exists. Pass --force to redo.

    python tools/fetch-tools.py            # fetch whatever is missing
    python tools/fetch-tools.py --force    # re-download + re-extract everything

See tools/README.md for pinned versions, sizes, and the headless wrapper.
"""
from __future__ import annotations

import argparse
import sys
import urllib.request
import zipfile
from pathlib import Path

TOOLS = Path(__file__).resolve().parent

# (target-folder-name, expected-size-bytes, url)
GHIDRA = (
    "ghidra_12.1.2_PUBLIC",
    572803866,
    "https://github.com/NationalSecurityAgency/ghidra/releases/download/"
    "Ghidra_12.1.2_build/ghidra_12.1.2_PUBLIC_20260605.zip",
)
JDK = (
    "jdk-21.0.11+10",
    205073954,
    "https://github.com/adoptium/temurin21-binaries/releases/download/"
    "jdk-21.0.11%2B10/OpenJDK21U-jdk_x64_windows_hotspot_21.0.11_10.zip",
)
# NSIS 3.11 portable zip — makensis for building the ww_patcher installer (ww_patcher/client/).
# sha256 c7d27f780ddb6cffb4730138cd1591e841f4b7edb155856901cdf5f214394fa1
NSIS = (
    "nsis-3.11",
    2361546,
    "https://downloads.sourceforge.net/project/nsis/NSIS%203/3.11/nsis-3.11.zip",
)


def fetch(item: tuple[str, int, str], force: bool) -> None:
    name, expect_size, url = item
    dest = TOOLS / name
    if dest.exists() and not force:
        print(f"[skip] {name} already present at {dest}")
        return
    zip_path = TOOLS / (name + ".zip")
    print(f"[get ] {url}\n       -> {zip_path}")
    urllib.request.urlretrieve(url, zip_path)
    got = zip_path.stat().st_size
    if got != expect_size:
        raise SystemExit(
            f"[FAIL] {name}: downloaded {got} bytes, expected {expect_size}. "
            "Aborting (partial/corrupt download)."
        )
    print(f"[ok  ] {got} bytes (matches expected size)")
    print(f"[unzip] -> {TOOLS}")
    with zipfile.ZipFile(zip_path) as zf:
        zf.extractall(TOOLS)
    zip_path.unlink()
    print(f"[done] {name}\n")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--force", action="store_true", help="re-download even if present")
    args = ap.parse_args()
    for item in (JDK, GHIDRA, NSIS):
        fetch(item, args.force)
    print("All tools present under", TOOLS)
    return 0


if __name__ == "__main__":
    sys.exit(main())
