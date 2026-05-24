@echo off
setlocal
cd /d "%~dp0"

where node >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Node.js is not installed.
  echo Install Node.js 20+ and re-run.
  exit /b 1
)

echo [1/4] Installing npm packages...
npm install
if errorlevel 1 exit /b 1

echo [2/4] Checking capacitor server URL...
for /f "tokens=2 delims=:," %%a in ('findstr /i "\"url\"" capacitor.config.json') do set "SERVER_URL=%%~a"
echo %SERVER_URL% | find /I "yourdomain.com" >nul
if not errorlevel 1 (
  echo [ERROR] capacitor.config.json server.url is still placeholder.
  echo Run configure_mobile.bat first.
  exit /b 1
)

echo [3/4] Preparing web assets...
call sync_web_assets.bat
if errorlevel 1 exit /b 1

echo [4/4] Adding Android platform...
if not exist "android" (
  npx cap add android
  if errorlevel 1 exit /b 1
) else (
  echo Android platform already exists.
)

echo [5/5] Adding iOS platform...
if not exist "ios" (
  npx cap add ios
  if errorlevel 1 (
    echo [WARN] iOS platform creation failed on this machine.
    echo You can add iOS later on macOS: npx cap add ios
  )
) else (
  echo iOS platform already exists.
)

echo.
echo Mobile project is ready.
echo Open Android Studio: npx cap open android
echo Open Xcode (macOS): npx cap open ios
exit /b 0
