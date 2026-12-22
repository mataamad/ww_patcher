@rem usage: run.bat <patched exe>
@for /f "usebackq delims=" %%i in (`"%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe" -latest -prerelease -property installationPath`) do @call "%%i\VC\Auxiliary\Build\vcvars32.bat" >nul
cl /nologo /Od /GS- /W1 /D_CRT_SECURE_NO_WARNINGS /Fe:%TEMP%\features_test.exe /Fo:%TEMP%\features_test.obj "%~dp0features_test.c" /link /BASE:0x20000000 /FIXED /DYNAMICBASE:NO /NXCOMPAT:NO
@if errorlevel 1 exit /b 1
%TEMP%\features_test.exe %1
