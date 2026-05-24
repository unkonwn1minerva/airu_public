"""Basic link preview extraction for AIRU web chat."""

from html.parser import HTMLParser
from typing import Dict, List, Optional, Tuple
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
import urllib.request

from airu.evidence import EvidenceItem

DEFAULT_FETCH_TIMEOUT = 8
MAX_FETCH_BYTES = 200_000
USER_AGENT = "AIRU/1.0 (+https://airuchat.com)"


def _compact(text: str, max_chars: int) -> str:
    value = " ".join(str(text or "").split()).strip()
    if len(value) <= max_chars:
        return value
    return value[: max(10, max_chars - 3)].rstrip() + "..."


class _PreviewHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.in_title = False
        self.skip_depth = 0
        self.title_chunks: List[str] = []
        self.meta: Dict[str, str] = {}
        self.text_chunks: List[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        tag = tag.lower()
        attr_map = {str(k).lower(): str(v) for k, v in attrs}
        if tag == "title":
            self.in_title = True
            return
        if tag in {"script", "style", "noscript"}:
            self.skip_depth += 1
            return
        if tag != "meta":
            return

        key = (attr_map.get("property") or attr_map.get("name") or "").lower()
        content = attr_map.get("content", "").strip()
        if key and content:
            self.meta[key] = content

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag == "title":
            self.in_title = False
        elif tag in {"script", "style", "noscript"} and self.skip_depth > 0:
            self.skip_depth -= 1

    def handle_data(self, data: str) -> None:
        text = _compact(data, 240)
        if not text:
            return
        if self.in_title:
            self.title_chunks.append(text)
            return
        if self.skip_depth > 0:
            return
        if len(self.text_chunks) < 40:
            self.text_chunks.append(text)


def _decode_body(data: bytes, charset: str) -> str:
    try:
        return data.decode(charset, errors="replace")
    except LookupError:
        return data.decode("utf-8", errors="replace")


def _extract_preview(html: str) -> Tuple[str, str, List[str]]:
    parser = _PreviewHTMLParser()
    parser.feed(html)

    title = (
        parser.meta.get("og:title")
        or parser.meta.get("twitter:title")
        or " ".join(parser.title_chunks)
    )
    description = (
        parser.meta.get("og:description")
        or parser.meta.get("twitter:description")
        or parser.meta.get("description")
        or ""
    )

    snippets: List[str] = []
    if description:
        snippets.append(_compact(description, 320))
    for chunk in parser.text_chunks:
        compacted = _compact(chunk, 220)
        if not compacted:
            continue
        if compacted == _compact(title, 220):
            continue
        if compacted in snippets:
            continue
        snippets.append(compacted)
        if len(snippets) >= 3:
            break

    summary = snippets[0] if snippets else _compact(title, 220)
    return _compact(title, 180), _compact(summary, 320), snippets


def fetch_link_evidence(url: str, timeout: int = DEFAULT_FETCH_TIMEOUT) -> Tuple[Optional[EvidenceItem], Optional[str]]:
    parsed = urlparse(str(url or "").strip())
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None, f"지원하지 않는 URL 형식이라 분석을 건너뒀습니다: {url}"

    req = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT},
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            final_url = resp.geturl()
            content_type = str(resp.headers.get("Content-Type", "")).lower()
            charset = resp.headers.get_content_charset() or "utf-8"
            raw = resp.read(MAX_FETCH_BYTES)
    except HTTPError as exc:
        return None, f"링크 분석 실패 ({exc.code}): {url}"
    except URLError:
        return None, f"링크 분석 실패 (network): {url}"
    except ValueError:
        return None, f"링크 분석 실패 (invalid url): {url}"

    if "html" not in content_type:
        item = EvidenceItem(
            type="web",
            source_url=final_url,
            title=parsed.netloc,
            summary=f"HTML 문서가 아닌 링크입니다. content-type={content_type or 'unknown'}",
            snippets=[],
            confidence=0.2,
            meta={"content_type": content_type or "unknown"},
        )
        return item, None

    html = _decode_body(raw, charset)
    title, summary, snippets = _extract_preview(html)
    item = EvidenceItem(
        type="web",
        source_url=final_url,
        title=title or parsed.netloc,
        summary=summary or parsed.netloc,
        snippets=snippets[:3],
        confidence=0.55 if snippets else 0.35,
        meta={"host": parsed.netloc},
    )
    return item, None
