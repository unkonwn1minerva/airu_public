@echo off
REM 이 배치파일이 있는 폴더로 이동
cd /d "%~dp0"

REM 가상환경의 파이썬으로 AIRU 실행
".venv\Scripts\python.exe" "AIRU_gui_emote_auto.py"

pause
