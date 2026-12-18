@echo off
setlocal
set "BCT_LANGUAGE=en"
call "%~dp0RUN_CHARACTER_PREVIEW.bat" %*
exit /b %errorlevel%
