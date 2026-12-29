@echo off
cd /d "D:\work\Universal_plug-in\cursor_bridge\dist\CursorBridge-0.1.0-win-x64"

echo ============================================
echo   Cursor Bridge startup diagnostic
echo   (close any other CursorBridge.exe first)
echo ============================================
taskkill /f /im CursorBridge.exe >nul 2>&1
timeout /t 1 >nul

echo.
echo [1] plain launch
start /wait "" CursorBridge.exe
echo     exit=%ERRORLEVEL%
timeout /t 2 >nul

echo.
echo [2] launch with --disable-gpu
start /wait "" CursorBridge.exe --disable-gpu
echo     exit=%ERRORLEVEL%
timeout /t 2 >nul

echo.
echo [3] processes still alive
tasklist /fi "imagename eq CursorBridge.exe"

echo.
echo [4] userData dir
if exist "%APPDATA%\CursorBridge" (dir /s /b "%APPDATA%\CursorBridge") else (echo     none)

echo.
echo [5] logs
if exist "%APPDATA%\CursorBridge\logs\cursor-bridge.log" (type "%APPDATA%\CursorBridge\logs\cursor-bridge.log") else (echo     none)

echo.
echo ============================================
echo   Screenshot this window and send it back.
echo ============================================
pause
