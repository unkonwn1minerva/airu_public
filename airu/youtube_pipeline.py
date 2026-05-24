"""YouTube-specific preview extraction for AIRU."""

import json
from typing import Optional, Tuple
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, quote, urlparse
import urllib.request

from airu.evidence import EvidenceItem
from airu.link_fetchers import DEFAULT_FETCH_TIMEOUT, USER_AGENT, fetch_link_evidence


def is_youtube_url(url: str) -> bool:
    host = urlparse(str(url or "").strip()).netloc.lower()
    return host in {
        "youtube.com",
        "www.youtube.com",
        "m.youtube.com",
        "youtu.be",
        "www.youtu.be",
    }


def extract_video_id(url: str) -> str:
    parsed = urlparse(str(url or "").strip())
    host = parsed.netloc.lower()
    if host in {"youtu.be", "www.youtu.be"}:
        return parsed.path.strip("/").split("/", 1)[0]
    if parsed.path == "/watch":
        return parse_qs(parsed.query).get("v", [""])[0]
    if parsed.path.startswith("/shorts/") or parsed.path.startswith("/embed/"):
        return parsed.path.strip("/").split("/", 1)[1]
    return ""


def _fetch_oembed(url: str, timeout: int) -> Tuple[str, str]:
    endpoint = "https://www.youtube.com/oembed?url=" + quote(url, safe="") + "&format=json"
    req = urllib.request.Request(endpoint, headers={"User-Agent": USER_AGENT}, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except (HTTPError, URLError, json.JSONDecodeError):
        return "", ""
    return str(payload.get("title", "")).strip(), str(payload.get("author_name", "")).strip()


def analyze_youtube_url(url: str, timeout: int = DEFAULT_FETCH_TIMEOUT) -> Tuple[Optional[EvidenceItem], Optional[str]]:
    video_id = extract_video_id(url)
    base_item, warning = fetch_link_evidence(url, timeout=timeout)
    title, author = _fetch_oembed(url, timeout=timeout)

    if not base_item and not title and not author:
        return None, warning or f"YouTube 링크 분석 실패: {url}"

    snippets = list(base_item.snippets if base_item else [])
    summary = base_item.summary if base_item else ""
    if author:
        author_line = f"YouTube creator: {author}"
        if author_line not in snippets:
            snippets.insert(0, author_line)
        if not summary:
            summary = author_line

    item = EvidenceItem(
        type="youtube",
        source_url=url,
        title=title or (base_item.title if base_item else "YouTube"),
        summary=summary or "YouTube 링크 메타데이터를 추출했습니다.",
        snippets=snippets[:3],
        confidence=0.5 if base_item else 0.35,
        meta={
            "video_id": video_id,
            "author_name": author,
        },
    )
    return item, warning
