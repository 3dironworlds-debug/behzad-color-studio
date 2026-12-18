@echo off
setlocal
cd /d "%~dp0"
echo BEHZAD COLOR STUDIO - Compare Windows FPS reports
if not exist ".venv\Scripts\python.exe" (
  echo Python virtual environment missing. First run START_HERE.bat.
  pause
  exit /b 1
)
set /p BEFORE=First FPS JSON path: 
set /p AFTER=Second FPS JSON path: 
".venv\Scripts\python.exe" tools\compare_fps.py "%BEFORE:"=%" "%AFTER:"=%"
pause
endlocal
