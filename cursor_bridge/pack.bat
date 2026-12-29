@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

rem =====================================================================
rem  Cursor Bridge one-click packaging
rem
rem  Usage (double-click = no args, same as "portable"):
rem    pack.bat            -> dist\CursorBridge-<version>-portable.exe
rem                           + dist\CursorBridge-<version>-win-x64.zip (fallback)
rem    pack.bat zip        -> dist\win-unpacked\ + dist\CursorBridge-<version>-win-x64.zip
rem    pack.bat nsis       -> dist\CursorBridge-Setup-<version>.exe (installer)
rem    pack.bat dir        -> dist\win-unpacked\ only (fast, for debugging)
rem    pack.bat smoke      -> package, then run the UI smoke test (mock mode)
rem    pack.bat check      -> environment self-check only, no build
rem
rem  Notes:
rem   - First packaging downloads NSIS / winCodeSign helpers from GitHub.
rem   - Output is unsigned; Windows SmartScreen warns on first run.
rem   - If the portable exe reports "Error writing temporary file" on another
rem     PC, hand out the zip (or the installer) instead; see docs\packaging.md.
rem =====================================================================

set "MODE=portable"
set "RUN_SMOKE=0"

:parse
if "%~1"=="" goto preflight
if /i "%~1"=="portable" set "MODE=portable"
if /i "%~1"=="zip"      set "MODE=zip"
if /i "%~1"=="nsis"     set "MODE=nsis"
if /i "%~1"=="dir"      set "MODE=dir"
if /i "%~1"=="smoke"    set "RUN_SMOKE=1"
if /i "%~1"=="check"    goto check
shift
goto parse

:preflight
set "ELECTRON_RUN_AS_NODE="

echo ============================================================
echo   Cursor Bridge packaging  [mode: %MODE%]
echo   dir: %CD%
echo ============================================================

where node >nul 2>nul
if errorlevel 1 (
  echo [x] Node.js not found. Install Node.js 22.13+ and retry.
  goto fail
)
where npm.cmd >nul 2>nul
if errorlevel 1 (
  echo [x] npm.cmd not found. Check your Node.js installation.
  goto fail
)
if not exist "package.json" (
  echo [x] package.json not found. Run this script from cursor_bridge\.
  goto fail
)

set "APP_VERSION="
for /f "delims=" %%V in ('node -p "require('./package.json').version"') do set "APP_VERSION=%%V"
echo [i] Node: & node -v
echo [i] App version: v%APP_VERSION%

if not exist "node_modules\electron\path.txt" (
  echo [*] Dependencies missing, installing now. This may take a few minutes...
  call npm.cmd install --no-audit --no-fund
  if errorlevel 1 goto fail
) else (
  echo [i] Dependencies ready, skipping install.
)

if exist "dist" (
  echo [*] Removing old dist\ ...
  rmdir /s /q "dist" 2>nul
)

echo [*] Building and packaging ...
if /i "%MODE%"=="zip" (
  echo [*] zip mode: build win-unpacked, then archive it...
  call npm.cmd run package:dir
  if errorlevel 1 goto package_failed
) else if /i "%MODE%"=="nsis" (
  echo [*] nsis mode: build the installer...
  call npm.cmd run package:nsis
  if errorlevel 1 goto package_failed
) else if /i "%MODE%"=="dir" (
  call npm.cmd run package:dir
  if errorlevel 1 goto package_failed
) else (
  call npm.cmd run package
  if errorlevel 1 goto package_failed
)

if /i "%MODE%"=="dir" (
  if not exist "dist\win-unpacked\CursorBridge.exe" (
    echo [x] dist\win-unpacked\CursorBridge.exe was not produced.
    goto fail
  )
  echo.
  echo [ok] Output: dist\win-unpacked\CursorBridge.exe
  goto after_product
)

if /i "%MODE%"=="zip" goto make_zip
if /i "%MODE%"=="nsis" goto show_nsis

rem ---- portable (default) ----
set "EXE="
for /f "delims=" %%F in ('dir /b /o-d "dist\CursorBridge-*-portable.exe" 2^>nul') do (
  if not defined EXE set "EXE=dist\%%F"
)
if not defined EXE (
  echo [x] dist\CursorBridge-*-portable.exe was not produced.
  goto fail
)
echo.
echo [ok] Output: %EXE%
call :hash "%EXE%"

