#!/usr/bin/env bash
# Regenerate the whole-exe Ghidra corpus + symbol/xref DB.
# Thin wrapper over scripts/ghidra_dump.py; forwards flags (--limit N, --reimport, --db-only).
#   tools/dump-all.sh              # full run
#   tools/dump-all.sh --reimport   # wipe project + re-analyze
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec python "$here/../scripts/ghidra_dump.py" "$@"
