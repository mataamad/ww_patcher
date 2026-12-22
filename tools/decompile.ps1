<#
.SYNOPSIS
  Print one function's Ghidra C pseudocode by name or VA.
.EXAMPLE
  .\tools\decompile.ps1 CheckBlockInput_
  .\tools\decompile.ps1 0x58e3cc
#>
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
& python (Join-Path $here '..\scripts\ghidra_decompile.py') @args
exit $LASTEXITCODE
