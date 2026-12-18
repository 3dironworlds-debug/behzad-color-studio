@echo off
setlocal
cd /d "%~dp0"
echo BEHZAD COLOR TERRITORY - TEST GUEST REAL GAME PROTOCOL
set /p HOST_IP=Host local IPv4 address: 
if not exist ".venv\Scripts\python.exe" (
 echo Run START_HERE.bat first.
 pause
 exit /b 1
)
".venv\Scripts\python.exe" tools\lan_gameplay_check.py --connect "%HOST_IP%" --report "build\lan_gameplay_guest.json"
set "RESULT=%errorlevel%"
pause
exit /b %RESULT%
