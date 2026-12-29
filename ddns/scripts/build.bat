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
call .venv\Scripts\python.exe -m pip install -r requirements.txt -q
if errorlevel 1 (
  echo ERROR: pip install failed
  pause
  exit /b 1
)

echo [3/5] Vue frontend...
where npm >nul 2>nul
if errorlevel 1 (
  echo ERROR: npm not found. Install Node.js and add it to PATH.
  pause
  exit /b 1
)
pushd ui_vue
if not exist "node_modules" call npm install
if errorlevel 1 (
  popd
  echo ERROR: npm install failed
  pause
  exit /b 1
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
taskkill /F /IM DynamicDDNS.exe >nul 2>nul
call .venv\Scripts\python.exe -m PyInstaller DynamicDDNS.spec --noconfirm
if errorlevel 1 (
  echo ERROR: PyInstaller failed
  echo If you see Access Denied, close DynamicDDNS.exe and retry.
  pause
  exit /b 1
)

if exist "dist\DynamicDDNS.exe" (
  echo.
  echo Done: %cd%\dist\DynamicDDNS.exe
) else (
  echo Build failed: dist\DynamicDDNS.exe not found
  pause
  exit /b 1
)
pause
