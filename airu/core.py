"""Shared LLM client helpers for AIRU."""

import json
import os
import re
import urllib.request
import urllib.error
from typing import Any, Dict, List, Optional, Tuple

from airu.persona import DEFAULT_PERSONA_ID, get_persona_prompt, normalize_persona_id

try:
    from dotenv import load_dotenv
except ImportError:
    def load_dotenv(*_args, **_kwargs):  # type: ignore
        return False


load_dotenv()

DEFAULT_OLLAMA_MODEL = "qwen2.5:7b-instruct"
DEFAULT_OLLAMA_BASE_URL = "http://localhost:11434"
DEFAULT_LLM_PROVIDER = "ollama"
DEFAULT_OPENAI_COMPAT_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_OPENAI_COMPAT_MODEL = "openai/gpt-4.1-mini"
DEFAULT_OLLAMA_TEMPERATURE = 0.2
DEFAULT_OLLAMA_TOP_P = 0.9
DEFAULT_OPENAI_COMPAT_MAX_TOKENS = 1024
DEFAULT_RETRY_ON_LANGUAGE_VIOLATION = 1

_ROLE_VALUE_RE = re.compile(r"^(system|user|assistant|tool)$")
_LEAKED_TEMPLATE_RE = re.compile(
    r"<\|im_start\|>\s*(user|assistant|system|tool).*$",
    re.IGNORECASE | re.DOTALL,
)
_INLINE_TEMPLATE_RE = re.compile(r"<\|[^>]+?\|>")
_MULTISPACE_RE = re.compile(r"\s+")
_NON_KOREAN_REQUEST_KEYWORDS = (
    "english",
    "영어",
    "chinese",
    "중국어",
    "japanese",
    "일본어",
    "中文",
    "日本語",
    "spanish",
    "español",
    "french",
    "français",
    "german",
    "deutsch",
)
_LANGUAGE_REQUEST_HINTS = (
    "로 말",
    "로 답",
    "로 대답",
    "로 해줘",
    "로 해",
    "translate",
    "번역",
    "speak ",
    "respond ",
)
_KOREAN_ENFORCE_KEYWORDS = (
    "한국어",
    "한글",
    "korean",
    "한국말",
    "중국어 말고",
    "중국어로 말하지",
    "영어 말고",
    "영어로 말하지",
)
_KOREAN_FALLBACK = (
    "죄송해요. 방금 답변 품질이 불안정해서 한국어로 다시 맞추는 중이에요. "
    "같은 질문을 한 번만 다시 보내주세요."
)
_ENGLISH_FALLBACK = (
    "Sorry, the reply quality was unstable just now. "
    "Please send the same question once more and I will answer in English."
)


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def ollama_model() -> str:
    return os.getenv("OLLAMA_MODEL", DEFAULT_OLLAMA_MODEL).strip()


def ollama_base_url() -> str:
    return os.getenv("OLLAMA_BASE_URL", DEFAULT_OLLAMA_BASE_URL).strip().rstrip("/")


def llm_provider() -> str:
    return os.getenv("AIRU_LLM_PROVIDER", DEFAULT_LLM_PROVIDER).strip().lower()


def openai_compat_base_url() -> str:
    return os.getenv(
        "OPENAI_COMPAT_BASE_URL",
        os.getenv("OPENAI_BASE_URL", DEFAULT_OPENAI_COMPAT_BASE_URL),
    ).strip().rstrip("/")


def openai_compat_model() -> str:
    return os.getenv(
        "OPENAI_COMPAT_MODEL",
        os.getenv("OPENAI_MODEL", DEFAULT_OPENAI_COMPAT_MODEL),
    ).strip()


def openai_compat_api_key() -> str:
    return os.getenv(
        "OPENAI_COMPAT_API_KEY",
        os.getenv("OPENAI_API_KEY", ""),
    ).strip()


def ollama_temperature() -> float:
    return _env_float("OLLAMA_TEMPERATURE", DEFAULT_OLLAMA_TEMPERATURE)


def ollama_top_p() -> float:
    return _env_float("OLLAMA_TOP_P", DEFAULT_OLLAMA_TOP_P)


def openai_compat_max_tokens() -> int:
    return max(128, _env_int("OPENAI_COMPAT_MAX_TOKENS", DEFAULT_OPENAI_COMPAT_MAX_TOKENS))


def sanitize_chat_text(text: Any) -> str:
    cleaned = str(text or "").replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    cleaned = _LEAKED_TEMPLATE_RE.sub("", cleaned)
    cleaned = _INLINE_TEMPLATE_RE.sub("", cleaned)

    lines: List[str] = []
    for raw in cleaned.split("\n"):
        line = raw.strip()
        if not line:
            continue
        if line.lower() in ("user", "assistant", "system", "tool"):
            continue
        lines.append(line)
    return "\n".join(lines).strip()


