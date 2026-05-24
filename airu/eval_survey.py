"""Helpers for AIRU public eval survey collection."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List


VALID_EVAL_CATEGORIES = ("factual", "context", "link", "image")

SURVEY_SCHEMA = {
    "title": "AIRU 평가 참여 폼",
    "description": (
        "코드를 몰라도 AIRU 품질 개선에 참여할 수 있도록 만든 설문 페이지입니다. "
        "준비된 질문/답변을 자연스러운지 평가하거나 새 후보를 제안할 수 있습니다."
    ),
    "categories": [
        {
            "id": "factual",
            "label": "정답형",
            "description": "사실/상식/개념처럼 맞고 틀림이 비교적 분명한 문제",
        },
        {
            "id": "context",
            "label": "문맥형",
            "description": "이전 대화를 기억하거나 이어서 답해야 하는 문제",
        },
        {
            "id": "link",
            "label": "링크형",
            "description": "웹 링크를 읽고 설명하거나 요약해야 하는 문제",
        },
        {
            "id": "image",
            "label": "이미지형",
            "description": "이미지를 보고 장면, 글자, 차트를 설명해야 하는 문제",
        },
    ],
    "history_hint": "문맥 테스트가 아니면 비워도 됩니다. 예: user: 대한민국 상식 퀴즈를 이어가자",
    "must_include_hint": "쉼표 또는 줄바꿈으로 구분합니다. 예: 서울, 파이썬",
    "must_not_include_hint": "쉼표 또는 줄바꿈으로 구분합니다. 예: 자바, 모름",
    "attachments_hint": "링크는 줄바꿈으로 여러 개 적을 수 있습니다.",
    "image_refs_hint": "이미지 URL 또는 파일명을 줄바꿈으로 적을 수 있습니다.",
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _clean_text(value: Any, max_len: int = 4000) -> str:
    return str(value or "").strip()[:max_len]


def parse_multivalue_text(raw: str) -> List[str]:
    text = _clean_text(raw, max_len=8000)
    if not text:
        return []
    chunks: List[str] = []
    for line in text.replace("\r\n", "\n").split("\n"):
        for item in line.split(","):
            clean = item.strip()
            if clean:
                chunks.append(clean)
    return chunks


def parse_history_text(raw: str) -> List[Dict[str, str]]:
    text = _clean_text(raw, max_len=8000)
    if not text:
        return []
    result: List[Dict[str, str]] = []
    for line in text.replace("\r\n", "\n").split("\n"):
        clean = line.strip()
        if not clean or ":" not in clean:
            continue
        role, content = clean.split(":", 1)
        role = role.strip().lower()
        content = content.strip()
        if role not in {"user", "assistant"} or not content:
            continue
        result.append({"role": role, "content": content[:4000]})
    return result


def build_eval_candidate(submission_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    category = _clean_text(payload.get("category"), max_len=32).lower()
    prompt = _clean_text(payload.get("prompt"))
    candidate: Dict[str, Any] = {
        "id": f"{category}_survey_{submission_id}",
        "category": category,
        "input": prompt,
    }

    history = parse_history_text(str(payload.get("history_text", "")))
    if history:
        candidate["history"] = history

    expected = parse_multivalue_text(str(payload.get("expected_text", "")))
    if expected:
        candidate["expected"] = expected

    must_include = parse_multivalue_text(str(payload.get("must_include_text", "")))
    if must_include:
        candidate["must_include"] = must_include

    must_not_include = parse_multivalue_text(str(payload.get("must_not_include_text", "")))
    if must_not_include:
        candidate["must_not_include"] = must_not_include

    attachments = parse_multivalue_text(str(payload.get("attachments_text", "")))
    if attachments:
        candidate["attachments"] = attachments

    image_refs = parse_multivalue_text(str(payload.get("image_refs_text", "")))
    if image_refs:
        candidate["image_refs"] = image_refs

    respondent = _clean_text(payload.get("respondent"), max_len=120)
    intent = _clean_text(payload.get("intent"), max_len=400)
    notes = []
    if respondent:
        notes.append(f"응답자={respondent}")
    if intent:
        notes.append(f"문제 의도={intent}")
    if notes:
        candidate["notes"] = " | ".join(notes)

    return candidate


def build_submission_record(submission_id: str, payload: Dict[str, Any], candidate: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "ts": _now_iso(),
        "submission_id": submission_id,
        "status": "pending_review",
        "respondent": _clean_text(payload.get("respondent"), max_len=120),
        "category": _clean_text(payload.get("category"), max_len=32).lower(),
        "intent": _clean_text(payload.get("intent"), max_len=400),
        "history_text": _clean_text(payload.get("history_text"), max_len=8000),
        "prompt": _clean_text(payload.get("prompt"), max_len=4000),
        "expected_text": _clean_text(payload.get("expected_text"), max_len=4000),
        "must_include_text": _clean_text(payload.get("must_include_text"), max_len=4000),
        "must_not_include_text": _clean_text(payload.get("must_not_include_text"), max_len=4000),
        "attachments_text": _clean_text(payload.get("attachments_text"), max_len=4000),
        "image_refs_text": _clean_text(payload.get("image_refs_text"), max_len=4000),
        "consent": bool(payload.get("consent")),
        "candidate": candidate,
    }
