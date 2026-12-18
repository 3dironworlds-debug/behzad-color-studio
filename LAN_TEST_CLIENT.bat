@echo off
setlocal
cd /d "%~dp0"
echo BEHZAD COLOR TERRITORY - LAN reachability test (GUEST)
echo Host and guest must connect to the same router.
set /p HOST_IP=Host local IPv4: 
if not exist ".venv\Scripts\python.exe" (
 echo Run START_HERE.bat first to set up Python.
 pause
 exit /b 1
)
".venv\Scripts\python.exe" tools\lan_probe.py --connect "%HOST_IP%" --save "build\lan_probe_guest.json"
pause
endlocal
