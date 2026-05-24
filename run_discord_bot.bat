@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" "discord_airu_bot.py"
) else (
    python "discord_airu_bot.py"
)
pause
