# SAFE WORKFLOW

1. (대규모 변경 전) `tools\maintenance\backup_airu.bat` 실행
2. `git add -A && git commit -m "snapshot: before <작업명>"`
3. `git checkout -b wip/<작업명>`
4. Codex는 5파일 초과면 계획 먼저 -> GO 후 적용
5. 적용 후: `git diff --stat` / 최소 테스트 / 커밋
