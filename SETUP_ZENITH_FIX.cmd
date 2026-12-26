@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  py -3.11 -m venv .venv
  if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" -m pip install torch==2.8.0 --index-url https://download.pytorch.org/whl/cu128
if errorlevel 1 goto failed
".venv\Scripts\python.exe" restore_catalogue_db.py
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -m pip install -r requirements-navigation.txt
if errorlevel 1 goto failed
echo Setup complete. Open START_ZENITH_FIX.cmd.
pause
exit /b 0
:failed
echo Setup failed. Read the error above. Existing files were kept.
pause
exit /b 1
