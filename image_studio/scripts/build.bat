@echo off
setlocal
cd /d "%~dp0.."

echo [1/6] Locate Python...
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
echo [2/6] Create venv and install dependencies...
if not exist ".venv\Scripts\python.exe" (
  "%PYTHON%" -m venv .venv
  if errorlevel 1 (
    echo ERROR: failed to create venv
    pause
    exit /b 1
  )
)
call .venv\Scripts\python.exe -m pip install -U pip -q
call .venv\Scripts\python.exe -m pip install -r requirements.txt -q
if errorlevel 1 (
  echo ERROR: pip install failed
  pause
  exit /b 1
)

echo.
echo [3/6] Check optional ONNX models...
if not exist "models\upscale\realesrgan-x4plus.onnx" (
  echo WARNING: AI models are not bundled. Use the app model prompt or run scripts\download_models.py before AI tasks.
)

echo.
echo [4/6] Build Vue frontend...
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
echo [5/6] Generate icon...
call .venv\Scripts\python.exe scripts\generate_icon.py
if errorlevel 1 (
  echo ERROR: icon generation failed
  pause
  exit /b 1
)

echo.
echo [6/6] PyInstaller...
taskkill /F /IM ImageStudio.exe >nul 2>nul
call .venv\Scripts\python.exe -m PyInstaller ImageStudio.spec --noconfirm
if errorlevel 1 (
  echo ERROR: PyInstaller failed
  echo If Access Denied, close ImageStudio.exe and retry.
  pause
  exit /b 1
)

echo.
if exist "dist\ImageStudio.exe" (
  echo ----------------------------------------
  echo Build OK:
  echo %cd%\dist\ImageStudio.exe
  echo ----------------------------------------
) else (
  echo ERROR: dist\ImageStudio.exe not found
  pause
  exit /b 1
)
pause
exit /b 0
