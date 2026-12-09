# Builds dist\EdgeBridge.exe (one file, no console window).
# Used by the GitHub Actions workflow and by build-windows.bat on your own PC.
param([string]$Version = "0.0.0-local")

$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

function Run($what, [scriptblock]$command) {
    & $command
    if ($LASTEXITCODE -ne 0) { throw "$what failed (exit code $LASTEXITCODE)" }
}

Write-Host "==> Installing dependencies"
Run "pip install" { python -m pip install --upgrade pip }
Run "pip install" { python -m pip install -r pc-agent/requirements.txt -r pc-agent/requirements-build.txt }

Write-Host "==> Stamping version $Version"
"VERSION = `"$Version`"" | Set-Content -Encoding ascii pc-agent/_version.py

Write-Host "==> Running tests"
Run "tests" { python -m unittest discover -s pc-agent -p "test_*.py" }

Write-Host "==> Creating icon"
Run "icon" { python pc-agent/branding.py --write-ico build/edgebridge.ico }

Write-Host "==> Packaging with PyInstaller"
$iconPath = (Resolve-Path "build/edgebridge.ico").Path
Run "PyInstaller" {
    pyinstaller --noconfirm --clean --onefile --windowed `
        --name EdgeBridge `
        --icon "$iconPath" `
        --distpath dist --workpath build/pyinstaller --specpath build `
        --hidden-import PIL._tkinter_finder `
        --collect-submodules pynput `
        --collect-all pystray `
        --collect-all qrcode `
        --collect-all customtkinter `
        pc-agent/agent.py
}

if (-not (Test-Path dist/EdgeBridge.exe)) { throw "dist/EdgeBridge.exe was not created" }
Write-Host ""
Write-Host "Done: dist\EdgeBridge.exe" -ForegroundColor Green
