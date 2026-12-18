@echo off
setlocal
set "BCT_LANGUAGE=fa"
call "%~dp0RUN_3D_EDITOR.bat" %*
exit /b %errorlevel%