def _sanitize_messages(messages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    sanitized: List[Dict[str, Any]] = []
    for msg in messages:
        role = str(msg.get("role", "")).strip().lower()
        if not _ROLE_VALUE_RE.match(role):
            continue
        content = sanitize_chat_text(msg.get("content", ""))
        if not content:
            continue
        copied = dict(msg)
        copied["role"] = role
        copied["content"] = content
        sanitized.append(copied)
    return sanitized


def _ensure_system_prompt(messages: List[Dict[str, Any]], persona_id: str) -> List[Dict[str, Any]]:
    prepared = [dict(msg) for msg in messages]
    if prepared and prepared[0].get("role") == "system":
        return prepared
    return [{"role": "system", "content": get_persona_prompt(persona_id)}] + prepared


def _contains_hangul(ch: str) -> bool:
    return "\uac00" <= ch <= "\ud7a3"


def _contains_cjk(ch: str) -> bool:
    return "\u4e00" <= ch <= "\u9fff"


def _count_language_chars(text: str) -> Tuple[int, int, int]:
    hangul = 0
    cjk = 0
    alpha = 0
    for ch in text:
        lower = ch.lower()
        if "a" <= lower <= "z":
            alpha += 1
        if _contains_hangul(ch):
            hangul += 1
        elif _contains_cjk(ch):
            cjk += 1
    return hangul, cjk, alpha


def _last_user_message(messages: List[Dict[str, Any]]) -> str:
    for msg in reversed(messages):
        if msg.get("role") == "user":
            return str(msg.get("content", "")).strip().lower()
    return ""


def detect_reply_language(messages: List[Dict[str, Any]]) -> str:
    last_user = _last_user_message(messages)
    if not last_user:
        return "ko"

    if any(keyword in last_user for keyword in _KOREAN_ENFORCE_KEYWORDS):
        return "ko"

    if any(keyword in last_user for keyword in _NON_KOREAN_REQUEST_KEYWORDS):
        if any(hint in last_user for hint in _LANGUAGE_REQUEST_HINTS):
            if "english" in last_user or "영어" in last_user:
                return "en"
            return "non_ko"

    hangul, _cjk, alpha = _count_language_chars(last_user)
    if alpha >= 4 and hangul == 0:
        return "en"
    return "ko"


def should_enforce_korean(messages: List[Dict[str, Any]]) -> bool:
    return detect_reply_language(messages) == "ko"


def assess_response_quality(
    text: str,
    enforce_korean: bool = True,
    target_language: str = "ko",
) -> Dict[str, Any]:
    raw = str(text or "")
    cleaned = sanitize_chat_text(raw)
    template_leak = bool(_INLINE_TEMPLATE_RE.search(raw) or "im_start" in raw.lower())
    hangul, cjk, alpha = _count_language_chars(cleaned)
    normalized = _MULTISPACE_RE.sub(" ", cleaned).strip()
    too_short = len(normalized) < 2

    reasons: List[str] = []
    if template_leak:
        reasons.append("template_token_leak")
    if too_short:
        reasons.append("too_short")

    if enforce_korean and normalized:
        if cjk >= 6 and cjk > max(2, hangul // 3):
            reasons.append("contains_cjk")
        if alpha >= 4 and hangul == 0:
            reasons.append("no_hangul")
        if alpha >= 18 and hangul < max(4, int(alpha * 0.2)):
            reasons.append("hangul_ratio_low")
    elif target_language == "en" and normalized:
        if cjk >= 6 and cjk > max(2, alpha):
            reasons.append("contains_cjk")
        if hangul >= 8 and alpha == 0:
            reasons.append("no_alpha")
        if hangul >= 14 and alpha < max(4, int(hangul * 0.2)):
            reasons.append("alpha_ratio_low")

    return {
        "cleaned": cleaned,
        "is_valid": len(reasons) == 0,
        "reasons": reasons,
        "stats": {"hangul": hangul, "cjk": cjk, "alpha": alpha},
    }


def is_korean_response_acceptable(
    text: str,
    enforce_korean: bool = True,
    target_language: str = "ko",
) -> bool:
    return bool(
        assess_response_quality(
            text,
            enforce_korean=enforce_korean,
            target_language=target_language,
        )["is_valid"]
    )


def _request_ollama(
    payload: Dict[str, Any],
    timeout: int,
) -> str:
    req = urllib.request.Request(
        f"{ollama_base_url()}/api/chat",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        result = json.loads(resp.read().decode("utf-8"))
    return str(result.get("message", {}).get("content", ""))


def _request_openai_compatible(
    payload: Dict[str, Any],
    timeout: int,
) -> str:
    api_key = openai_compat_api_key()
    if not api_key:
        raise RuntimeError(
            "OPENAI_COMPAT_API_KEY (또는 OPENAI_API_KEY) 환경변수가 필요합니다."
        )

    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }
    referer = os.getenv("OPENAI_COMPAT_HTTP_REFERER", "").strip()
    title = os.getenv("OPENAI_COMPAT_APP_TITLE", "AIRU").strip()
    if referer:
        headers["HTTP-Referer"] = referer
    if title:
        headers["X-Title"] = title

    req = urllib.request.Request(
        f"{openai_compat_base_url()}/chat/completions",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers=headers,
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            result = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"OpenAI-compatible API 오류: HTTP {exc.code} {raw}") from exc

    choices = result.get("choices") or []
    if not choices:
        return ""
    message = choices[0].get("message") or {}
    content = message.get("content", "")
    if isinstance(content, list):
        chunks: List[str] = []
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text":
                chunks.append(str(item.get("text", "")))
        return "\n".join(chunks).strip()
    return str(content or "").strip()


def _request_llm(provider: str, payload: Dict[str, Any], timeout: int) -> str:
    if provider in ("ollama", ""):
        return _request_ollama(payload, timeout=timeout)
    if provider in ("openai", "openai_compatible", "openrouter"):
        return _request_openai_compatible(payload, timeout=timeout)
    raise RuntimeError(f"지원하지 않는 AIRU_LLM_PROVIDER: {provider}")


def ask_llm(
    messages: List[Dict[str, Any]],
    persona_id: Optional[str] = None,
    tools: Optional[List[Dict[str, Any]]] = None,
    timeout: int = 120,
    enforce_korean: Optional[bool] = None,
) -> str:
    persona_key = normalize_persona_id(persona_id or DEFAULT_PERSONA_ID)
    cleaned_messages = _sanitize_messages(messages)
    guarded_messages = _ensure_system_prompt(cleaned_messages, persona_key)
    provider = llm_provider()

    target_language = detect_reply_language(guarded_messages)
    if enforce_korean is None:
        enforce_korean = target_language == "ko"

    if target_language == "en":
        guarded_messages = list(guarded_messages) + [
            {
                "role": "system",
                "content": (
                    "The user wants this reply in natural English. "
                    "Answer in English only unless the user explicitly asks to switch languages."
                ),
            }
        ]
    elif enforce_korean:
        guarded_messages = list(guarded_messages) + [
            {
                "role": "system",
                "content": (
                    "이번 답변은 자연스러운 한국어로만 답하세요. "
                    "사용자가 다른 언어를 명시적으로 요청하지 않았다면 한국어를 유지하세요."
                ),
            }
        ]

    if provider in ("ollama", ""):
        payload: Dict[str, Any] = {
            "model": ollama_model(),
            "messages": guarded_messages,
            "stream": False,
            "options": {
                "temperature": ollama_temperature(),
                "top_p": ollama_top_p(),
            },
        }
        if tools:
            payload["tools"] = tools
    else:
        payload = {
            "model": openai_compat_model(),
            "messages": guarded_messages,
            "stream": False,
            "temperature": ollama_temperature(),
            "top_p": ollama_top_p(),
            "max_tokens": openai_compat_max_tokens(),
        }
        if tools:
            payload["tools"] = tools

    raw_reply = _request_llm(provider, payload, timeout=timeout)
    assessment = assess_response_quality(
        raw_reply,
        enforce_korean=enforce_korean,
        target_language=target_language,
    )
    if assessment["is_valid"]:
        return assessment["cleaned"]

    if DEFAULT_RETRY_ON_LANGUAGE_VIOLATION > 0:
        retry_messages = list(guarded_messages)
        if target_language == "en":
            retry_messages.append(
                {
                    "role": "system",
                    "content": (
                        "Important: answer again in natural English only. "
                        "Do not use Korean, Chinese, Japanese, or template tokens like <|...|>."
                    ),
                }
            )
        else:
            retry_messages.append(
                {
                    "role": "system",
                    "content": (
                        "중요: 이번 답변은 반드시 자연스러운 한국어만 사용하세요. "
                        "중국어/일본어/영어 혼합, 템플릿 토큰(<|...|>) 출력은 금지입니다."
                    ),
                }
            )
        retry_payload = dict(payload)
        retry_payload["messages"] = retry_messages
        raw_retry = _request_llm(provider, retry_payload, timeout=timeout)
        retry_assessment = assess_response_quality(
            raw_retry,
            enforce_korean=enforce_korean,
            target_language=target_language,
        )
        if retry_assessment["is_valid"]:
            return retry_assessment["cleaned"]

    if target_language == "en":
        return _ENGLISH_FALLBACK
    if enforce_korean:
        return _KOREAN_FALLBACK
    return assessment["cleaned"]
