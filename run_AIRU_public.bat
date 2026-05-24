@echo off
setlocal
cd /d "%~dp0"

set "PORT=%AIRU_WEB_PORT%"
if "%PORT%"=="" set "PORT=8000"

set "CLOUDFLARED_BIN="
for /f "delims=" %%I in ('where cloudflared.exe 2^>nul') do (
    set "CLOUDFLARED_BIN=%%I"
    goto :found_cloudflared
)

set "CLOUDFLARED_BIN=%LOCALAPPDATA%\Microsoft\WinGet\Packages\Cloudflare.cloudflared_Microsoft.Winget.Source_8wekyb3d8bbwe\cloudflared.exe"

:found_cloudflared
if not exist "%CLOUDFLARED_BIN%" (
    echo [ERROR] cloudflared is not installed.
    echo Install it first:
    echo   winget install --id Cloudflare.cloudflared -e
    echo Then run this file again.
    pause
    exit /b 1
)

echo [1/3] Starting AIRU web server...
if exist ".venv\Scripts\python.exe" (
    start "AIRU Web API" ".venv\Scripts\python.exe" "airu_web_api.py"
) else (
    start "AIRU Web API" python "airu_web_api.py"
)

echo [2/3] Waiting for server startup...
ping 127.0.0.1 -n 4 >nul
start "" "http://localhost:%PORT%"

echo [3/3] Creating a public HTTPS URL...
echo Share the https://*.trycloudflare.com URL shown below.
echo Press Ctrl+C to stop the public tunnel.
"%CLOUDFLARED_BIN%" tunnel --url "http://localhost:%PORT%"
