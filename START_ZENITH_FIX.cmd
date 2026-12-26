@echo off
setlocal
cd /d "%~dp0"
set "ZENITH_PYTHON=%~dp0.venv\Scripts\pythonw.exe"
if not exist "%ZENITH_PYTHON%" set "ZENITH_PYTHON=%~dp0..\zenith-fix\.venv\Scripts\pythonw.exe"
if not exist "%ZENITH_PYTHON%" (
  echo Python environment is missing. Run SETUP_ZENITH_FIX.cmd first.
  pause
  exit /b 1
)
start "" "%ZENITH_PYTHON%" "%~dp0launch_navigation.py"
