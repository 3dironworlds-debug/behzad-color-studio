@echo off
setlocal
cd /d "%~dp0"
echo BEHZAD COLOR TERRITORY - LAN match synchronization (LOCAL LOOPBACK)
if not exist ".venv\Scripts\python.exe" (
 echo Run START_HERE.bat to install Python dependencies.
 pause
 exit /b 1
)
".venv\Scripts\python.exe" tools\lan_gameplay_check.py --selftest --report "build\lan_gameplay_selftest.json"
set "RESULT=%errorlevel%"
echo Result code: %RESULT%
pause
exit /b %RESULT%
