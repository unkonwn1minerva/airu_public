"""Simple local auth/session storage for AIRU web."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from airu.paths import auth_sessions_path, auth_users_path

USERNAME_RE = re.compile(r"^[\w.-]{3,40}$", re.UNICODE)
PASSWORD_MIN_LEN = 6
PBKDF2_ITERATIONS = 240000
AUTH_SESSION_TTL_SECONDS = max(3600, int(os.getenv("AIRU_AUTH_SESSION_TTL_SECONDS", "2592000")))


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _now_iso() -> str:
    return _now().isoformat()


def _load_json(path, default: Dict[str, Any]) -> Dict[str, Any]:
    if not path.is_file():
        return dict(default)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return dict(default)
    if not isinstance(payload, dict):
        return dict(default)
    return payload


def _save_json(path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _normalize_username(username: str) -> tuple[str, str]:
    clean = str(username or "").strip()
    if not USERNAME_RE.fullmatch(clean):
        raise ValueError("username must be 3-40 chars using letters, numbers, _, -, .")
    return clean.casefold(), clean


def _validate_password(password: str) -> str:
    clean = str(password or "")
    if len(clean) < PASSWORD_MIN_LEN:
        raise ValueError(f"password must be at least {PASSWORD_MIN_LEN} characters")
    return clean


def _hash_password(password: str, *, salt_hex: str | None = None) -> Dict[str, Any]:
    salt = bytes.fromhex(salt_hex) if salt_hex else secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        PBKDF2_ITERATIONS,
    )
    return {
        "algo": "pbkdf2_sha256",
        "iterations": PBKDF2_ITERATIONS,
        "salt": salt.hex(),
        "hash": digest.hex(),
    }


def _verify_password(password: str, password_meta: Dict[str, Any]) -> bool:
    if not isinstance(password_meta, dict):
        return False
    if password_meta.get("algo") != "pbkdf2_sha256":
        return False
    salt_hex = str(password_meta.get("salt") or "").strip()
    expected = str(password_meta.get("hash") or "").strip()
    if not salt_hex or not expected:
        return False
    candidate = _hash_password(password, salt_hex=salt_hex)
    return hmac.compare_digest(candidate["hash"], expected)


def _load_users_store() -> Dict[str, Any]:
    payload = _load_json(auth_users_path(), {"users": [], "provider_links": []})
    users = payload.get("users")
    if not isinstance(users, list):
        payload["users"] = []
    provider_links = payload.get("provider_links")
    if not isinstance(provider_links, list):
        payload["provider_links"] = []
    return payload


def _save_users_store(payload: Dict[str, Any]) -> None:
    _save_json(auth_users_path(), payload)


def _load_sessions_store() -> Dict[str, Any]:
    payload = _load_json(auth_sessions_path(), {"sessions": {}})
    sessions = payload.get("sessions")
    if not isinstance(sessions, dict):
        payload["sessions"] = {}
    changed = False
    now = _now()
    for token, record in list(payload["sessions"].items()):
        if not isinstance(record, dict):
            payload["sessions"].pop(token, None)
            changed = True
            continue
        expires_at = str(record.get("expires_at") or "").strip()
        if not expires_at:
            payload["sessions"].pop(token, None)
            changed = True
            continue
        try:
            parsed = datetime.fromisoformat(expires_at.replace("Z", "+00:00"))
        except ValueError:
            payload["sessions"].pop(token, None)
            changed = True
            continue
        if parsed.astimezone(timezone.utc) <= now:
            payload["sessions"].pop(token, None)
            changed = True
    if changed:
        _save_json(auth_sessions_path(), payload)
    return payload


def _save_sessions_store(payload: Dict[str, Any]) -> None:
    _save_json(auth_sessions_path(), payload)


def _public_user(record: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "id": str(record.get("id") or ""),
        "username": str(record.get("username") or ""),
        "display_name": str(record.get("display_name") or record.get("username") or ""),
        "email": str(record.get("email") or ""),
        "created_at": str(record.get("created_at") or ""),
        "onboarding_complete": bool(record.get("onboarding_complete", False)),
    }


def save_onboarding(user_id: str, data: Dict[str, Any]) -> None:
    """온보딩 설문 결과를 사용자 레코드에 저장하고 JSONL 로그에도 기록한다."""
    payload = _load_users_store()
    record = next(
        (r for r in payload["users"] if isinstance(r, dict) and str(r.get("id") or "") == str(user_id)),
        None,
    )
    if not record:
        raise ValueError("user not found")

    record["onboarding_complete"] = True
    record["onboarding_at"] = _now_iso()
    record["group_tag"] = str(data.get("group_tag") or "")[:80]
    record["age_range"] = str(data.get("age_range") or "")[:20]
    record["gender"] = str(data.get("gender") or "")[:20]
    record["consent_eval"] = bool(data.get("consent_eval", False))
    record["referral_note"] = str(data.get("referral_note") or "")[:500]

    _save_users_store(payload)

    from airu.paths import evals_data_dir
    log_path = evals_data_dir() / "onboarding_log.jsonl"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "user_id": user_id,
        "username": str(record.get("username") or ""),
        "display_name": str(record.get("display_name") or ""),
        "email": str(record.get("email") or ""),
        "group_tag": record["group_tag"],
        "age_range": record["age_range"],
        "gender": record["gender"],
        "consent_eval": record["consent_eval"],
        "referral_note": record["referral_note"],
        "created_at": str(record.get("created_at") or ""),
        "onboarding_at": record["onboarding_at"],
    }
    with log_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _normalize_email(email: str | None) -> str:
    return str(email or "").strip().casefold()


def _username_base(text: str, fallback: str = "user") -> str:
    clean = []
    for ch in str(text or "").strip():
        if ch.isalnum() or ch in {"_", "-", "."}:
            clean.append(ch.lower())
        elif ch in {" ", "@", "+"}:
            clean.append("_")
    base = "".join(clean).strip("_.-")
    if not base:
        base = fallback
    return base[:32]


def _unique_username(payload: Dict[str, Any], base: str) -> str:
    existing = {
        str(record.get("username_key") or "")
        for record in payload.get("users", [])
        if isinstance(record, dict)
    }
    attempt = base
    idx = 1
    while attempt.casefold() in existing:
        idx += 1
        suffix = f"_{idx}"
        attempt = f"{base[: max(1, 40 - len(suffix))]}{suffix}"
    return attempt


def find_user_by_username(username: str) -> Optional[Dict[str, Any]]:
    username_key, _ = _normalize_username(username)
    payload = _load_users_store()
    for record in payload["users"]:
        if not isinstance(record, dict):
            continue
        if str(record.get("username_key") or "") == username_key:
            return record
    return None


def find_user_by_id(user_id: str) -> Optional[Dict[str, Any]]:
    payload = _load_users_store()
    for record in payload["users"]:
        if not isinstance(record, dict):
            continue
        if str(record.get("id") or "") == user_id:
            return record
    return None


def find_user_by_email(email: str | None) -> Optional[Dict[str, Any]]:
    email_key = _normalize_email(email)
    if not email_key:
        return None
    payload = _load_users_store()
    for record in payload["users"]:
        if not isinstance(record, dict):
            continue
        if str(record.get("email_key") or "") == email_key:
            return record
    return None


def register_user(username: str, password: str) -> Dict[str, str]:
    username_key, username_display = _normalize_username(username)
    password_clean = _validate_password(password)
    payload = _load_users_store()
    for record in payload["users"]:
        if not isinstance(record, dict):
            continue
        if str(record.get("username_key") or "") == username_key:
            raise ValueError("username already exists")

    record = {
        "id": f"user_{uuid.uuid4().hex[:12]}",
        "username": username_display,
        "username_key": username_key,
        "display_name": username_display,
        "email": "",
        "email_key": "",
        "password": _hash_password(password_clean),
        "auth_methods": ["local"],
        "created_at": _now_iso(),
    }
    payload["users"].append(record)
    _save_users_store(payload)
    return _public_user(record)


def authenticate_user(username: str, password: str) -> Dict[str, str]:
    password_clean = _validate_password(password)
    record = find_user_by_username(username)
    if not record or not _verify_password(password_clean, record.get("password", {})):
        raise ValueError("invalid username or password")
    return _public_user(record)


def link_oauth_user(
    *,
    provider: str,
    subject: str,
    email: str,
    display_name: str,
    email_verified: bool,
) -> Dict[str, str]:
    provider_clean = str(provider or "").strip().lower()
    subject_clean = str(subject or "").strip()
    if not provider_clean or not subject_clean:
        raise ValueError("invalid oauth identity")

    payload = _load_users_store()
    for link in payload["provider_links"]:
        if not isinstance(link, dict):
            continue
        if str(link.get("provider") or "") == provider_clean and str(link.get("subject") or "") == subject_clean:
            user = next(
                (
                    record
                    for record in payload["users"]
                    if isinstance(record, dict) and str(record.get("id") or "") == str(link.get("user_id") or "")
                ),
                None,
            )
            if user:
                return _public_user(user)

    email_key = _normalize_email(email if email_verified else "")
    user = None
    if email_key:
        for record in payload["users"]:
            if not isinstance(record, dict):
                continue
            if str(record.get("email_key") or "") == email_key:
                user = record
                break

    if user is None:
        raw_base = email.split("@", 1)[0] if email_key else (display_name or provider_clean)
        username = _unique_username(payload, _username_base(raw_base, fallback=provider_clean))
        user = {
            "id": f"user_{uuid.uuid4().hex[:12]}",
            "username": username,
            "username_key": username.casefold(),
            "display_name": (display_name or username)[:120],
            "email": email if email_key else "",
            "email_key": email_key,
            "password": None,
            "auth_methods": [provider_clean],
            "created_at": _now_iso(),
        }
        payload["users"].append(user)
    else:
        methods = user.get("auth_methods", [])
        if not isinstance(methods, list):
            methods = []
        if provider_clean not in methods:
            methods.append(provider_clean)
        user["auth_methods"] = methods
        if display_name and not str(user.get("display_name") or "").strip():
            user["display_name"] = display_name[:120]
        if email_key and not str(user.get("email_key") or "").strip():
            user["email"] = email
            user["email_key"] = email_key

    payload["provider_links"].append(
        {
            "provider": provider_clean,
            "subject": subject_clean,
            "user_id": user["id"],
            "email": email,
            "email_verified": bool(email_verified),
            "created_at": _now_iso(),
        }
    )
    _save_users_store(payload)
    return _public_user(user)


def create_session(user: Dict[str, str]) -> str:
    sessions = _load_sessions_store()
    token = secrets.token_urlsafe(32)
    expires_at = (_now() + timedelta(seconds=AUTH_SESSION_TTL_SECONDS)).isoformat()
    sessions["sessions"][token] = {
        "user_id": user["id"],
        "username": user["username"],
        "created_at": _now_iso(),
        "expires_at": expires_at,
    }
    _save_sessions_store(sessions)
    return token


def get_session_user(session_token: str | None) -> Optional[Dict[str, str]]:
    token = str(session_token or "").strip()
    if not token:
        return None
    sessions = _load_sessions_store()
    record = sessions["sessions"].get(token)
    if not isinstance(record, dict):
        return None
    user = find_user_by_id(str(record.get("user_id") or ""))
    if not user:
        sessions["sessions"].pop(token, None)
        _save_sessions_store(sessions)
        return None
    return _public_user(user)


def delete_session(session_token: str | None) -> None:
    token = str(session_token or "").strip()
    if not token:
        return
    sessions = _load_sessions_store()
    if token in sessions["sessions"]:
        sessions["sessions"].pop(token, None)
        _save_sessions_store(sessions)
