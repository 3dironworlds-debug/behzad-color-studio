@echo off
setlocal
cd /d "%~dp0"
echo BEHZAD COLOR TERRITORY - LAN reachability test (HOST)
if not exist ".venv\Scripts\python.exe" (
 echo Run START_HERE.bat first to set up Python.
 pause
 exit /b 1
)
".venv\Scripts\python.exe" tools\lan_probe.py --listen
pause
endlocal
