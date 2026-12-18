@echo off
setlocal
cd /d "%~dp0"
echo BEHZAD COLOR TERRITORY - TEST HOST REAL GAME PROTOCOL
if not exist ".venv\Scripts\python.exe" (
 echo Run START_HERE.bat first.
 pause
 exit /b 1
)
".venv\Scripts\python.exe" tools\lan_gameplay_check.py --host --report "build\lan_gameplay_host.json"
set "RESULT=%errorlevel%"
pause
exit /b %RESULT%
