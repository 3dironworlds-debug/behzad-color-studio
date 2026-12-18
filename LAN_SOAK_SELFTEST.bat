@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" "tools\lan_soak.py" --rounds 3 --report "build\lan_soak_014.json"
) else (
    py -3.12 "tools\lan_soak.py" --rounds 3 --report "build\lan_soak_014.json"
)
if errorlevel 1 echo [ERROR] LAN loopback test failed.
pause
