"""Shared JSONL memory helpers for AIRU."""

import json
import os
import re
from typing import Any, Dict, Iterable, List, Optional, Tuple

WORD_RE = re.compile(r"[0-9A-Za-z가-힣]{2,}")


def _ensure_parent(path: str) -> None:
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)


def read_jsonl(path: str, limit: Optional[int] = None) -> List[Dict[str, Any]]:
    if not os.path.isfile(path):
        return []

    rows: List[Dict[str, Any]] = []
    with open(path, "r", encoding="utf-8") as f:
        for raw in f:
            line = raw.strip()
            if not line:
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(item, dict):
                rows.append(item)

    if limit is not None and limit > 0:
        return rows[-limit:]
    return rows


def append_jsonl(path: str, entry: Dict[str, Any]) -> None:
    _ensure_parent(path)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def edit_jsonl_entry(path: str, index: int, patch: Dict[str, Any]) -> bool:
    rows = read_jsonl(path)
    if index < 0 or index >= len(rows):
        return False

    rows[index].update(patch)
    _ensure_parent(path)
    with open(path, "w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return True


def search_entries(
    entries: Iterable[Dict[str, Any]],
    keyword: str,
    limit: int = 5,
    guild_id: Optional[Any] = None,
    channel_id: Optional[Any] = None,
    text_field: str = "content",
) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    for item in reversed(list(entries)):
        if guild_id is not None and item.get("guild_id") != guild_id:
            continue
        if channel_id is not None and item.get("channel_id") != channel_id:
            continue
        text = str(item.get(text_field, ""))
        if not keyword or keyword in text:
            results.append(item)
            if len(results) >= max(1, limit):
                break
    return list(reversed(results))


def search_jsonl(
    path: str,
    keyword: str,
    limit: int = 5,
    guild_id: Optional[Any] = None,
    channel_id: Optional[Any] = None,
    text_field: str = "content",
    tail: Optional[int] = 5000,
) -> List[Dict[str, Any]]:
    rows = read_jsonl(path, limit=tail)
    return search_entries(
        rows,
        keyword=keyword,
        limit=limit,
        guild_id=guild_id,
        channel_id=channel_id,
        text_field=text_field,
    )


def summarize_texts(texts: Iterable[str], max_items: int = 3, max_chars: int = 180) -> str:
    items = [t.strip() for t in texts if t and t.strip()]
    if not items:
        return ""
    sliced = items[-max(1, max_items):]
    summary = " / ".join(sliced)
    if len(summary) > max_chars:
        summary = summary[: max_chars - 3].rstrip() + "..."
    return summary


def load_long_memory_facts(path: str, max_items: int = 50) -> List[str]:
    facts: List[str] = []
    for item in read_jsonl(path, limit=max_items):
        fact = str(item.get("fact", "")).strip()
        if fact:
            facts.append(fact)
    if max_items > 0:
        return facts[-max_items:]
    return facts


def append_long_memory_fact(path: str, fact: str, ts: Optional[int] = None) -> None:
    payload: Dict[str, Any] = {"fact": fact}
    if ts is not None:
        payload["ts"] = ts
    append_jsonl(path, payload)


def _tokenize(text: str) -> set:
    return set(match.group(0).lower() for match in WORD_RE.finditer(text or ""))


def select_relevant_facts(facts: List[str], query: str, top_k: int = 4) -> List[str]:
    if not facts:
        return []

    k = max(1, top_k)
    q_tokens = _tokenize(query)
    if not q_tokens:
        return facts[-k:]

    scored: List[Tuple[float, int, str]] = []
    total = max(1, len(facts))

    for idx, fact in enumerate(facts):
        f_tokens = _tokenize(fact)
        overlap = len(q_tokens & f_tokens)
        if overlap <= 0:
            continue
        recency = (idx + 1) / total
        scored.append((overlap * 10 + recency, idx, fact))

    if not scored:
        return facts[-k:]

    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
    selected: List[str] = []
    for _score, _idx, fact in scored:
        if fact in selected:
            continue
        selected.append(fact)
        if len(selected) >= k:
            break
    return selected


def select_relevant_entries(
    entries: List[Dict[str, Any]],
    query: str,
    top_k: int = 4,
    text_field: str = "content",
    exclude_text: Optional[str] = None,
) -> List[Dict[str, Any]]:
    if not entries:
        return []

    k = max(1, top_k)
    q_text = str(query or "").strip()
    q_tokens = _tokenize(q_text)
    exclude_norm = str(exclude_text or "").strip().lower()
    total = max(1, len(entries))
    scored: List[Tuple[float, int, Dict[str, Any]]] = []

    for idx, item in enumerate(entries):
        content = str(item.get(text_field, "")).strip()
        if not content:
            continue
        if exclude_norm and content.lower() == exclude_norm:
            continue

        score = 0.0
        if q_tokens:
            overlap = len(q_tokens & _tokenize(content))
            if overlap <= 0:
                continue
            score += overlap * 10.0
            if q_text and q_text in content:
                score += 2.0
        else:
            score += 1.0

        recency = (idx + 1) / total
        score += recency
        scored.append((score, idx, item))

    if not scored:
        tail = [item for item in entries if str(item.get(text_field, "")).strip()]
        return tail[-k:]

    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
    selected: List[Dict[str, Any]] = []
    seen = set()
    for _score, _idx, item in scored:
        content = str(item.get(text_field, "")).strip()
        dedupe_key = content.lower()
        if dedupe_key in seen:
            continue
        seen.add(dedupe_key)
        selected.append(item)
        if len(selected) >= k:
            break
    return selected


def build_retrieval_context(
    path: str,
    query: str,
    top_k: int = 4,
    tail: int = 5000,
    max_chars: int = 700,
    text_field: str = "content",
    exclude_text: Optional[str] = None,
    guild_id: Optional[Any] = None,
    channel_id: Optional[Any] = None,
) -> str:
    rows = read_jsonl(path, limit=tail)
    if guild_id is not None:
        rows = [item for item in rows if item.get("guild_id") == guild_id]
    if channel_id is not None:
        rows = [item for item in rows if item.get("channel_id") == channel_id]

    selected = select_relevant_entries(
        rows,
        query=query,
        top_k=top_k,
        text_field=text_field,
        exclude_text=exclude_text,
    )
    if not selected:
        return ""

    lines: List[str] = []
    for item in selected:
        content = str(item.get(text_field, "")).strip()
        if not content:
            continue
        source = str(item.get("source") or "unknown")
        role = str(item.get("role") or "unknown")
        author = str(item.get("author_name") or item.get("author") or role)
        lines.append(f"[{source}/{role}] {author}: {content}")

    if not lines:
        return ""

    summary = "\n".join(lines)
    if len(summary) <= max_chars:
        return summary
    return summary[: max(10, max_chars - 3)].rstrip() + "..."
