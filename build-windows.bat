@echo off
rem Double-click to build dist\EdgeBridge.exe on this PC.
rem Needs Python 3.11 or newer (python.org, tick "Add python.exe to PATH").
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build-windows.ps1 %*
if errorlevel 1 (
  echo.
  echo Build failed. Scroll up to see why.
) else (
  echo.
  echo Your app is at: %~dp0dist\EdgeBridge.exe
)
pause
