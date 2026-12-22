"""files: known game builds and the file handling every patcher shares."""
from __future__ import annotations

import hashlib
import importlib.util
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GOG_EXE = ROOT / "exe_variants" / "deep6-gog-1.0b-hotfix2.exe"      # the one exe you supply (see README.md)
NOCD_EXE = GOG_EXE
HP_EXE = GOG_EXE        # Patch 1.00 has the same functions at the same addresses
BASE_SHA = "bff2964ab38c21f333486fdb6dc0319573d0a0f7756777c15df424ba124ecf6c"
SUPPORTED = {
    "0bd076969fd9ab78c74cb6a31972c892e67a2b0dcd7fd97721660fa2d58f27c3": "Heuristic Park Patch 1.00",
    BASE_SHA: "GOG 1.0b hotfix2 (== no-CD hotfix2)",
}


class PatchError(RuntimeError):
    pass


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def check_target(data: bytes, force: bool) -> str:
    name = SUPPORTED.get(sha256(data))
    if name is None and not force:
        raise PatchError(f"unrecognised build (SHA-256 {sha256(data)}). Supported: {', '.join(SUPPORTED.values())}. "
                         "Use --force for a known-good variant; every hook site is still checked.")
    return name or "UNKNOWN (forced)"


def atomic_write(dest: Path, data: bytes) -> None:
    """Write next to dest, then replace it, so a crash never leaves half a file."""
    tmp = dest.with_name(dest.name + ".tmp")
    with open(tmp, "wb") as h:
        h.write(data)
        h.flush()
        os.fsync(h.fileno())
    os.replace(tmp, dest)


def write_result(source: Path, old: bytes, new: bytes, output: Path | None, in_place: bool) -> Path:
    """Write a patcher's result to --output, or over the input after saving it once as <name>.bak."""
    if in_place:
        bak = source.with_name(source.name + ".bak")
        if not bak.exists():
            atomic_write(bak, old)
            print(f"  backup: {bak}")
        output = source
    elif output is None:
        raise PatchError("writing needs --output PATH or --in-place")
    atomic_write(output, new)
    return output


def load_script(path: Path):
    """Import a script whose file name is not a valid module name (apply-merged.py)."""
    name = path.stem.replace("-", "_")
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module                    # dataclasses look their module up here
    spec.loader.exec_module(module)
    return module
