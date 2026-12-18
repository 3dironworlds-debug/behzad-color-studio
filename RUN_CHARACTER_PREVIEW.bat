@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Run START_HERE.bat once to create the project environment.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" "tools\runtime_preflight.py"
if errorlevel 1 (pause & exit /b 1)
".venv\Scripts\python.exe" "tools\character_turntable.py"
if errorlevel 1 pause
