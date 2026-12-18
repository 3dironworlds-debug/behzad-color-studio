@echo off
setlocal
set "BCT_LANGUAGE=en"
call "%~dp0RUN_EDITOR.bat" %*
exit /b %errorlevel%
