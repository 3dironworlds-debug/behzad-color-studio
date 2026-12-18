@echo off
setlocal
set "BCT_LANGUAGE=en"
call "%~dp0RUN_GAME.bat" %*
exit /b %errorlevel%
