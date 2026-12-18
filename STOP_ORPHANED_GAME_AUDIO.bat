@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0"
echo Behzad Color Territory - Stop orphaned GAME processes from this project only.
echo Other programs and the Behzad Color Studio editor are not targeted.
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\stop_orphaned_game_audio.ps1"
set "RC=%errorlevel%"
echo.
if not "%RC%"=="0" echo Failed to scan or stop the game. See PowerShell error above.
pause
exit /b %RC%
