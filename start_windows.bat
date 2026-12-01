@echo off
setlocal
cd /d "%~dp0"

where py >nul 2>nul
if errorlevel 1 goto try_python
py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3,10) else 1)" >nul 2>nul
if errorlevel 1 goto try_python
set "CLOUDPILOT_PYTHON=py -3"
goto run_app

:try_python
where python >nul 2>nul
if errorlevel 1 goto missing_python
python -c "import sys; raise SystemExit(0 if sys.version_info >= (3,10) else 1)" >nul 2>nul
if errorlevel 1 goto missing_python
set "CLOUDPILOT_PYTHON=python"

:run_app
%CLOUDPILOT_PYTHON% agent.py
if errorlevel 1 echo CloudPilot stopped with an error. Read the message above.
pause
exit /b

:missing_python
echo Python 3.10 or later is required.
echo Install Python from https://www.python.org/downloads/windows/
echo Then double-click this file again.
pause
exit /b 1
