@echo off
setlocal
cd /d "%~dp0"
py -3 --version >nul 2>nul
if errorlevel 1 (
  echo Python 3 is required. Install it from https://www.python.org/downloads/windows/
  echo During setup, enable the option to add Python to PATH.
  pause
  exit /b 1
)
py -3 agent.py
pause
