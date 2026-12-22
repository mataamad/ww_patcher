<#
.SYNOPSIS
  Run Ghidra's analyzeHeadless with the bundled JDK 21, regardless of the system Java.

.DESCRIPTION
  The build box ships Java 8, but Ghidra 12.x requires JDK 21. This wrapper forces
  JAVA_HOME to the vendored tools/jdk-21.0.11+10 so headless analysis "just works",
  then forwards every argument to support/analyzeHeadless.bat.

.EXAMPLE
  # Import the pristine base exe into a fresh project (auto-analyze):
  .\tools\ghidra-headless.ps1 .\ghidra-projects deep6 -import .\exe_variants\deep6-gog-1.0b-hotfix2.exe

.EXAMPLE
  # Re-run a script over an already-imported program:
  .\tools\ghidra-headless.ps1 .\ghidra-projects deep6 -process deep6-gog-1.0b-hotfix2.exe -postScript MyScript.java
#>
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$env:JAVA_HOME = Join-Path $here 'jdk-21.0.11+10'
$headless = Join-Path $here 'ghidra_12.1.2_PUBLIC\support\analyzeHeadless.bat'
& $headless @args
exit $LASTEXITCODE
