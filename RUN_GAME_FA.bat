@echo off
setlocal
set "BCT_LANGUAGE=fa"
call "%~dp0RUN_GAME.bat" %*
exit /b %errorlevel%
