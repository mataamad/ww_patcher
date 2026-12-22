#!/usr/bin/env bash
# Run Ghidra's analyzeHeadless with the bundled JDK 21 (system Java is 8; Ghidra 12.x needs 21).
# Forwards all args to support/analyzeHeadless.bat. Usable from the Bash tool / scripts / agents.
#
#   tools/ghidra-headless.sh ./ghidra-projects deep6 -import ./exe_variants/deep6-gog-1.0b-hotfix2.exe
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export JAVA_HOME="$here/jdk-21.0.11+10"
exec cmd //c "$here\\ghidra_12.1.2_PUBLIC\\support\\analyzeHeadless.bat" "$@"
