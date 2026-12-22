# build.ps1 -- build the native ww_patcher client (d6apply.exe + ww_patcher.exe installer).
#
# Steps: (1) regenerate manifest.bin and features.nsh from the fixed-slot engine, (2) compile d6apply.c, (3) run
# makensis on ww_patcher.nsi. Run from anywhere; paths are resolved relative to this script.
#
#   powershell -ExecutionPolicy Bypass -File ww_patcher\client\build.ps1
#   ...\build.ps1 -Compiler watcom     # use OpenWatcom (Win98/XP-capable) instead of MSVC
#
# MSVC (VS 2026 "Desktop development with C++") builds a Win11 exe -- fine for dev/test, but it will
# NOT run on Win98/XP. For the shipping client use -Compiler watcom (OpenWatcom 2.0), then verify in
# a VM (plan task V7).
param([ValidateSet("msvc","watcom")] [string]$Compiler = "msvc")

$ErrorActionPreference = "Stop"
$client = Split-Path -Parent $MyInvocation.MyCommand.Path
$root   = Resolve-Path (Join-Path $client "..\..")

Write-Host "== 1. regenerate manifest ==" -ForegroundColor Cyan
Push-Location $root
python -m ww_patcher.emit_manifest
if ($LASTEXITCODE -ne 0) { throw "emit_manifest failed" }
Pop-Location

Write-Host "== 2. compile d6apply.exe ($Compiler) ==" -ForegroundColor Cyan
$src = Join-Path $client "d6apply.c"
$exe = Join-Path $client "d6apply.exe"
if ($Compiler -eq "msvc") {
    $vswhere = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe"
    if (-not (Test-Path $vswhere)) { throw "vswhere not found; is VS with C++ installed?" }
    $vs = & $vswhere -latest -prerelease -property installationPath
    $vcvars = Join-Path $vs "VC\Auxiliary\Build\vcvars32.bat"
    if (-not (Test-Path $vcvars)) { throw "vcvars32.bat not found under $vs" }
    # /MANIFESTUAC asInvoker: never elevate (also see the non-"patch" filename -> no installer detection).
    # Build inside $client so cl's .obj lands there, not in the repo root.
    Push-Location $client
    cmd /c "`"$vcvars`" && cl /nologo /O2 /W3 /Fe:`"$exe`" `"$src`" /link /MANIFESTUAC:`"level='asInvoker' uiAccess='false'`""
    $rc = $LASTEXITCODE
    Remove-Item -ErrorAction SilentlyContinue (Join-Path $client "d6apply.obj")
    Pop-Location
    if ($rc -ne 0) { throw "cl failed" }
    Write-Host "NOTE: MSVC build runs on Win7+; NOT Win98/XP. Use -Compiler watcom for the release." -ForegroundColor Yellow
} else {
    # OpenWatcom 2.0: -bt=nt yields a subsystem-4.0 Win32 console exe that also runs on Win9x.
    if (-not $env:WATCOM) { throw "`$env:WATCOM not set; install OpenWatcom 2.0 and run its setvars." }
    & "$env:WATCOM\binnt\wcl386.exe" -q -bt=nt -fe="$exe" "$src"
    if ($LASTEXITCODE -ne 0) { throw "wcl386 failed" }
}

Write-Host "== 3. makensis -> ww_patcher.exe ==" -ForegroundColor Cyan
$makensis = @(
    (Join-Path $root "tools\nsis-3.11\makensis.exe"),
    "${env:ProgramFiles(x86)}\NSIS\makensis.exe",
    "${env:ProgramFiles}\NSIS\makensis.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $makensis) { throw "makensis not found; run: python tools\fetch-tools.py" }
& $makensis (Join-Path $client "ww_patcher.nsi")
if ($LASTEXITCODE -ne 0) { throw "makensis failed" }

Write-Host "== done: $(Join-Path $client 'ww_patcher.exe') ==" -ForegroundColor Green
