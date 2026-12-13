@echo off
title Thesis Pomodoro - Easy Installer
cd /d "%~dp0"

where py >nul 2>&1
if %errorlevel%==0 (
    py -3 "%~dp0install_app.py"
    goto :done
)

where python >nul 2>&1
if %errorlevel%==0 (
    python "%~dp0install_app.py"
    goto :done
)

echo [ERROR] Python 3 was not found in PATH.
echo Install Python 3 from https://www.python.org/downloads/ and check "Add Python to PATH".

:done
echo.
pause
