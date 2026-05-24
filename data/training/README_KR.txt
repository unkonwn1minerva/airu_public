AIRU 학습 데이터 폴더 설명

이 폴더는 AIRU 전용 미세조정/튜닝용 질문-답변 데이터를 모으는 곳입니다.

중요:
- 이 폴더는 평가셋이 아닙니다.
- 성능 측정용 데이터는 `evals/`에 둡니다.
- 검색/임베딩용 문서는 `data/rag/`에 둡니다.

기본 원칙:
1. 질문 하나에는 가능하면 하나의 의도만 담기
2. 질문과 답변은 자연어로 쓰기
3. 본문에 키워드를 억지로 반복하지 않기
4. tag/분류 정보는 본문이 아니라 metadata로 분리하기
5. 초반에는 짧고 선명한 샘플 위주로 수집하기

초기 권장 소프트 제한:
- 질문: 280자 이내 권장
- 답변: 700자 이내 권장
- 긴 장문 샘플: 전체의 10~15% 이내 권장

권장 필드:
- id
- source
- category
- input
- answer
- language
- tags
- notes

예시 구조:
{
  "id": "train_ko_001",
  "source": "manual",
  "category": "factual_basic",
  "input": "대한민국의 수도는 어디야?",
  "answer": "대한민국의 수도는 서울이야.",
  "language": "ko",
  "tags": ["capital", "korea"],
  "notes": "짧고 명확한 기본 정답형"
}

좋은 샘플:
- 자연스럽다
- 질문 의도가 명확하다
- 답변이 과도하게 길지 않다
- 실제 AIRU가 자주 하길 원하는 스타일이다

나쁜 샘플:
- 키워드 반복이 심하다
- 질문 하나에 의도가 여러 개 섞여 있다
- 말투가 지나치게 기계적이다
- 같은 템플릿을 거의 복붙한 수준이다

관련 템플릿:
- `templates/sample_qa_good.jsonl`
- `templates/sample_qa_bad.jsonl`
