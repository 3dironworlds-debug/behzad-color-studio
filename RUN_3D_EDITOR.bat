@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0"
if not exist "projects" mkdir "projects"
if not exist "projects\scene3d_demo.json" copy /Y "levels\studio_demo.json" "projects\scene3d_demo.json" >nul
if not exist ".venv\Scripts\python.exe" (
  echo Python environment not installed. Run START_HERE.bat first.
  pause
  exit /b 1
)
echo [BEHZAD] Checking GLB/PBR runtime dependencies...
".venv\Scripts\python.exe" "tools\runtime_preflight.py"
if errorlevel 1 (
  echo ERROR: Required character libraries cannot be loaded.
  echo Read: "build\runtime_dependencies.log"
  pause
  exit /b 12
)
".venv\Scripts\python.exe" "main.py" --scene3d --level "projects\scene3d_demo.json"
if errorlevel 1 (
  echo 3D editor failed. Check the console traceback and files.
  pause
  exit /b 1
)
