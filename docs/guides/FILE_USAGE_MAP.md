# AIRU 파일 사용 분류

## 0) 문서 위치(2026-03-17 정리 기준)

- `docs/handoff/`
  - 세션 인수인계 문서 보관
- `docs/ops/`
  - 배포, 보안, 운영 절차 문서
- `docs/roadmap/`
  - 기능 로드맵과 설계 방향 문서
- `docs/guides/`
  - 사용 가이드, 릴리스 프로세스, 파일 정리 기준 문서
- `tools/maintenance/`
  - 백업, 로그 정리, 변환 유틸
- `tools/setup/`
  - 설치, 빌드, 전역 실행 유틸
- `tools/media/`
  - 영상/오디오 파이프라인 유틸
- `reference/`
  - 프롬프트와 참고 텍스트 보관

## 1) 상시 사용(현재 실행 경로)

- `run_AIRU.bat` -> `AIRU_gui_emote_auto.py` (데스크톱 GUI 실행)
- `run_AIRU_web.bat` -> `airu_web_api.py` + `webapp/` (로컬 웹 실행)
- `run_AIRU_public.bat` -> `airu_web_api.py` + Cloudflare Tunnel (외부 공개 URL)
- `run_discord_bot.bat` -> `discord_airu_bot.py` (디스코드 봇)
- `airu/` (`core.py`, `memory.py`, `paths.py`, `persona.py`) 공통 코어
- `logs/` 대화/기억 로그 저장
- `vosk_model_ko/` GUI 음성 인식 모델

## 2) 필요할 때만 사용(옵션/유틸)

현재 2차 정리까지 반영된 상태다.
문서는 `docs/`, 유틸은 `tools/`, 참고 텍스트는 `reference/`로 이동했다.

- `tools\setup\SETUP_AIRU.py` 최초 설치/환경 재구성
- `tools\setup\build_AIRU_app.bat`, `tools\setup\install_AIRU_global.bat` 데스크톱 앱 패키징/전역 실행
- `tools\maintenance\merge_logs.py` 로그 통합
- `tools\maintenance\clean_chat_memory.py` 메모리 정리
- `tools\maintenance\backup_airu.bat`, `tools\maintenance\convert_legacy_backups.bat` 백업/레거시 백업 변환
- `tools\media\run_video_pipeline.bat`, `tools\media\process_videos.py`, `tools\media\sleep_guard.ps1`, `data/` 영상 파이프라인(선택 기능)
- `reference\airu_codex_master_prompt.txt` Codex용 참조 프롬프트
- `reference\nyang_azi KURO_nyang_azi.txt` 참고 텍스트 자산
- `Dockerfile.web`, `docker-compose.web.yml`, `requirements-web.txt` 서버 배포용
- `mobile/` 모바일 래퍼 앱 구성용
- `tests/` 테스트 코드

## 3) 삭제 완료(미사용/잔여 파일)

- `_convert_legacy_backups.bat`
  - 이유: `convert_legacy_backups.bat`의 구형/오류 버전 중복 파일
- `AIRU-key.txt`
  - 이유: 현재 키 로딩은 `.env`/환경변수 방식으로만 사용
- `OllamaSetup.exe`
  - 이유: 1회성 설치 파일로 런타임에서 참조하지 않음
- `public_run.log`
  - 이유: `run_AIRU_public.bat` 실행 중 생성된 임시 로그
- `public_run_check.log`
  - 이유: 실행 점검용 임시 로그
- `%LEG%/`
  - 이유: 레거시 배치 오작동으로 생성된 잔여 임시 폴더
- `__pycache__/` (루트)
  - 이유: 파이썬 캐시 산출물(자동 재생성 가능)
