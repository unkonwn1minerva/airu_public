@echo off
setlocal
cd /d "%~dp0"

if not exist "..\webapp\index.html" (
  echo [ERROR] webapp not found at ..\webapp
  exit /b 1
)

if not exist "www" mkdir "www"

echo [1/2] Copying web assets into mobile\www ...
xcopy /e /i /y "..\webapp\*" "www\" >nul
if errorlevel 1 (
  echo [ERROR] Failed to copy web assets.
  exit /b 1
)

echo [2/2] Sync Capacitor project ...
where node >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Node.js is not installed. Install Node.js 20+ first.
  exit /b 1
)

if not exist "node_modules" (
  echo [ERROR] node_modules not found. Run setup_mobile.bat first.
  exit /b 1
)

npx cap sync
if errorlevel 1 exit /b 1

echo Done.
exit /b 0

