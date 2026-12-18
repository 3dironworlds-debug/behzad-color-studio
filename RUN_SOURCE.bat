@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0"
echo ===========================================
echo   BEHZAD COLOR STUDIO - RUN EDITOR SOURCE 0.17.11.2
echo ===========================================
rem Use exactly the same Python detection as the EXE builder.
call "BUILD_WINDOWS.bat" --source-only
set "RC=%errorlevel%"
if "%RC%"=="0" exit /b 0
echo.
echo Editor source run failed. See messages above and build\windows_build.log if created.
pause
exit /b %RC%
