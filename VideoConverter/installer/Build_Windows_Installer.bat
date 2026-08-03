@echo off
setlocal
cd /d "%~dp0"
title Build GPU Video Converter Installer

echo Checking for the Inno Setup compiler...
set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist "%ISCC%" goto :build
set "ISCC=%LocalAppData%\Programs\Inno Setup 6\ISCC.exe"
if exist "%ISCC%" goto :build

where winget.exe >nul 2>nul
if errorlevel 1 goto :no_winget

echo Inno Setup is not installed. Installing it with winget...
winget install --id JRSoftware.InnoSetup --exact --source winget --silent --accept-package-agreements --accept-source-agreements
if errorlevel 1 goto :install_failed

set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist "%ISCC%" goto :build
set "ISCC=%LocalAppData%\Programs\Inno Setup 6\ISCC.exe"
if exist "%ISCC%" goto :build
goto :install_failed

:build
if not exist Output mkdir Output
echo Building the Windows setup executable...
"%ISCC%" "GPU_Video_Converter.iss"
if errorlevel 1 goto :build_failed

echo.
echo Installer created successfully:
echo %~dp0Output\GPU_Video_Converter_Setup_v10.exe
explorer.exe "%~dp0Output"
pause
exit /b 0

:no_winget
echo.
echo Windows Package Manager was not found.
echo Install Inno Setup 6 from https://jrsoftware.org/isdl.php and run this file again.
pause
exit /b 1

:install_failed
echo.
echo Inno Setup could not be installed automatically.
echo Install Inno Setup 6 manually, then run this file again.
pause
exit /b 1

:build_failed
echo.
echo The installer build failed. Review the compiler messages above.
pause
exit /b 1
