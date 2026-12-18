@echo off
setlocal
set "BCT_REMEMBER_LANGUAGE=1"
set "BCT_LANGUAGE=en"
call "%~dp0RUN_EDITOR.bat" %*
exit /b %errorlevel%
