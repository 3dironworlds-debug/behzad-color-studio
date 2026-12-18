@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" "tools\verify_models.py" --live
) else (
    py -3.12 "tools\verify_models.py" --live
)
if errorlevel 1 echo [ERROR] Model verification failed.
pause
