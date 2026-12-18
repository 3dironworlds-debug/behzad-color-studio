@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0"
rem Force safe UTF-8 output even when Windows uses a legacy console code page.
set "PYTHONIOENCODING=utf-8:backslashreplace"
set "PYTHONUTF8=1"
echo ===========================================
echo   BEHZAD COLOR STUDIO - BUILDER 0.17.11.2
echo ===========================================
rem Keep the probe outside IF parenthesized blocks.  The previous escaped operator inside
rem a Python -c string was treated inconsistently by CMD on Windows.
rem Select a REAL 64-bit CPython 3.12, including an already working .venv.
call :detect_python
if errorlevel 1 goto :missing_python
echo [BEHZAD] Python detected: %PYTHON_EXE% %PYTHON_ARGS%
"%PYTHON_EXE%" %PYTHON_ARGS% "tools\windows_builder.py" %*
set "RC=%errorlevel%"
if "%RC%"=="0" exit /b 0
echo.
echo ERROR: Builder returned exit code %RC%.
if "%~1"=="--export-game-config" (
  echo Read: "%cd%\build\game_export.log"
) else (
  echo Read: "%cd%\build\windows_build.log"
)
exit /b %RC%

:detect_python
set "PYTHON_EXE="
set "PYTHON_ARGS="
rem This command contains no angle brackets, caret escapes or shell pipes.
set "BEHZAD_PY_PROBE=import sys,struct; sys.exit(not (sys.version_info[:2] == (3,12) and struct.calcsize('P') == 8))"

rem First reuse an installed environment from a successful previous run.
if not exist "%~dp0.venv\Scripts\python.exe" goto :try_launcher
"%~dp0.venv\Scripts\python.exe" -c "%BEHZAD_PY_PROBE%" >nul 2>&1
if errorlevel 1 goto :try_launcher
set "PYTHON_EXE=%~dp0.venv\Scripts\python.exe"
exit /b 0

:try_launcher
py -3.12 -c "%BEHZAD_PY_PROBE%" >nul 2>&1
if errorlevel 1 goto :try_python
set "PYTHON_EXE=py"
set "PYTHON_ARGS=-3.12"
exit /b 0

:try_python
python -c "%BEHZAD_PY_PROBE%" >nul 2>&1
if errorlevel 1 goto :try_python312
set "PYTHON_EXE=python"
exit /b 0

:try_python312
python3.12 -c "%BEHZAD_PY_PROBE%" >nul 2>&1
if errorlevel 1 goto :try_localappdata
set "PYTHON_EXE=python3.12"
exit /b 0

:try_localappdata
if not exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" goto :try_programfiles
"%LOCALAPPDATA%\Programs\Python\Python312\python.exe" -c "%BEHZAD_PY_PROBE%" >nul 2>&1
if errorlevel 1 goto :try_programfiles
set "PYTHON_EXE=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
exit /b 0

:try_programfiles
if not exist "%ProgramFiles%\Python312\python.exe" goto :not_found
"%ProgramFiles%\Python312\python.exe" -c "%BEHZAD_PY_PROBE%" >nul 2>&1
if errorlevel 1 goto :not_found
set "PYTHON_EXE=%ProgramFiles%\Python312\python.exe"
exit /b 0

:not_found
exit /b 1

:missing_python
echo.
echo ERROR: Could not locate a working Python 3.12 x64 interpreter.
echo Checked: project .venv, py -3.12, python, python3.12, and standard Windows paths.
echo Previous build logs proved that Python 3.12 was installed on this PC.
echo If the interpreter moved, check it with: py -0p
echo Do not reinstall Python solely because of this message.
exit /b 10
