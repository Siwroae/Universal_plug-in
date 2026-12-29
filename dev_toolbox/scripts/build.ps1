# 码工箱 exe 打包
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

Write-Host "==> Create venv / install deps..."
if (-not (Test-Path $python)) {
    & $systemPython -m venv .venv
}
Write-Host "Checking pywebview / Pillow / PyInstaller..."
& $python -c "import webview,PIL,PyInstaller" 2>$null
if ($LASTEXITCODE -eq 0) {
    Write-Host "Python packages already installed. Skip pip."
} else {
    Write-Host "Packages missing. Installing requirements.txt ..."
    & $python -m pip install -r requirements.txt --disable-pip-version-check --timeout 30 --retries 2
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

Write-Host "==> Build Vue frontend..."
$npm = Get-Command npm -ErrorAction SilentlyContinue
if (-not $npm) {
    Write-Host "ERROR: npm not found. Install Node.js and add it to PATH." -ForegroundColor Red
    exit 1
}
if (-not (Test-Path (Join-Path $RootDir "node_modules"))) {
    npm install
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
$localTemp = Join-Path $RootDir ".tmp_esbuild"
New-Item -ItemType Directory -Force -Path $localTemp | Out-Null
$env:TEMP = $localTemp
$env:TMP = $localTemp
Write-Host "Using TEMP=$localTemp"
npm run build
if ($LASTEXITCODE -ne 0) {
    Write-Host "vite build failed. Retry without esbuild minify..."
    npx --no-install vite build --minify false --target esnext
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
if (-not (Test-Path (Join-Path $RootDir "web\index.html"))) {
    Write-Host "ERROR: web\index.html missing after build" -ForegroundColor Red
    exit 1
}

Write-Host "==> Generate icon..."
& $python scripts\generate_icon.py
if (-not (Test-Path (Join-Path $RootDir "resources\app.ico"))) {
    Write-Host "ERROR: resources\app.ico missing" -ForegroundColor Red
    exit 1
}

Write-Host "==> PyInstaller..."
Get-Process DevToolbox -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep -Milliseconds 500
& $python -m PyInstaller DevToolbox.spec --noconfirm

$exePath = Join-Path $RootDir "dist\DevToolbox.exe"
if (Test-Path $exePath) {
    Write-Host ""
    Write-Host "Build OK: $exePath" -ForegroundColor Green
} else {
    Write-Host "Build failed: exe not found" -ForegroundColor Red
    exit 1
}
