@echo off
rem Chinese-named launcher kept for consistency with the other tools in this repo.
rem All logic lives in pack.bat (ASCII content, safe for any console code page).
call "%~dp0pack.bat" %*
exit /b %ERRORLEVEL%
