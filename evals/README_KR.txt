AIRU 평가셋 폴더 설명

이 폴더는 AIRU 성능을 측정하는 문제 파일을 모아두는 곳입니다.

중요:
- 이 폴더는 `학습 데이터`가 아닙니다.
- 여기서는 점수 측정이 목적이므로, 실제 사용자처럼 자연스러운 입력을 유지하는 것이 더 중요합니다.
- 데이터 정제 규칙은 `data/training/`과 다르게 가져가야 합니다.

파일 구성:
- factual.jsonl : 일반 정답형 질문
- context.jsonl : 문맥 유지 / 기억 테스트
- link.jsonl : 링크 이해 테스트
- image.jsonl : 이미지 이해 테스트
- review_queue/ : Google Form 등 외부 수집 경로에서 들어온 후보 보관

현재 작성 방식:
- 가독성을 위해 JSON 객체를 여러 줄로 보기 좋게 적어둠
- 객체와 객체 사이는 빈 줄로 구분
- 나중에 자동 평가 스크립트를 붙일 때 필요하면 다시 JSONL 한 줄 형식으로 바꿀 수 있음

평가셋 작성 원칙:
1. 실제 사용자처럼 자연스럽게 쓴다
2. 너무 인위적으로 짧게만 만들지 않는다
3. 버그가 터진 사례는 regression 성격으로 반드시 추가한다
4. 정답만 맞는지 말고 언어 전환, 도구 라우팅, 검색 근거, 폴백 안정성도 함께 본다

기본 필드:
- id
- category
- input

선택 필드:
- history
- expected
- must_include
- must_not_include
- attachments
- image_refs
- notes

예시:
{
  "id": "context_001",
  "category": "context",
  "history": [
    {
      "role": "user",
      "content": "대한민국 상식 퀴즈를 이어가자."
    },
    {
      "role": "assistant",
      "content": "알겠습니다. 상식 퀴즈 흐름으로 이어가겠습니다."
    }
  ],
  "input": "대한민국의 수도는 어디야?",
  "expected": ["서울"],
  "must_include": ["서울"]
}

지금은 시작용 뼈대만 만든 상태입니다.

학습 데이터와의 차이:
- 평가셋: 현실성 우선
- 학습 데이터: 정제와 제한 우선
- RAG 문서: chunking과 metadata 우선

관련 문서:
- `docs/guides/AIRU_GOOGLE_FORM_EVAL_PIPELINE_KR.md`
- `docs/guides/AIRU_DATA_POLICY_KR.md`
- `tools/evals/import_google_form_csv.py`

비개발자 참여용 빠른 경로:
- 브라우저에서 `/eval-survey` 페이지를 열면 AIRU 자체 설문으로 바로 평가 후보를 제출할 수 있음
