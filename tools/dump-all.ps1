<#
.SYNOPSIS
  Regenerate the whole-exe Ghidra corpus + symbol/xref DB.
.DESCRIPTION
  Thin wrapper over scripts/ghidra_dump.py. Forwards all flags (--limit N, --reimport, --db-only).
.EXAMPLE
  .\tools\dump-all.ps1
  .\tools\dump-all.ps1 --reimport
#>
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
& python (Join-Path $here '..\scripts\ghidra_dump.py') @args
exit $LASTEXITCODE
