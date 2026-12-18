@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0"
echo ==========================================
echo   BEHZAD COLOR STUDIO - SOURCE EDITOR 0.17.11.2
echo ==========================================
rem Deliberately prefer current source.  Older ZIPs launched a stale EXE from
rem dist/latest_release.txt after copy-over, hiding all newly installed changes.
if not exist ".venv\Scripts\python.exe" goto :setup
echo [BEHZAD] Checking GLB/PBR runtime dependencies...
".venv\Scripts\python.exe" "tools\runtime_preflight.py"
if errorlevel 1 (
  echo ERROR: Required character libraries cannot be loaded.
  echo Read: "build\runtime_dependencies.log"
  pause
  exit /b 12
)
".venv\Scripts\python.exe" "main.py"
set "RC=%errorlevel%"
if "%RC%"=="0" exit /b 0
echo.
echo Editor returned error %RC%. See %%USERPROFILE%%\BehzadColorStudio\editor_error.log
pause
exit /b %RC%
:setup
call "RUN_SOURCE.bat"
exit /b %errorlevel%
