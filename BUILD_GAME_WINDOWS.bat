@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0"
if "%~1"=="" (
  echo ERROR: Use the Build Game dialog inside Behzad Color Studio.
  echo This script requires a JSON export request created by that dialog.
  exit /b 2
)
call "%~dp0BUILD_WINDOWS.bat" --export-game-config "%~1"
exit /b %errorlevel%
