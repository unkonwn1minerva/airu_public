"""Helpers for extracting supported content types from chat requests."""

import re
from typing import Iterable, List

_URL_RE = re.compile(r"https?://[^\s<>\"]+")
_TRAILING_PUNCT = ".,!?;:')]}\""


def _trim_url(url: str) -> str:
    cleaned = str(url or "").strip()
    while cleaned and cleaned[-1] in _TRAILING_PUNCT:
        cleaned = cleaned[:-1]
    return cleaned


def extract_urls(text: str) -> List[str]:
    urls: List[str] = []
    seen = set()
    for match in _URL_RE.finditer(str(text or "")):
        url = _trim_url(match.group(0))
        if not url or url in seen:
            continue
        seen.add(url)
        urls.append(url)
    return urls


def collect_request_urls(message: str, attachments: Iterable[str] | None = None) -> List[str]:
    urls = extract_urls(message)
    seen = set(urls)
    for item in attachments or []:
        for url in extract_urls(str(item or "")):
            if url in seen:
                continue
            seen.add(url)
            urls.append(url)
    return urls
