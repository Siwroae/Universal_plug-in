@echo off
setlocal
cd /d "%~dp0"
call "%~dp0scripts\build.bat"
exit /b %ERRORLEVEL%
