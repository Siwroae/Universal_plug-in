@echo off
setlocal
cd /d "%~dp0.."

set "APP_VERSION="
set /p "APP_VERSION="<"release\VERSION"
if not defined APP_VERSION (
  echo ERROR: release\VERSION is missing or empty.
  exit /b 1
)
echo Building Wallpaper Hub Trial %APP_VERSION%

rem PyInstaller itself runs from D: and cannot use the user temp folder.
rem The packaged exe unpacks to vh-unpack beside its working directory instead.
if not exist ".build-tmp" mkdir ".build-tmp"
set "TEMP=%CD%\.build-tmp"
set "TMP=%CD%\.build-tmp"

echo [1/5] Locate Python...
set "PYTHON="
where python >nul 2>nul && for /f "delims=" %%i in ('where python') do (
  set "PYTHON=%%i"
  goto :py_found
)
where py >nul 2>nul && (
  for /f "delims=" %%i in ('py -3 -c "import sys; print(sys.executable)"') do set "PYTHON=%%i"
)
:py_found
if not defined PYTHON (
  echo ERROR: Python not found. Install Python 3 and add it to PATH.
  pause
  exit /b 1
)
echo Using: %PYTHON%

echo.
echo [2/5] Create venv and install dependencies...
if /i "%~1"=="--force-deps" set "FORCE_DEPS=1"
if not exist ".venv\Scripts\python.exe" (
  echo   Creating venv...
  "%PYTHON%" -m venv .venv
  if errorlevel 1 (
    echo ERROR: failed to create venv
    pause
    exit /b 1
  )
)
set "PIP_DISABLE_PIP_VERSION_CHECK=1"

rem Skip pip when every dependency is already importable: the old unconditional
rem "pip install -r" contacted PyPI on every build, and with -q it looked hung.
rem To force a reinstall run: build.bat --force-deps   (or delete .venv)
if not defined FORCE_DEPS (
  call .venv\Scripts\python.exe -c "import importlib.util as u,sys;mods=['fastapi','uvicorn','httpx','socksio','webview','pydantic','PyInstaller','PIL'];sys.exit(1 if [m for m in mods if not u.find_spec(m)] else 0)" >nul 2>nul
  if not errorlevel 1 goto :deps_ready
)

echo   Installing dependencies (first run may take a few minutes)...
set "PIP_FLAGS=--disable-pip-version-check --no-input --prefer-binary --timeout 20 --retries 2"
call .venv\Scripts\python.exe -m pip install -r requirements.txt %PIP_FLAGS%
if errorlevel 1 (
  echo   Direct PyPI failed, retrying with Tsinghua mirror...
  call .venv\Scripts\python.exe -m pip install -r requirements.txt %PIP_FLAGS% -i https://pypi.tuna.tsinghua.edu.cn/simple
  if errorlevel 1 (
    echo ERROR: pip install failed
    echo HINT: if a proxy is configured, try "set HTTP_PROXY=" then rerun,
    echo       or set PIP_INDEX_URL to a reachable mirror.
    pause
    exit /b 1
  )
)

:deps_ready
echo   Dependencies OK.

echo.
echo [3/5] Build Vue frontend...
where npm >nul 2>nul
if errorlevel 1 (
  echo ERROR: npm not found. Install Node.js and add it to PATH.
  pause
  exit /b 1
)
pushd ui_vue
if not exist "node_modules" (
  echo First-time npm install, please wait...
  call npm install
  if errorlevel 1 (
    popd
    echo ERROR: npm install failed
    pause
    exit /b 1
  )
)
call npm run build
if errorlevel 1 (
  popd
  echo ERROR: frontend build failed
  pause
  exit /b 1
)
popd
if not exist "ui_vue\dist\index.html" (
  echo ERROR: ui_vue\dist\index.html missing after build
  pause
  exit /b 1
)

echo.
echo [4/5] Generate icon...
call .venv\Scripts\python.exe scripts\generate_icon.py
if errorlevel 1 (
  echo ERROR: icon generation failed
  pause
  exit /b 1
)
if not exist "resources\app.ico" (
  echo ERROR: resources\app.ico missing
  pause
  exit /b 1
)

echo.
echo [5/5] PyInstaller...
rem Do not terminate installed copies or recursively delete old distribution folders.
call .venv\Scripts\python.exe -m PyInstaller WallpaperHub.spec --noconfirm
if errorlevel 1 goto :py_fail
if not exist "dist\WallpaperHub.exe" goto :missing

echo.
echo ----------------------------------------
echo Build OK (onefile, unsigned): %APP_VERSION%
echo "%cd%\dist\WallpaperHub.exe"
echo For the trial installer see docs\windows-release.md and scripts\release.ps1.
echo ----------------------------------------
pause
exit /b 0

:py_fail
echo ERROR: PyInstaller failed
echo If Access Denied, close WallpaperHub.exe and retry.
pause
exit /b 1

:missing
echo ERROR: dist\WallpaperHub.exe not found
pause
exit /b 1
