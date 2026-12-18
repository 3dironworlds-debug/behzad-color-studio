@echo off
setlocal EnableExtensions
cd /d "%~dp0"
echo ===============================================
echo  BEHZAD COLOR STUDIO - ENGINE START 0.17.11.1
echo ===============================================
call "BUILD_WINDOWS.bat"
if errorlevel 1 (
  echo.
  echo Build did not complete. You can still use RUN_EDITOR.bat.
  echo See: "%cd%\build\windows_build.log"
  pause
  exit /b 1
)
if not exist "dist\latest_release.txt" goto :missing
set "LATEST_DIR="
set /p "LATEST_DIR="<"dist\latest_release.txt"
if not exist "dist\%LATEST_DIR%\BehzadColorStudio.exe" goto :missing
echo Launching BEHZAD COLOR STUDIO editor...
start "Behzad Color Studio" "%cd%\dist\%LATEST_DIR%\BehzadColorStudio.exe"
exit /b 0
:missing
echo ERROR: Compiled editor EXE not found. Try RUN_EDITOR.bat.
pause
exit /b 2
