#!/usr/bin/env bash
# Print one function's Ghidra C pseudocode by name or VA.
#   tools/decompile.sh CheckBlockInput_
#   tools/decompile.sh 0x58e3cc
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec python "$here/../scripts/ghidra_decompile.py" "$@"
