"""Server-side workspace storage for the AIRU web client."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from airu.core import sanitize_chat_text
from airu.paths import web_workspace_path

MAX_FOLDERS = 200
MAX_CHATS = 500
MAX_MESSAGES_PER_CHAT = 400
MAX_TEXT_LEN = 8000
MAX_SNIPPETS = 5
MAX_WARNINGS = 10


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _clean_text(value: Any, *, default: str = "", max_len: int = 120) -> str:
    text = sanitize_chat_text(value or "")
    if not text:
        return default
    return text[:max_len]


def _clean_optional_id(value: Any, *, prefix: str) -> str | None:
    text = str(value or "").strip()
    if not text:
        return None
    return text[:120] if text.startswith(prefix) else text[:120]


def _clean_iso(value: Any, fallback: str) -> str:
    text = str(value or "").strip()
    if not text:
        return fallback
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return fallback
    return parsed.astimezone(timezone.utc).isoformat()


def _sanitize_evidence(items: Any) -> List[Dict[str, Any]]:
    result: List[Dict[str, Any]] = []
    if not isinstance(items, list):
        return result
    for item in items[:10]:
        if not isinstance(item, dict):
            continue
        snippets = item.get("snippets", [])
        clean_snippets = []
        if isinstance(snippets, list):
            for snippet in snippets[:MAX_SNIPPETS]:
                clean = _clean_text(snippet, max_len=300)
                if clean:
                    clean_snippets.append(clean)
        result.append(
            {
                "type": _clean_text(item.get("type"), max_len=40),
                "title": _clean_text(item.get("title"), max_len=160),
                "source_url": str(item.get("source_url", "")).strip()[:500],
                "summary": _clean_text(item.get("summary"), max_len=1200),
                "snippets": clean_snippets,
            }
        )
    return result


def _sanitize_warnings(items: Any) -> List[str]:
    if not isinstance(items, list):
        return []
    result = []
    for item in items[:MAX_WARNINGS]:
        clean = _clean_text(item, max_len=300)
        if clean:
            result.append(clean)
    return result


def _sanitize_message(item: Any, *, fallback_ts: str) -> Dict[str, Any] | None:
    if not isinstance(item, dict):
        return None
    if bool(item.get("pending")):
        return None
    role = str(item.get("role", "")).strip().lower()
    if role not in {"user", "assistant"}:
        return None
    text = _clean_text(item.get("text"), max_len=MAX_TEXT_LEN)
    if not text:
        return None
    return {
        "id": str(item.get("id") or "")[:120] or None,
        "role": role,
        "text": text,
        "ts": _clean_iso(item.get("ts"), fallback_ts),
        "pending": False,
        "evidence": _sanitize_evidence(item.get("evidence")),
        "warnings": _sanitize_warnings(item.get("warnings")),
    }


def _sanitize_folder(item: Any, *, fallback_ts: str) -> Dict[str, Any] | None:
    if not isinstance(item, dict):
        return None
    name = _clean_text(item.get("name"), max_len=80)
    if not name:
        return None
    folder_id = str(item.get("id") or "").strip()[:120] or f"folder_{fallback_ts}"
    return {
        "id": folder_id,
        "name": name,
        "collapsed": bool(item.get("collapsed")),
        "createdAt": _clean_iso(item.get("createdAt"), fallback_ts),
    }


def _sanitize_chat(item: Any, folder_ids: set[str], *, fallback_ts: str) -> Dict[str, Any] | None:
    if not isinstance(item, dict):
        return None
    chat_id = str(item.get("id") or "").strip()[:120] or f"chat_{fallback_ts}"
    title = _clean_text(item.get("title"), default="새 대화", max_len=120)
    created_at = _clean_iso(item.get("createdAt"), fallback_ts)
    updated_at = _clean_iso(item.get("updatedAt"), created_at)
    folder_id = _clean_optional_id(item.get("folderId"), prefix="folder_")
    if folder_id not in folder_ids:
        folder_id = None

    messages: List[Dict[str, Any]] = []
    raw_messages = item.get("messages", [])
    if isinstance(raw_messages, list):
        for raw in raw_messages[-MAX_MESSAGES_PER_CHAT:]:
            clean = _sanitize_message(raw, fallback_ts=updated_at)
            if clean:
                messages.append(clean)

    return {
        "id": chat_id,
        "title": title,
        "folderId": folder_id,
        "sessionId": str(item.get("sessionId") or "").strip()[:120],
        "messages": messages,
        "createdAt": created_at,
        "updatedAt": updated_at,
    }


def default_workspace() -> Dict[str, Any]:
    now = _now_iso()
    return {
        "version": 1,
        "folders": [],
        "chats": [
            {
                "id": f"chat_{int(datetime.now(timezone.utc).timestamp())}",
                "title": "새 대화",
                "folderId": None,
                "sessionId": "",
                "messages": [],
                "createdAt": now,
                "updatedAt": now,
            }
        ],
        "activeChatId": None,
        "updatedAt": now,
    }


def sanitize_workspace(payload: Any) -> Dict[str, Any]:
    base = default_workspace()
    now = base["updatedAt"]
    if not isinstance(payload, dict):
        base["activeChatId"] = base["chats"][0]["id"]
        return base

    folders: List[Dict[str, Any]] = []
    folder_ids: set[str] = set()
    raw_folders = payload.get("folders", [])
    if isinstance(raw_folders, list):
        for item in raw_folders[:MAX_FOLDERS]:
            clean = _sanitize_folder(item, fallback_ts=now)
            if not clean or clean["id"] in folder_ids:
                continue
            folder_ids.add(clean["id"])
            folders.append(clean)

    chats: List[Dict[str, Any]] = []
    chat_ids: set[str] = set()
    raw_chats = payload.get("chats", [])
    if isinstance(raw_chats, list):
        for item in raw_chats[:MAX_CHATS]:
            clean = _sanitize_chat(item, folder_ids, fallback_ts=now)
            if not clean or clean["id"] in chat_ids:
                continue
            chat_ids.add(clean["id"])
            chats.append(clean)

    if not chats:
        chats = base["chats"]

    active_chat_id = str(payload.get("activeChatId") or "").strip()
    if active_chat_id not in {chat["id"] for chat in chats}:
        active_chat_id = chats[0]["id"]

    latest_updated_at = str(payload.get("updatedAt") or "").strip()
    latest_updated_at = _clean_iso(latest_updated_at, max(chat["updatedAt"] for chat in chats))

    return {
        "version": 1,
        "folders": folders,
        "chats": chats,
        "activeChatId": active_chat_id,
        "updatedAt": latest_updated_at,
    }


def load_workspace(path: Path | None = None) -> Dict[str, Any]:
    target = path or web_workspace_path()
    if not target.is_file():
        return sanitize_workspace({})
    try:
        payload = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return sanitize_workspace({})
    return sanitize_workspace(payload)


def save_workspace(payload: Any, path: Path | None = None) -> Dict[str, Any]:
    target = path or web_workspace_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    clean = sanitize_workspace(payload)
    clean["updatedAt"] = _now_iso()
    target.write_text(
        json.dumps(clean, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return clean
