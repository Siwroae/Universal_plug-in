# Dynamic DDNS build script
$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent $PSScriptRoot
Set-Location $RootDir

function Find-Python {
    $candidates = @()
    foreach ($cmd in @("python", "py")) {
        $found = Get-Command $cmd -ErrorAction SilentlyContinue
        if ($found) { $candidates += $found.Source }
    }
    foreach ($p in @(
        "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe",
        "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe",
        "$env:LOCALAPPDATA\Programs\Python\Python310\python.exe"
    )) {
        if (Test-Path $p) { $candidates += $p }
    }
    foreach ($c in $candidates) {
        try {
            if ($c -like "*\py.exe") {
                $exe = & $c -3 -c "import sys; print(sys.executable)" 2>$null
                if ($exe -and (Test-Path $exe)) { return $exe.Trim() }
            } elseif (Test-Path $c) {
                return $c
            }
        } catch {}
    }
    return $null
}

Write-Host "==> Locate Python..."
$systemPython = Find-Python
if (-not $systemPython) {
    Write-Host "ERROR: Python not found. Install Python 3 and add it to PATH." -ForegroundColor Red
    exit 1
}
Write-Host "Using: $systemPython"

$python = Join-Path $RootDir ".venv\Scripts\python.exe"
$pip = Join-Path $RootDir ".venv\Scripts\pip.exe"

Write-Host "==> Create venv / install deps..."
if (-not (Test-Path $python)) {
    & $systemPython -m venv .venv
}
& $python -m pip install -r requirements.txt -q

Write-Host "==> Build Vue frontend..."
$npm = Get-Command npm -ErrorAction SilentlyContinue
if (-not $npm) {
    Write-Host "ERROR: npm not found. Install Node.js and add it to PATH." -ForegroundColor Red
    exit 1
}
Set-Location (Join-Path $RootDir "ui_vue")
if (-not (Test-Path "node_modules")) {
    npm install
}
npm run build
Set-Location $RootDir
if (-not (Test-Path (Join-Path $RootDir "ui_vue\dist\index.html"))) {
    Write-Host "ERROR: ui_vue\dist\index.html missing after build" -ForegroundColor Red
    exit 1
}

Write-Host "==> Generate icon..."
& $python scripts\generate_icon.py
if (-not (Test-Path (Join-Path $RootDir "resources\app.ico"))) {
    Write-Host "ERROR: resources\app.ico missing" -ForegroundColor Red
    exit 1
}

Write-Host "==> PyInstaller..."
Get-Process DynamicDDNS -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep -Milliseconds 500
& $python -m PyInstaller DynamicDDNS.spec --noconfirm

$exePath = Join-Path $RootDir "dist\DynamicDDNS.exe"
if (Test-Path $exePath) {
    Write-Host ""
    Write-Host "Build OK: $exePath" -ForegroundColor Green
} else {
    Write-Host "Build failed: exe not found" -ForegroundColor Red
    exit 1
}