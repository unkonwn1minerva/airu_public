@echo off
REM Simple launcher for the AIRU multi-agent debate prototype.
setlocal

set "BASE_DIR=%~dp0"
set "PYTHON_EXE=%BASE_DIR%.venv\Scripts\python.exe"
set "SCRIPT_PATH=%BASE_DIR%multi_agent_debate.py"

if not exist "%PYTHON_EXE%" (
  echo [ERROR] Missing Python executable: "%PYTHON_EXE%"
  pause
  exit /b 1
)

if not exist "%SCRIPT_PATH%" (
  echo [ERROR] Missing script file: "%SCRIPT_PATH%"
  pause
  exit /b 1
)

cd /d "%BASE_DIR%"
echo [INFO] Starting AIRU debate prototype...
"%PYTHON_EXE%" "%SCRIPT_PATH%"

if errorlevel 1 (
  echo [ERROR] Debate run failed.
  pause
  exit /b 1
)

echo [INFO] Done. Check eval_results_prototype.json
pause
