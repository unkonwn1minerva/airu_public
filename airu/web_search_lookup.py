"""General web search lookups for AIRU web chat."""

from __future__ import annotations

import re
import urllib.parse
import urllib.request
from dataclasses import dataclass
from html.parser import HTMLParser
from typing import Any, Dict, Iterable, List, Optional, Tuple

from airu.evidence import EvidenceItem, evidence_to_prompt_block
from airu.link_fetchers import USER_AGENT, fetch_link_evidence
from airu.live_lookup import _looks_like_weather_followup, _looks_like_weather_query

DUCKDUCKGO_HTML_URL = "https://html.duckduckgo.com/html/"
DEFAULT_WEB_SEARCH_TIMEOUT = 8
DEFAULT_WEB_SEARCH_MAX_RESULTS = 3

EXPLICIT_SEARCH_KEYWORDS = (
    "검색",
    "찾아",
    "웹에서",
    "인터넷에서",
    "인터넷 검색",
    "찾아봐",
    "찾아와",
    "뉴스",
    "기사",
    "출처",
)
CURRENT_INFO_KEYWORDS = (
    "최신",
    "현재",
    "지금",
    "오늘",
    "실시간",
    "요즘",
    "최근",
    "latest",
    "current",
    "news",
)
SEARCH_FOLLOWUP_KEYWORDS = (
    "검색해줘",
    "찾아줘",
    "확인해줘",
    "지금 확인",
    "웹에서",
    "인터넷에서",
    "최신으로",
)
SEARCH_INTENT_HINTS = (
    "누구",
    "무엇",
    "뭐",
    "언제",
    "어디",
    "얼마",
    "몇",
    "어때",
    "시세",
    "가격",
    "환율",
    "주가",
    "대통령",
    "총리",
    "ceo",
    "일정",
    "출시",
    "뉴스",
)
QUERY_CLEANUP_PATTERNS = (
    r"\b(인터넷에서|웹에서)\b",
    r"\b(검색해서|검색해|검색 좀|검색)\b",
    r"\b(찾아와줘|찾아와|찾아봐줘|찾아봐|찾아줘)\b",
    r"\b(알려줘|말해줘|확인해줘)\b",
)


@dataclass
class SearchResult:
    title: str
    url: str
    snippet: str = ""


def _compact(text: Any, max_len: int = 320) -> str:
    value = " ".join(str(text or "").split()).strip()
    if len(value) <= max_len:
        return value
    return value[: max(10, max_len - 3)].rstrip() + "..."


def _unwrap_duckduckgo_url(raw_url: str) -> str:
    value = str(raw_url or "").strip()
    if not value:
        return ""
    if value.startswith("//"):
        value = "https:" + value
    if value.startswith("/"):
        return ""
    parsed = urllib.parse.urlparse(value)
    if "duckduckgo.com" not in parsed.netloc:
        return value if parsed.scheme in {"http", "https"} and parsed.netloc else ""
    target = urllib.parse.parse_qs(parsed.query).get("uddg", [""])[0]
    unwrapped = urllib.parse.unquote(target or "").strip()
    target_parsed = urllib.parse.urlsplit(unwrapped)
    if target_parsed.scheme not in {"http", "https"} or not target_parsed.netloc:
        return ""
    safe_path = urllib.parse.quote(target_parsed.path or "/", safe="/:@%+-._~")
    safe_query = urllib.parse.quote(target_parsed.query, safe="=&%/:+,-._~")
    safe_fragment = urllib.parse.quote(target_parsed.fragment, safe="%/:+,-._~")
    return urllib.parse.urlunsplit(
        (
            target_parsed.scheme,
            target_parsed.netloc,
            safe_path,
            safe_query,
            safe_fragment,
        )
    )


class _DuckDuckGoHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.results: List[SearchResult] = []
        self._capture_title = False
        self._capture_snippet = False
        self._title_parts: List[str] = []
        self._snippet_parts: List[str] = []
        self._current_url = ""

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag.lower() != "a":
            return
        attr_map = {str(k).lower(): str(v) for k, v in attrs}
        css = attr_map.get("class", "")
        if "result__a" in css:
            self._capture_title = True
            self._capture_snippet = False
            self._title_parts = []
            self._snippet_parts = []
            self._current_url = _unwrap_duckduckgo_url(attr_map.get("href", ""))
            return
        if "result__snippet" in css and self.results:
            self._capture_title = False
            self._capture_snippet = True
            self._snippet_parts = []

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() != "a":
            return
        if self._capture_title:
            title = _compact(" ".join(self._title_parts), 180)
            if title and self._current_url:
                self.results.append(SearchResult(title=title, url=self._current_url))
            self._capture_title = False
            self._title_parts = []
            self._current_url = ""
            return
        if self._capture_snippet and self.results:
            snippet = _compact(" ".join(self._snippet_parts), 320)
            if snippet and not self.results[-1].snippet:
                self.results[-1].snippet = snippet
            self._capture_snippet = False
            self._snippet_parts = []

    def handle_data(self, data: str) -> None:
        chunk = _compact(data, 220)
        if not chunk:
            return
        if self._capture_title:
            self._title_parts.append(chunk)
        elif self._capture_snippet:
            self._snippet_parts.append(chunk)


