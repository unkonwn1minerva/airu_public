# AIRU 멀티모달/링크 분석 로드맵 (P3)

작성일: 2026-03-15 (Asia/Seoul)

## 1) 목표
- 사용자 입력이 텍스트/이미지/영상/링크여도 하나의 `/api/chat` 흐름에서 처리
- 특히 YouTube 링크에 대해 "실제 콘텐츠 기반" 답변 제공
- 문맥 유지 품질을 측정 가능한 방식으로 관리하고 정확도 95% 목표를 추적

## 2) 현재 기반 (이미 있음)
- 대화 API: `airu_web_api.py` (`/api/chat`)
- LLM 호출 코어: `airu/core.py::ask_llm`
- 검색형 메모리 주입: `airu/memory.py::build_retrieval_context`
- 영상 전처리 스크립트 초안: `tools/media/process_videos.py`

## 3) 제안 아키텍처
### 3.1 모듈 분리
- `airu/content_router.py`
  - 입력에서 URL/첨부/순수 텍스트를 판별
- `airu/link_fetchers.py`
  - 일반 웹 페이지 텍스트 추출, 메타데이터 수집
- `airu/youtube_pipeline.py`
  - YouTube transcript 우선, 실패 시 STT fallback
- `airu/vision_pipeline.py`
  - 이미지 입력을 LLM Vision 호출 포맷으로 변환
- `airu/evidence.py`
  - 분석 결과를 공통 evidence 스키마로 정규화

### 3.2 evidence 스키마 (초안)
- `type`: `text|web|youtube|image|video`
- `source_url`: 원본 링크
- `title`: 문서/영상 제목
- `summary`: 추출 요약
- `snippets`: 근거 문장 배열
- `confidence`: 0~1
- `ts`: 생성 시각

## 4) 요청 처리 플로우
1. `/api/chat` 수신
2. `content_router`로 입력 분류
3. 타입별 파이프라인 실행
   - 웹 링크: 본문 추출 + 요약
   - YouTube: 자막/전사 추출 + 구간 요약
   - 이미지: vision 분석
4. evidence를 시스템 컨텍스트에 주입
5. `ask_llm` 호출
6. 답변 + 근거 요약을 unified log에 저장

## 5) API 계약 변경안 (초안)
`ChatRequest` 확장:
- `attachments: list[str] = []` (이미지/파일 URL 또는 스토리지 키)
- `analyze_links: bool = true`
- `response_mode: str = "answer"` (`answer|answer_with_evidence`)

`ChatResponse` 확장:
- `evidence: list[object] = []`
- `warnings: list[str] = []`

## 6) 정확도 95% 측정 체계
### 6.1 평가셋 분리
- `eval/context`: 다회차 문맥 유지 문제
- `eval/link`: 일반 링크 이해 문제
- `eval/youtube`: 영상 내용 질의응답
- `eval/vision`: 이미지 질의응답

### 6.2 핵심 지표
- `answer_correct` (정답성)
- `evidence_grounded` (근거 기반 여부)
- `context_consistent` (문맥 일관성)

최종 점수 예시:
- `0.5 * answer_correct + 0.3 * evidence_grounded + 0.2 * context_consistent`
- 도메인별 95% 이상 + 전체 평균 95% 이상을 목표

## 7) 구현 마일스톤
- M1: 링크/YouTube 텍스트 추출 + evidence 주입 (읽기 전용)
- M2: 이미지 분석(vision) + 응답 evidence 반환
- M3: 평가셋 자동 실행 스크립트 + 회귀 기준선 설정

## 8) 리스크 및 완화
- 외부 사이트 파싱 실패: 타임아웃/재시도/대체 요약 경로
- 저작권/정책 이슈: 원문 과다 저장 금지, 요약 중심 저장
- 비용 급증: 토큰 상한/캐시/길이 제한 적용
