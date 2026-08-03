@echo off
setlocal
cd /d "%~dp0"
title GPU Video Converter

set "VENV_PYTHON=%~dp0.venv\Scripts\python.exe"

rem Run the automatic setup when the app environment or tool map is missing.
if not exist "%VENV_PYTHON%" goto :setup
if not exist "%~dp0tool_paths.json" goto :setup
goto :launch

:setup
echo Required components are missing or setup has not been completed.
echo Starting the automatic installer...
echo.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup.ps1"
if errorlevel 1 (
    echo.
    echo Setup failed. Review setup.log for details.
    pause
    exit /b 1
)

:launch
"%VENV_PYTHON%" "%~dp0main.py"
if errorlevel 1 (
    echo.
    echo The application closed with an error.
    echo Review the logs folder and setup.log for details.
    pause
)
