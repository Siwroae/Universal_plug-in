@echo off
title LoRA Training Tool

cd /d "%~dp0"

echo.
echo ============================================================
echo   LoRA Training Tool
echo ============================================================
echo.

set "PYTHON_EXE=tools\python\python.exe"

:: ============================================================
:: Step 1: Check Environment
:: ============================================================
call :check_env
if %errorlevel% neq 0 exit /b 1

:: ============================================================
:: Step 2: Launch
:: ============================================================
echo [Launch] Starting training tool ...
echo [URL] http://127.0.0.1:7861
echo.

"%PYTHON_EXE%" main.py --port 7861

echo.
echo ============================================================
echo   Training tool stopped
echo ============================================================
echo.
pause
exit /b 0

:: ============================================================
:: Environment Check
:: ============================================================
:check_env
    :: Check VC++ Runtime
    if not exist "%SystemRoot%\System32\vcruntime140.dll" (
        echo [ERROR] VC++ Runtime not found
        echo.
        if exist "tools\VC_redist.x64.exe" (
            echo Installing VC++ Runtime silently ...
            echo Please re-run after installation completes
            start /wait "" "tools\VC_redist.x64.exe" /install /quiet /norestart
        ) else (
            echo Download VC++ Runtime: https://aka.ms/vs/17/release/vc_redist.x64.exe
            echo Place it in tools\ directory and re-run
        )
        pause
        exit /b 1
    )

    :: Check portable Python
    if not exist "%PYTHON_EXE%" (
        echo [First Run] Environment not initialized, running setup.bat ...
        echo.
        call setup.bat
        if %errorlevel% neq 0 (
            echo [ERROR] Setup failed
            pause
            exit /b 1
        )
    )

    :: Check if dependencies are installed
    "%PYTHON_EXE%" -c "import torch; import diffusers; import gradio" >nul 2>&1
    if errorlevel 1 (
        echo [First Run] Dependencies not installed, running setup.bat ...
        echo.
        call setup.bat
        if %errorlevel% neq 0 (
            echo [ERROR] Dependency install failed
            pause
            exit /b 1
        )
    )

    exit /b 0
