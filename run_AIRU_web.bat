@echo off
cd /d "%~dp0"
set "PORT=%AIRU_WEB_PORT%"
if "%PORT%"=="" set "PORT=8000"
start "" "http://localhost:%PORT%"

if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" "airu_web_api.py"
) else (
    python "airu_web_api.py"
)
pause