rem Fallback artifact: a plain zip of win-unpacked. Failure here must never
rem hide the portable exe that was just produced.
echo.
echo [*] Building the no-self-extraction fallback zip ...
call npm.cmd run package:zip
if errorlevel 1 (
  echo [!] zip fallback failed ^(portable exe is still usable^). See docs\packaging.md.
) else (
  if exist "dist\CursorBridge-%APP_VERSION%-win-x64.zip" (
    for %%F in ("dist\CursorBridge-%APP_VERSION%-win-x64.zip") do (
      echo [ok] Output: %%~fF
      call :hash "%%~fF"
    )
  ) else (
    echo [!] zip was not produced ^(portable exe is still usable^).
  )
)
goto after_product

rem ---- zip mode ----
:make_zip
if not exist "dist\win-unpacked\CursorBridge.exe" (
  echo [x] dist\win-unpacked\CursorBridge.exe was not produced.
  goto fail
)
echo [*] Archiving dist\win-unpacked into a zip ...
call npm.cmd run package:zip
if errorlevel 1 goto fail
echo.
if exist "dist\CursorBridge-%APP_VERSION%-win-x64.zip" (
  echo [ok] Output: dist\CursorBridge-%APP_VERSION%-win-x64.zip
  call :hash "dist\CursorBridge-%APP_VERSION%-win-x64.zip"
) else (
  echo [x] zip was not produced.
  goto fail
)
goto after_product

rem ---- nsis mode ----
:show_nsis
if not exist "dist\CursorBridge-Setup-%APP_VERSION%.exe" (
  echo [x] dist\CursorBridge-Setup-%APP_VERSION%.exe was not produced.
  goto fail
)
echo.
echo [ok] Output: dist\CursorBridge-Setup-%APP_VERSION%.exe
call :hash "dist\CursorBridge-Setup-%APP_VERSION%.exe"
goto after_product

:after_product
if "%RUN_SMOKE%"=="1" (
  echo.
  echo [*] UI smoke test, mock mode, real Cursor key not required...
  set "CURSOR_BRIDGE_MOCK=1"
  set "CURSOR_BRIDGE_SMOKE=1"
  set "CURSOR_BRIDGE_SMOKE_OUT=%CD%\..\.tmp_run\ui-smoke"
  call npm.cmd start
  if errorlevel 1 (
    echo [x] Smoke failed. See !CURSOR_BRIDGE_SMOKE_OUT!\smoke-result.json
    goto fail
  )
  echo [ok] Smoke passed: !CURSOR_BRIDGE_SMOKE_OUT!\ui.png
)

echo.
echo ============================================================
echo   Done. Start with the exe you just built:
echo     dist\CursorBridge-^<version^>-portable.exe   (first start ~35s: it unpacks first)
echo     or extract dist\CursorBridge-^<version^>-win-x64.zip and run CursorBridge.exe
echo.
echo   IMPORTANT: copy or extract the artifact OUTSIDE this workspace before running it.
echo   The DSH sandbox adds a deny ACL to this folder and Chromium aborts with 0x80000003
echo   (no window). C:\ or %%USERPROFILE%% works. See docs\packaging.md section 2.4.
echo   Troubleshooting and artifact list: docs\packaging.md
echo ============================================================
pause
exit /b 0

:check
echo [check] Node:
node -v
echo [check] npm:
call npm.cmd -v
echo [check] Will run: npm run package (package:nsis / package:dir+package:zip in those modes)
echo [check] node_modules: %CD%\node_modules
if exist "node_modules\electron\path.txt" (echo [check] electron: ready) else (echo [check] electron: missing, will install before packaging)
exit /b 0

:hash
set "HASHFILE=%~1"
if not exist "%HASHFILE%" exit /b 0
for %%A in ("%HASHFILE%") do (
  echo      Size: %%~zA bytes
  echo      Path: %%~fA
)
for /f "delims=" %%H in ('certutil -hashfile "%HASHFILE%" SHA256 ^| findstr /r /c:"^[0-9a-fA-F][0-9a-fA-F]*$"') do (
  echo      SHA256: %%H
  goto :eof
)
exit /b 0

:package_failed
echo.
echo [x] Packaging failed. Common causes:
echo     1. Cursor Bridge is still running and locks files in dist\.
echo     2. No network: electron-builder cannot download NSIS helpers.
echo     3. Antivirus quarantined a build helper.
echo     Tip: pack.bat zip needs no NSIS and is the most reliable route.
goto fail

:fail
echo.
echo [x] Aborted (errorlevel %ERRORLEVEL%)
pause
exit /b %ERRORLEVEL%
