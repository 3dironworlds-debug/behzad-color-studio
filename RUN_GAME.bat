@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0"
echo ==========================================
echo   BEHZAD COLOR TERRITORY - SOURCE GAME 0.17.11.1
echo ==========================================
rem Use current sources, NEVER an older installed EXE pointed to by dist.
if not exist ".venv\Scripts\python.exe" goto :missing
echo [BEHZAD] Checking GLB/PBR runtime dependencies...
".venv\Scripts\python.exe" "tools\runtime_preflight.py"
if errorlevel 1 (
  echo ERROR: Required character libraries cannot be loaded.
  echo Read: "build\runtime_dependencies.log"
  pause
  exit /b 12
)
".venv\Scripts\python.exe" "main.py" --game
set "RC=%errorlevel%"
if "%RC%"=="0" exit /b 0
echo.
echo Game returned error %RC%. See %%USERPROFILE%%\BehzadColorTerritory\last_error.log
pause
exit /b %RC%
:missing
echo Missing project virtual environment. Run START_HERE.bat first.
pause
exit /b 1
