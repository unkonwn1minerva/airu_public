"""Evidence items for link and media analysis."""

from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List


def _compact_text(text: str, max_chars: int) -> str:
    collapsed = " ".join(str(text or "").split()).strip()
    if len(collapsed) <= max_chars:
        return collapsed
    return collapsed[: max(10, max_chars - 3)].rstrip() + "..."


@dataclass
class EvidenceItem:
    type: str
    source_url: str
    title: str = ""
    summary: str = ""
    snippets: List[str] = field(default_factory=list)
    confidence: float = 0.0
    meta: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "type": self.type,
            "source_url": self.source_url,
            "title": self.title,
            "summary": self.summary,
            "snippets": list(self.snippets),
            "confidence": max(0.0, min(1.0, float(self.confidence))),
            "meta": dict(self.meta),
        }


def evidence_to_prompt_block(items: Iterable[EvidenceItem], max_chars: int = 1600) -> str:
    lines: List[str] = []
    for idx, item in enumerate(items, start=1):
        lines.append(f"[evidence {idx}] type={item.type} url={item.source_url}")
        if item.title:
            lines.append("title: " + _compact_text(item.title, 160))
        if item.summary:
            lines.append("summary: " + _compact_text(item.summary, 320))
        for snippet in item.snippets[:2]:
            if snippet:
                lines.append("snippet: " + _compact_text(snippet, 220))

    block = "\n".join(lines).strip()
    if len(block) <= max_chars:
        return block
    return block[: max(20, max_chars - 3)].rstrip() + "..."