def _looks_like_search_query(text: str) -> bool:
    sample = str(text or "").strip()
    if not sample:
        return False
    lowered = sample.lower()
    if _looks_like_weather_query(sample):
        return False
    if any(keyword in sample for keyword in EXPLICIT_SEARCH_KEYWORDS):
        return True
    if any(keyword in lowered for keyword in CURRENT_INFO_KEYWORDS):
        return any(hint in lowered or hint in sample for hint in SEARCH_INTENT_HINTS)
    return False


def _looks_like_search_followup(text: str) -> bool:
    sample = str(text or "").strip()
    lowered = sample.lower()
    return any(keyword in sample for keyword in SEARCH_FOLLOWUP_KEYWORDS) or any(
        keyword in lowered for keyword in ("search it", "look it up", "check now")
    )


def _normalize_search_query(text: str) -> str:
    value = str(text or "").strip()
    if not value:
        return ""
    for pattern in QUERY_CLEANUP_PATTERNS:
        value = re.sub(pattern, " ", value, flags=re.IGNORECASE)
    value = re.sub(r"[?!.~,]+", " ", value)
    value = re.sub(r"\s+", " ", value).strip()
    return _compact(value, 180)


def _extract_search_query(message: str, history: Iterable[Dict[str, Any]] | None = None) -> str:
    text = str(message or "").strip()
    normalized_current = _normalize_search_query(text)
    if _looks_like_search_followup(text):
        for item in reversed(list(history or [])):
            if str(item.get("role", "")).strip().lower() != "user":
                continue
            prior = str(item.get("content", "")).strip()
            if prior and not _looks_like_search_followup(prior):
                normalized_prior = _normalize_search_query(prior)
                if normalized_prior:
                    return normalized_prior
        return normalized_current
    return normalized_current


def _search_duckduckgo_html(query: str, timeout: int) -> List[SearchResult]:
    encoded = urllib.parse.urlencode({"q": query, "kl": "kr-ko"})
    url = f"{DUCKDUCKGO_HTML_URL}?{encoded}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT}, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        html = resp.read().decode("utf-8", errors="replace")

    parser = _DuckDuckGoHTMLParser()
    parser.feed(html)

    seen = set()
    results: List[SearchResult] = []
    for item in parser.results:
        if not item.url or item.url in seen:
            continue
        seen.add(item.url)
        results.append(item)
    return results


def _search_result_to_evidence(query: str, result: SearchResult, timeout: int) -> Tuple[EvidenceItem, Optional[str]]:
    preview, warning = fetch_link_evidence(result.url, timeout=timeout)
    if preview:
        title = preview.title or result.title
        summary = preview.summary or result.snippet or result.title
        snippets = list(preview.snippets)
        if result.snippet and result.snippet not in snippets:
            snippets.insert(0, result.snippet)
        return (
            EvidenceItem(
                type="web_search",
                source_url=preview.source_url,
                title=title,
                summary=summary,
                snippets=snippets[:3],
                confidence=max(0.48, preview.confidence),
                meta={
                    **dict(preview.meta),
                    "search_query": query,
                    "search_engine": "duckduckgo_html",
                },
            ),
            warning,
        )

    fallback = EvidenceItem(
        type="web_search",
        source_url=result.url,
        title=result.title,
        summary=result.snippet or result.title,
        snippets=[result.snippet] if result.snippet else [],
        confidence=0.36,
        meta={"search_query": query, "search_engine": "duckduckgo_html"},
    )
    return fallback, warning


def build_web_search_context(
    message: str,
    history: Iterable[Dict[str, Any]] | None = None,
    timeout: int = DEFAULT_WEB_SEARCH_TIMEOUT,
    max_results: int = DEFAULT_WEB_SEARCH_MAX_RESULTS,
) -> Tuple[List[Dict[str, Any]], List[str], str]:
    text = str(message or "").strip()
    recent_user_messages = [
        str(item.get("content", ""))
        for item in list(history or [])[-6:]
        if str(item.get("role", "")).strip().lower() == "user"
    ]
    recent_weather_context = any(_looks_like_weather_query(item) for item in recent_user_messages)
    if _looks_like_weather_query(text) or (
        _looks_like_weather_followup(text) and recent_weather_context
    ):
        return [], [], ""

    recent_search_context = any(_looks_like_search_query(item) for item in recent_user_messages)
    if not (_looks_like_search_query(text) or (_looks_like_search_followup(text) and recent_search_context)):
        return [], [], ""

    query = _extract_search_query(text, history)
    if len(query) < 2:
        return [], ["웹 검색 질의를 정리하지 못했습니다."], ""

    try:
        raw_results = _search_duckduckgo_html(query, timeout=timeout)
    except Exception:
        return [], [f"웹 검색 중 오류가 발생했습니다: {query}"], ""

    if not raw_results:
        return [], [f"웹 검색 결과를 찾지 못했습니다: {query}"], ""

    warnings: List[str] = []
    evidence_items: List[EvidenceItem] = []
    for result in raw_results[: max(1, max_results)]:
        item, warning = _search_result_to_evidence(
            query,
            result,
            timeout=max(3, timeout),
        )
        evidence_items.append(item)
        if warning and warning not in warnings:
            warnings.append(warning)

    block = evidence_to_prompt_block(evidence_items, max_chars=1600)
    return [item.to_dict() for item in evidence_items], warnings, block
