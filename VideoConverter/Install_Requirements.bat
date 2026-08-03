@echo off
setlocal
cd /d "%~dp0"
title GPU Video Converter - Setup

echo ============================================================
echo GPU Video Converter - Automatic Setup
echo ============================================================
echo.

powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup.ps1"
set "RESULT=%ERRORLEVEL%"

echo.
if "%RESULT%"=="0" (
    echo Setup completed successfully.
    echo You can now use Start_VideoConverter.bat.
) else (
    echo Setup did not complete. Review the messages above and setup.log.
)
echo.
pause
exit /b %RESULT%
