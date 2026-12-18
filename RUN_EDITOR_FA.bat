@echo off
setlocal
set "BCT_LANGUAGE=fa"
call "%~dp0RUN_EDITOR.bat" %*
exit /b %errorlevel%
