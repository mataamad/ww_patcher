"""deep6lib: shared DEEP6 patch/RE tooling (single source of truth).

- files:      known builds, hashing, atomic writes, loading the hyphenated scripts as modules
- pe:         PE section add/remove/find + va_to_off
- patch:      hook/detour/alloc + the shared hook-site dispatchers
- asm:        keystone assembler;  primitives: snippets for the engine's register convention
- debuginfo:  Watcom symbol records;  image: functions, bodies and callers built on them
- gmscript:   GMDATA/NPCDATA containers and the two dialogue-script VMs

Importing the package makes the bundled capstone/keystone/pefile importable.
"""
import sys
from pathlib import Path

_RE_TOOLS = Path(__file__).resolve().parents[1] / "tools" / "re-tools"
if _RE_TOOLS.is_dir() and str(_RE_TOOLS) not in sys.path:
    sys.path.insert(0, str(_RE_TOOLS))
