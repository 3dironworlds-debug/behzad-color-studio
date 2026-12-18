@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0"
if not exist "dist\latest_release.txt" (
  echo No tested EXE yet. Run START_HERE.bat to build version 0.17.11.1.
  pause
  exit /b 1
)
set /p "RELEASE=" < "dist\latest_release.txt"
echo(%RELEASE%|findstr /B /C:"BehzadColorStudio_0_16_5_" >nul
if errorlevel 1 (
  echo The last EXE is not version 0.17.11.1. Build a new one with START_HERE.bat.
  pause
  exit /b 1
)
if not exist "dist\%RELEASE%\BehzadColorStudio.exe" (
  echo The latest release EXE is absent; rebuild with START_HERE.bat.
  pause
  exit /b 1
)
echo Launching tested release: %RELEASE%
start "" "dist\%RELEASE%\BehzadColorStudio.exe"
