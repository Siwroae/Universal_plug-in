@echo off
setlocal EnableExtensions
cd /d "%~dp0.."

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

echo [2/5] venv + dependencies...
if not exist ".venv\Scripts\python.exe" (
  "%PYTHON%" -m venv .venv
  if errorlevel 1 (
    echo ERROR: failed to create venv
    pause
    exit /b 1
  )
)
echo Checking pywebview / Pillow / PyInstaller...
call .venv\Scripts\python.exe -c "import webview,PIL,PyInstaller,yt_dlp,imageio_ffmpeg" >nul 2>nul
if errorlevel 1 (
  echo Packages missing. Installing requirements.txt ...
  echo This step uses the network. A quiet window here means pip is still downloading.
  call .venv\Scripts\python.exe -m pip install -r requirements.txt --disable-pip-version-check --timeout 30 --retries 2
  if errorlevel 1 (
    echo ERROR: pip install failed
    pause
    exit /b 1
  )
) else (
  echo Python packages already installed. Skip pip.
)

echo [3/5] Vue frontend...
where npm >nul 2>nul
if errorlevel 1 (
  echo ERROR: npm not found. Install Node.js and add it to PATH.
  pause
  exit /b 1
)
if not exist "node_modules" call npm install
if errorlevel 1 (
  echo ERROR: npm install failed
  pause
  exit /b 1
)
if not exist ".tmp_esbuild" mkdir ".tmp_esbuild"
set "TEMP=%CD%\.tmp_esbuild"
set "TMP=%CD%\.tmp_esbuild"
echo Using TEMP=%TEMP%
call npm run build
if errorlevel 1 (
  echo vite build failed. Retry without esbuild minify...
  call npx --no-install vite build --minify false --target esnext
  if errorlevel 1 (
    echo ERROR: frontend build failed
    pause
    exit /b 1
  )
)
if not exist "web\index.html" (
  echo ERROR: web\index.html missing after build
  pause
  exit /b 1
)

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

echo [5/5] PyInstaller...
taskkill /F /IM DevToolbox.exe >nul 2>nul
call .venv\Scripts\python.exe -m PyInstaller DevToolbox.spec --noconfirm
if errorlevel 1 (
  echo ERROR: PyInstaller failed
  echo If you see Access Denied, close DevToolbox.exe and retry.
  pause
  exit /b 1
)

if exist "dist\DevToolbox.exe" (
  echo.
  echo Done: %cd%\dist\DevToolbox.exe
  echo Copy only this exe. Double-click it so it can unpack beside itself.
) else (
  echo Build failed: dist\DevToolbox.exe not found
  pause
  exit /b 1
)
pause
