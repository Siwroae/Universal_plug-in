@echo off
setlocal enabledelayedexpansion

cd /d "%~dp0"

echo.
echo ============================================================
echo   LoRA Training Tool - Environment Setup
echo ============================================================
echo.

set "PYTHON_EMBED_ZIP=tools\python-3.12.9-embed-amd64.zip"
set "PYTHON_DIR=tools\python"
set "PYTHON_EXE=%PYTHON_DIR%\python.exe"
set "VC_REDIST=tools\VC_redist.x64.exe"
set "GET_PIP=tools\get-pip.py"

:: ============================================================
:: Step 1: Check VC++ Runtime
:: ============================================================
echo [1/4] Checking VC++ Runtime ...

set "VCRUNTIME=%SystemRoot%\System32\vcruntime140.dll"

if exist "%VCRUNTIME%" (
    echo   [OK] VC++ Runtime found
) else (
    echo   [WARN] VC++ Runtime vcruntime140.dll not found
    echo.
    if exist "%VC_REDIST%" (
        echo   Installing VC++ Runtime silently ...
        start /wait "" "%VC_REDIST%" /install /quiet /norestart
        if exist "%VCRUNTIME%" (
            echo   [OK] VC++ Runtime installed, please re-run setup.bat
        ) else (
            echo   [ERROR] Auto-install failed
            echo   Please manually run: %CD%\%VC_REDIST%
        )
    ) else (
        echo   VC++ Runtime is required to run Python
        echo   Download: https://aka.ms/vs/17/release/vc_redist.x64.exe
        echo   Place the file in tools\ directory, then re-run
    )
    pause
    exit /b 1
)

:: ============================================================
:: Step 2: Extract Portable Python
:: ============================================================
echo.
echo [2/4] Preparing Portable Python ...

if exist "%PYTHON_EXE%" (
    echo   [OK] Portable Python already exists, skip extract
    goto :config_python
)

if exist "%PYTHON_EMBED_ZIP%" (
    echo   Extracting to %PYTHON_DIR% ...
    powershell -Command "Expand-Archive -Path '%PYTHON_EMBED_ZIP%' -DestinationPath '%PYTHON_DIR%' -Force" >nul 2>&1
    if exist "%PYTHON_EXE%" (
        echo   [OK] Extract completed
    ) else (
        echo   [ERROR] Extract failed, check %PYTHON_EMBED_ZIP%
        pause
        exit /b 1
    )
) else (
    echo   [ERROR] Portable Python zip not found
    echo   Expected: %CD%\%PYTHON_EMBED_ZIP%
    echo   Download: https://www.python.org/ftp/python/3.12.9/python-3.12.9-embed-amd64.zip
    pause
    exit /b 1
)

:: ============================================================
:: Step 3: Configure Python - enable pip
:: ============================================================
:config_python
echo.
echo [3/4] Configuring Python ...

:: Enable site-packages in _pth file
set "PTH_FILE=%PYTHON_DIR%\python312._pth"
if exist "%PTH_FILE%" (
    powershell -Command "(Get-Content '%PTH_FILE%') -replace '#\s*import site', 'import site' | Set-Content '%PTH_FILE%'" >nul 2>&1
    echo   [OK] site-packages enabled
)

:: Install pip if not present
"%PYTHON_EXE%" -m pip --version >nul 2>&1
if errorlevel 1 (
    echo   Installing pip ...
    if not exist "%GET_PIP%" (
        echo   [ERROR] get-pip.py not found: %GET_PIP%
        pause
        exit /b 1
    )
    "%PYTHON_EXE%" "%GET_PIP%" --no-warn-script-location >nul 2>&1
    if errorlevel 1 (
        echo   [ERROR] pip install failed
        pause
        exit /b 1
    )
    echo   [OK] pip installed
) else (
    echo   [OK] pip already available
)

:: ============================================================
:: Step 4: Install Dependencies
:: ============================================================
echo.
echo [4/4] Installing dependencies ...
echo   Target: tools\python\Lib\site-packages
echo   Please wait, first install requires internet ...
echo.

"%PYTHON_EXE%" -m pip install --upgrade pip -q 2>nul

"%PYTHON_EXE%" -m pip install -r requirements.txt

if errorlevel 1 (
    echo.
    echo   [WARN] Some packages failed to install
    echo   Re-run setup.bat to try again
    pause
    exit /b 1
)

:: ============================================================
:: Done
:: ============================================================
echo.
echo ============================================================
echo   Setup Complete!
echo   All dependencies are inside the project.
echo.
echo   To start: double-click run.bat
echo.
echo   The entire project folder can be copied to any Windows PC
echo   and run directly - no Python installation needed.
echo ============================================================
echo.
pause
