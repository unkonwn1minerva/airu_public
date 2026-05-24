@echo off
setlocal
cd /d "%~dp0"

set /p APP_ID=App ID (ex: com.airu.voiceedition): 
if "%APP_ID%"=="" (
  echo [ERROR] App ID is required.
  exit /b 1
)

set /p APP_NAME=App Name (ex: AIRU Voice): 
if "%APP_NAME%"=="" (
  echo [ERROR] App Name is required.
  exit /b 1
)

set /p SERVER_URL=Server URL (https://...): 
if "%SERVER_URL%"=="" (
  echo [ERROR] Server URL is required.
  exit /b 1
)

if exist "..\.venv\Scripts\python.exe" (
  "..\.venv\Scripts\python.exe" configure_mobile.py --app-id "%APP_ID%" --app-name "%APP_NAME%" --server-url "%SERVER_URL%"
) else (
  python configure_mobile.py --app-id "%APP_ID%" --app-name "%APP_NAME%" --server-url "%SERVER_URL%"
)

if errorlevel 1 exit /b 1
echo Done.
exit /b 0

