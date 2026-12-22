@rem usage: run.bat <patched exe> <render VA hex> <table VA hex>   (VAs: see apply-teleport.py output; table = region VA + 0x30)
@for /f "usebackq delims=" %%i in (`"%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe" -latest -prerelease -property installationPath`) do @call "%%i\VC\Auxiliary\Build\vcvars32.bat" >nul
cl /nologo /Od /GS- /W1 /D_CRT_SECURE_NO_WARNINGS /Fe:%TEMP%\cave_test.exe /Fo:%TEMP%\cave_test.obj "%~dp0cave_test.c" /link /BASE:0x20000000 /FIXED /DYNAMICBASE:NO /NXCOMPAT:NO
%TEMP%\cave_test.exe %1 %2 %3
