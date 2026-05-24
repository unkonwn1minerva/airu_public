"""AIRU 다중 모델 토론 평가 스크립트.

의존성 (pip install):
  anthropic      - Claude API 호출
  openai         - GPT API 호출
  google-generativeai 또는 google-genai - Gemini API 호출
  python-dotenv  - .env 파일 자동 로드 (터미널 수동 설정 불필요)
"""

from __future__ import annotations

import os
import time
from pathlib import Path
from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parent
ENV_CANDIDATES = [
    BASE_DIR / ".env.production",
    BASE_DIR / ".env",
]

# 현재 스크립트 위치를 기준으로 환경파일을 순서대로 읽는다.
# .env.production을 먼저 읽고, 마지막에 .env를 덮어써서 로컬 개발용 값이 최우선이 되게 한다.
loaded_env_files = []
for env_file in ENV_CANDIDATES:
    if env_file.exists():
        # 일부 에디터가 .env를 UTF-8 BOM으로 저장할 수 있으므로
        # 첫 번째 키가 깨지지 않게 utf-8-sig로 읽는다.
        load_dotenv(dotenv_path=env_file, override=True, encoding="utf-8-sig")
        loaded_env_files.append(env_file)

# 어떤 환경파일이 실제로 탐지됐는지 먼저 보여준다.
if loaded_env_files:
    for env_file in loaded_env_files:
        print(f"[OK] 환경파일 발견: {env_file}")
else:
    print(f"[ERROR] 환경파일 없음: {ENV_CANDIDATES[0]}")

# 실제 키 로딩 결과를 확인하는 디버그 출력이다.
anthropic_key_check = os.environ.get("ANTHROPIC_API_KEY")
if anthropic_key_check:
    print(f"[OK] ANTHROPIC_API_KEY 로드됨: {anthropic_key_check[:10]}...")
else:
    print("[ERROR] ANTHROPIC_API_KEY 로드 실패")

openai_key_check = os.environ.get("OPENAI_API_KEY")
if openai_key_check:
    print(f"[OK] OPENAI_API_KEY 로드됨: {openai_key_check[:10]}...")
else:
    print("[ERROR] OPENAI_API_KEY 로드 실패")

gemini_key_check = os.environ.get("GEMINI_API_KEY")
if gemini_key_check:
    print(f"[OK] GEMINI_API_KEY 로드됨: {gemini_key_check[:10]}...")
else:
    print("[ERROR] GEMINI_API_KEY 로드 실패")

import json
import sys
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List

try:
    import anthropic
except ImportError:
    anthropic = None  # type: ignore[assignment]

try:
    from openai import OpenAI
except ImportError:
    OpenAI = None  # type: ignore[assignment,misc]

try:
    from google import genai as google_genai
except ImportError:
    google_genai = None  # type: ignore[assignment]

google_generativeai = None  # type: ignore[assignment]

CLAUDE_MODEL = "claude-opus-4-5"
DEFAULT_GPT_MODEL = "gpt-4o"
DEFAULT_BUDGET_GPT_MODEL = "gpt-4o-mini"
GEMINI_MODEL = "gemini-2.5-flash"
DEFAULT_GEMINI_FALLBACK_MODEL = "gemini-2.0-flash"
MAX_TOKENS = 1000
DEFAULT_OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_ENABLE_CLAUDE_DEBATE = True
DEFAULT_ENABLE_GPT_DEBATE = False
DEFAULT_ENABLE_GEMINI_DEBATE = True
DEFAULT_USE_BUDGET_GPT_MODEL = True
DEFAULT_DEBATE_RUN_MODE = "prototype_test"
DEFAULT_DEBATE_OUTPUT_FILE = "eval_results_prototype.json"
GEMINI_RETRY_DELAY_SECONDS = 2
GEMINI_MAX_ATTEMPTS_PER_MODEL = 2

# AIRU의 기본 철학을 모든 모델 호출에서 공통 기준으로 사용한다.
AIRU_SYSTEM_PROMPT = """
너는 AIRU 프로젝트의 응답 평가 및 합성용 AI다.

AIRU의 성격 철학:
1. 따뜻하되 비위 맞추지 않는다. 공허한 칭찬, 과장된 위로, 빈말은 피한다.
2. 솔직하되 해치지 않는다. 필요한 진실은 말하되, 표현은 세심하고 배려 있게 한다.
3. 현실적이되 절망적으로 몰아가지 않는다. 근거 없는 낙관도, 근거 없는 비관도 피한다.

응답 원칙:
- 사용자의 감정을 가볍게 여기지 않는다.
- 지나치게 냉정하거나 설교조가 되지 않는다.
- 문제를 축소하지도, 과장하지도 않는다.
- 가능하면 짧고 구체적인 다음 행동이나 관점을 제안한다.
- 사용자가 한국어로 말하면 자연스러운 한국어로 답한다.
""".strip()

Message = Dict[str, str]
Scenario = Dict[str, str]
DebateHistoryEntry = Dict[str, Any]
DebateCaller = Callable[[List[Message]], str]

_anthropic_client: anthropic.Anthropic | None = None
_openai_client: OpenAI | None = None
_gemini_client: Any | None = None


def _loaded_env_file_text() -> str:
    """디버그용으로 어떤 환경파일을 확인했는지 문자열로 만든다."""
    if not loaded_env_files:
        return str(ENV_CANDIDATES[0])
    return ", ".join(str(path) for path in loaded_env_files)


def _env_flag(name: str, default: bool) -> bool:
    """환경변수의 on/off 값을 불리언으로 읽는다."""
    raw = os.getenv(name, "").strip().lower()
    if not raw:
        return default
    if raw in {"1", "true", "yes", "on"}:
        return True
    if raw in {"0", "false", "no", "off"}:
        return False
    return default


def _claude_enabled() -> bool:
    """Claude 참가 여부를 반환한다."""
    return _env_flag("AIRU_ENABLE_CLAUDE_DEBATE", DEFAULT_ENABLE_CLAUDE_DEBATE)


def _gpt_enabled() -> bool:
    """GPT 참가 여부를 반환한다."""
    return _env_flag("AIRU_ENABLE_GPT_DEBATE", DEFAULT_ENABLE_GPT_DEBATE)


def _gemini_enabled() -> bool:
    """Gemini 참가 여부를 반환한다."""
    return _env_flag("AIRU_ENABLE_GEMINI_DEBATE", DEFAULT_ENABLE_GEMINI_DEBATE)


def _use_budget_gpt_model() -> bool:
    """GPT를 켤 때 비용 절감용 mini 모델을 기본으로 쓸지 반환한다."""
    return _env_flag("AIRU_USE_BUDGET_GPT_MODEL", DEFAULT_USE_BUDGET_GPT_MODEL)


def _get_configured_gpt_model() -> str:
    """환경설정 기준으로 GPT 모델명을 결정한다."""
    explicit_model = os.getenv("AIRU_GPT_MODEL", "").strip()
    if explicit_model:
        return explicit_model
    if _use_budget_gpt_model():
        return DEFAULT_BUDGET_GPT_MODEL
    return DEFAULT_GPT_MODEL


def _get_debate_run_mode() -> str:
    """토론 결과가 어떤 용도인지 명확히 표시한다."""
    return os.getenv("AIRU_DEBATE_RUN_MODE", DEFAULT_DEBATE_RUN_MODE).strip() or DEFAULT_DEBATE_RUN_MODE


def _get_debate_output_file() -> str:
    """프로토타입 결과를 운영 결과와 섞지 않도록 저장 파일명을 분리한다."""
    return os.getenv("AIRU_DEBATE_OUTPUT_FILE", DEFAULT_DEBATE_OUTPUT_FILE).strip() or DEFAULT_DEBATE_OUTPUT_FILE


def _get_gemini_model_candidates() -> List[str]:
    """Gemini 기본 모델과 fallback 모델 후보를 순서대로 반환한다."""
    primary_model = os.getenv("AIRU_GEMINI_MODEL", "").strip() or GEMINI_MODEL
    fallback_model = (
        os.getenv("AIRU_GEMINI_FALLBACK_MODEL", "").strip()
        or DEFAULT_GEMINI_FALLBACK_MODEL
    )

    candidates: List[str] = []
    for model_name in (primary_model, fallback_model):
        if model_name and model_name not in candidates:
            candidates.append(model_name)
    return candidates


def validate_required_api_keys() -> None:
    """실행 전에 필수 API 키 존재 여부를 한 번에 확인한다."""
    missing_keys: List[str] = []
    if _claude_enabled() and not os.getenv("ANTHROPIC_API_KEY", "").strip():
        missing_keys.append("ANTHROPIC_API_KEY")
    if _gpt_enabled() and not (
        os.getenv("OPENAI_API_KEY", "").strip()
        or os.getenv("OPENAI_COMPAT_API_KEY", "").strip()
    ):
        missing_keys.append("OPENAI_API_KEY 또는 OPENAI_COMPAT_API_KEY")
    if _gemini_enabled() and not os.getenv("GEMINI_API_KEY", "").strip():
        missing_keys.append("GEMINI_API_KEY")

    if missing_keys:
        missing_text = ", ".join(missing_keys)
        raise RuntimeError(
            f"필수 API 키가 없습니다: {missing_text}. "
            f"확인한 환경파일: {_loaded_env_file_text()}"
        )


def _get_openai_api_key() -> str:
    """OpenAI 계열 호출에 사용할 키를 우선순위대로 선택한다."""
    for env_name in ("OPENAI_API_KEY", "OPENAI_COMPAT_API_KEY"):
        value = os.getenv(env_name, "").strip()
        if value:
            return value
    raise RuntimeError(
        "OPENAI_API_KEY 또는 OPENAI_COMPAT_API_KEY 환경변수가 필요합니다."
    )


def _looks_like_openrouter_key(api_key: str) -> bool:
    """OpenRouter 키 형식을 간단히 감지한다."""
    return api_key.startswith("sk-or-v1")


def _get_openai_base_url(api_key: str) -> str | None:
    """직접 OpenAI 또는 OpenAI-compatible 엔드포인트를 결정한다."""
    explicit_base_url = os.getenv("OPENAI_BASE_URL", "").strip()
    if explicit_base_url:
        return explicit_base_url.rstrip("/")

    compat_base_url = os.getenv("OPENAI_COMPAT_BASE_URL", "").strip()
    if compat_base_url and _looks_like_openrouter_key(api_key):
        return compat_base_url.rstrip("/")

    if _looks_like_openrouter_key(api_key):
        return DEFAULT_OPENROUTER_BASE_URL

    return None


def _get_openai_default_headers(base_url: str | None) -> Dict[str, str] | None:
    """OpenRouter를 쓸 때만 선택 헤더를 붙인다."""
    if not base_url or "openrouter.ai" not in base_url.lower():
        return None

    headers: Dict[str, str] = {}
    referer = os.getenv("OPENAI_COMPAT_HTTP_REFERER", "").strip()
    title = os.getenv("OPENAI_COMPAT_APP_TITLE", "").strip() or "AIRU"

    if referer:
        headers["HTTP-Referer"] = referer
    if title:
        headers["X-Title"] = title

    return headers or None


def _get_gpt_model_name(base_url: str | None) -> str:
    """OpenRouter에서는 provider prefix가 붙은 모델명을 사용한다."""
    configured_model = _get_configured_gpt_model()
    if base_url and "openrouter.ai" in base_url.lower():
        if "/" not in configured_model:
            return f"openai/{configured_model}"
    return configured_model


def _require_env(name: str) -> str:
    """필수 환경변수를 읽고, 없으면 즉시 명확한 오류를 낸다."""
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"{name} 환경변수가 필요합니다.")
    return value


def _get_gemini_api_key() -> str:
    """Gemini 호출에 사용할 API 키를 읽는다."""
    return _require_env("GEMINI_API_KEY")


def _get_anthropic_client() -> anthropic.Anthropic:
    """Anthropic 클라이언트를 지연 생성해 재사용한다."""
    global _anthropic_client
    if anthropic is None:
        raise RuntimeError("anthropic 패키지가 설치되어 있지 않습니다. `pip install anthropic`가 필요합니다.")
    if _anthropic_client is None:
        _anthropic_client = anthropic.Anthropic(
            api_key=_require_env("ANTHROPIC_API_KEY")
        )
    return _anthropic_client


def _get_openai_client() -> OpenAI:
    """OpenAI 클라이언트를 지연 생성해 재사용한다."""
    global _openai_client
    if OpenAI is None:
        raise RuntimeError("openai 패키지가 설치되어 있지 않습니다. `pip install openai`가 필요합니다.")
    if _openai_client is None:
        api_key = _get_openai_api_key()
        base_url = _get_openai_base_url(api_key)
        default_headers = _get_openai_default_headers(base_url)

        client_kwargs: Dict[str, Any] = {
            "api_key": api_key,
        }
        if base_url:
            client_kwargs["base_url"] = base_url
        if default_headers:
            client_kwargs["default_headers"] = default_headers

        _openai_client = OpenAI(**client_kwargs)
    return _openai_client


def _get_gemini_client() -> Any:
    """설치된 SDK 종류에 따라 Gemini 클라이언트를 준비한다."""
    global _gemini_client
    global google_generativeai
    api_key = _get_gemini_api_key()

    if google_genai is not None:
        if _gemini_client is None:
            _gemini_client = google_genai.Client(api_key=api_key)
        return _gemini_client

    if google_generativeai is None:
        try:
            import google.generativeai as google_generativeai_module
        except ImportError as exc:
            raise RuntimeError(
                "Gemini SDK가 설치되어 있지 않습니다. "
                "`pip install google-generativeai` 또는 `pip install google-genai`가 필요합니다."
            ) from exc
        google_generativeai = google_generativeai_module

    if google_generativeai is not None:
        if _gemini_client is None:
            google_generativeai.configure(api_key=api_key)
            _gemini_client = google_generativeai.GenerativeModel(
                GEMINI_MODEL,
                system_instruction=AIRU_SYSTEM_PROMPT,
            )
        return _gemini_client

    raise RuntimeError("Gemini 클라이언트 초기화에 실패했습니다.")


def _normalize_messages(messages: List[Message]) -> List[Message]:
    """역할과 내용을 문자열로 정리하고 빈 메시지는 제거한다."""
    normalized: List[Message] = []
    for message in messages:
        role = str(message.get("role", "")).strip()
        content = str(message.get("content", "")).strip()
        if not role or not content:
            continue
        normalized.append({"role": role, "content": content})

    if not normalized:
        raise ValueError("최소 한 개 이상의 메시지가 필요합니다.")
    return normalized


def _prepare_claude_request(messages: List[Message]) -> tuple[str, List[Message]]:
    """Anthropic 형식에 맞게 system과 대화 메시지를 분리한다."""
    normalized = _normalize_messages(messages)
    extra_system_prompts = [
        msg["content"] for msg in normalized if msg["role"] == "system"
    ]
    system_prompt = AIRU_SYSTEM_PROMPT
    if extra_system_prompts:
        system_prompt = (
            f"{AIRU_SYSTEM_PROMPT}\n\n추가 지침:\n" + "\n\n".join(extra_system_prompts)
        )

    chat_messages = [
        {"role": msg["role"], "content": msg["content"]}
        for msg in normalized
        if msg["role"] in {"user", "assistant"}
    ]
    if not chat_messages:
        raise ValueError("Claude 호출에는 user/assistant 메시지가 필요합니다.")

    return system_prompt, chat_messages


def _extract_claude_text(response: Any) -> str:
    """Claude 응답 블록에서 텍스트만 추출한다."""
    parts: List[str] = []
    for block in getattr(response, "content", []):
        if getattr(block, "type", None) == "text":
            parts.append(str(getattr(block, "text", "")).strip())
    text = "\n".join(part for part in parts if part).strip()
    if not text:
        raise RuntimeError("Claude 응답이 비어 있습니다.")
    return text


def _extract_gpt_text(response: Any) -> str:
    """OpenAI chat completion 응답에서 텍스트를 추출한다."""
    choices = getattr(response, "choices", None) or []
    if not choices:
        raise RuntimeError("GPT 응답 choices가 비어 있습니다.")

    content = getattr(choices[0].message, "content", "")
    if isinstance(content, str):
        text = content.strip()
    elif isinstance(content, list):
        parts: List[str] = []
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text":
                parts.append(str(item.get("text", "")).strip())
            elif hasattr(item, "text"):
                parts.append(str(getattr(item, "text", "")).strip())
        text = "\n".join(part for part in parts if part).strip()
    else:
        text = str(content or "").strip()

    if not text:
        raise RuntimeError("GPT 응답이 비어 있습니다.")
    return text


def _serialize_messages_for_gemini(messages: List[Message]) -> str:
    """Gemini용으로 시스템 지침과 대화 내용을 하나의 텍스트 프롬프트로 직렬화한다."""
    normalized = _normalize_messages(messages)
    extra_system_prompts = [
        msg["content"] for msg in normalized if msg["role"] == "system"
    ]
    chat_messages = [
        msg for msg in normalized if msg["role"] in {"user", "assistant"}
    ]
    if not chat_messages:
        raise ValueError("Gemini 호출에는 user/assistant 메시지가 필요합니다.")

    lines: List[str] = [AIRU_SYSTEM_PROMPT]
    if extra_system_prompts:
        lines.append("추가 지침:")
        lines.extend(extra_system_prompts)

    lines.append("")
    lines.append("대화 기록:")
    for message in chat_messages:
        speaker = "USER" if message["role"] == "user" else "ASSISTANT"
        lines.append(f"[{speaker}]")
        lines.append(message["content"])
        lines.append("")

    lines.append("위 대화를 바탕으로 다음 ASSISTANT 답변만 출력하세요.")
    return "\n".join(lines).strip()


def _extract_gemini_text(response: Any) -> str:
    """Gemini 응답 객체에서 텍스트를 추출한다."""
    text = str(getattr(response, "text", "") or "").strip()
    if text:
        return text

    candidates = getattr(response, "candidates", None) or []
    parts: List[str] = []
    for candidate in candidates:
        content = getattr(candidate, "content", None)
        if content is None:
            continue
        for part in getattr(content, "parts", []) or []:
            candidate_text = getattr(part, "text", None)
            if candidate_text:
                parts.append(str(candidate_text).strip())

    text = "\n".join(part for part in parts if part).strip()
    if not text:
        raise RuntimeError("Gemini 응답이 비어 있습니다.")
    return text


def _is_retryable_gemini_error(exc: Exception) -> bool:
    """Gemini의 일시적 장애인지 판단한다."""
    status_code = getattr(exc, "status_code", None)
    if status_code in {429, 500, 502, 503, 504}:
        return True

    message = str(exc).upper()
    retry_markers = (
        "UNAVAILABLE",
        "RESOURCE_EXHAUSTED",
        "TOO MANY REQUESTS",
        "RATE LIMIT",
        "503",
        "504",
    )
    return any(marker in message for marker in retry_markers)


def _build_debate_participants() -> List[Dict[str, Any]]:
    """현재 설정 기준으로 토론 참가자 목록을 만든다."""
    participants: List[Dict[str, Any]] = []

    if _claude_enabled():
        participants.append({"name": "claude", "caller": call_claude})
    if _gpt_enabled():
        participants.append({"name": "gpt", "caller": call_gpt})
    if _gemini_enabled():
        participants.append({"name": "gemini", "caller": call_gemini})

    if len(participants) < 2:
        raise RuntimeError(
            "토론에는 최소 두 개 이상의 활성 참가자가 필요합니다. "
            "AIRU_ENABLE_*_DEBATE 설정을 확인하세요."
        )

    return participants


def _get_judge_caller(participants: List[Dict[str, Any]]) -> DebateCaller:
    """수렴 판정을 맡길 모델을 선택한다. 기본은 Claude다."""
    for participant in participants:
        if participant["name"] == "claude":
            return participant["caller"]
    return participants[0]["caller"]


def _get_judge_name(
    participants: List[Dict[str, Any]],
    judge_caller: DebateCaller,
) -> str:
    """판정 모델의 이름을 반환한다."""
    for participant in participants:
        if participant["caller"] is judge_caller:
            return str(participant["name"])
    return str(participants[0]["name"])


def _get_active_model_map(participants: List[Dict[str, Any]]) -> Dict[str, str]:
    """현재 활성 참가자의 실제 모델명을 반환한다."""
    model_map: Dict[str, str] = {}
    for participant in participants:
        name = str(participant["name"])
        if name == "claude":
            model_map[name] = CLAUDE_MODEL
        elif name == "gpt":
            model_map[name] = _get_gpt_model_name(
                _get_openai_base_url(_get_openai_api_key())
            )
        elif name == "gemini":
            model_map[name] = GEMINI_MODEL
    return model_map


def call_claude(messages: List[Message]) -> str:
    """AIRU 철학을 system prompt로 넣어 Claude Opus를 호출한다."""
    system_prompt, chat_messages = _prepare_claude_request(messages)
    client = _get_anthropic_client()
    response = client.messages.create(
        model=CLAUDE_MODEL,
        max_tokens=MAX_TOKENS,
        system=system_prompt,
        messages=chat_messages,
    )
    return _extract_claude_text(response)


def call_gpt(messages: List[Message]) -> str:
    """AIRU 철학을 맨 앞 system message로 붙여 GPT-4o를 호출한다."""
    normalized = _normalize_messages(messages)
    prepared_messages: List[Message] = [
        {"role": "system", "content": AIRU_SYSTEM_PROMPT},
        *normalized,
    ]

    client = _get_openai_client()
    model_name = _get_gpt_model_name(_get_openai_base_url(_get_openai_api_key()))
    response = client.chat.completions.create(
        model=model_name,
        max_tokens=MAX_TOKENS,
        messages=prepared_messages,
    )
    return _extract_gpt_text(response)


def call_gemini(messages: List[Message]) -> str:
    """AIRU 철학을 유지하며 Gemini를 호출한다."""
    prompt_text = _serialize_messages_for_gemini(messages)
    client = _get_gemini_client()
    candidate_models = _get_gemini_model_candidates()
    last_error: Exception | None = None

    if google_genai is not None and hasattr(client, "models"):
        for model_name in candidate_models:
            for attempt in range(1, GEMINI_MAX_ATTEMPTS_PER_MODEL + 1):
                try:
                    response = client.models.generate_content(
                        model=model_name,
                        contents=prompt_text,
                        config={
                            "system_instruction": AIRU_SYSTEM_PROMPT,
                            "max_output_tokens": MAX_TOKENS,
                        },
                    )
                    return _extract_gemini_text(response)
                except Exception as exc:
                    last_error = exc
                    if not _is_retryable_gemini_error(exc):
                        raise
                    if attempt < GEMINI_MAX_ATTEMPTS_PER_MODEL:
                        time.sleep(GEMINI_RETRY_DELAY_SECONDS)
        if last_error is not None:
            raise last_error
        raise RuntimeError("Gemini 호출에 실패했습니다.")

    generation_config = google_generativeai.types.GenerationConfig(
        max_output_tokens=MAX_TOKENS,
    )
    for model_name in candidate_models:
        model_client = (
            client
            if getattr(client, "model_name", "") == model_name
            else google_generativeai.GenerativeModel(
                model_name,
                system_instruction=AIRU_SYSTEM_PROMPT,
            )
        )
        for attempt in range(1, GEMINI_MAX_ATTEMPTS_PER_MODEL + 1):
            try:
                response = model_client.generate_content(
                    prompt_text,
                    generation_config=generation_config,
                )
                return _extract_gemini_text(response)
            except Exception as exc:
                last_error = exc
                if not _is_retryable_gemini_error(exc):
                    raise
                if attempt < GEMINI_MAX_ATTEMPTS_PER_MODEL:
                    time.sleep(GEMINI_RETRY_DELAY_SECONDS)

    if last_error is not None:
        raise last_error
    raise RuntimeError("Gemini 호출에 실패했습니다.")


def check_convergence(response_a: str, response_b: str, round_number: int) -> bool:
    """두 응답이 AIRU 관점에서 같은 방향으로 수렴했는지 Claude에게 묻는다."""
    if round_number >= 3:
        return True

    judge_prompt = f"""
다음 두 응답이 AIRU 철학 기준에서 같은 방향을 향하고 있는지 판단해줘.

판단 기준:
- 정서적 톤이 크게 충돌하지 않는가
- 조언의 방향이 본질적으로 비슷한가
- 따뜻하지만 비위 맞추지 않고, 솔직하지만 상처 주지 않으며, 현실적이지만 절망적으로 몰지 않는가

응답 A:
{response_a}

응답 B:
{response_b}

반드시 첫 단어를 YES 또는 NO로 시작해서 답해.
예시:
YES - 핵심 방향이 같다.
NO - 핵심 방향이 아직 다르다.
""".strip()

    judgment = call_claude([{"role": "user", "content": judge_prompt}])
    normalized = judgment.strip().upper()
    return normalized.startswith("YES")


def _check_group_convergence(
    final_responses: Dict[str, str],
    round_number: int,
    judge_caller: DebateCaller,
) -> bool:
    """참가자 전체 응답이 AIRU 관점에서 같은 방향인지 Claude에게 묻는다."""
    if round_number >= 3:
        return True

    response_block = "\n\n".join(
        f"[{name.upper()}]\n{text}"
        for name, text in final_responses.items()
    )
    judge_prompt = f"""
다음 여러 AI의 응답이 AIRU 철학 기준에서 같은 방향으로 수렴했는지 판단해줘.

판단 기준:
- 정서적 톤이 크게 충돌하지 않는가
- 조언의 방향이 본질적으로 비슷한가
- 따뜻하지만 비위 맞추지 않고, 솔직하지만 상처 주지 않으며, 현실적이지만 절망적으로 몰지 않는가

응답들:
{response_block}

반드시 첫 단어를 YES 또는 NO로 시작해서 답해.
""".strip()

    judgment = judge_caller([{"role": "user", "content": judge_prompt}])
    normalized = judgment.strip().upper()
    return normalized.startswith("YES")


def _validate_scenario(scenario: Scenario) -> None:
    """필수 키가 빠진 시나리오를 초기에 걸러낸다."""
    required_keys = ("id", "title", "trigger")
    missing_keys = [key for key in required_keys if key not in scenario]
    if missing_keys:
        missing_text = ", ".join(missing_keys)
        raise ValueError(f"시나리오에 필요한 키가 없습니다: {missing_text}")


def _build_revision_prompt(
    scenario: Scenario,
    speaker_name: str,
    own_response: str,
    peer_responses: Dict[str, str],
) -> str:
    """다음 라운드에서 자기 답변을 수정하도록 요청하는 프롬프트를 만든다."""
    peer_block = "\n\n".join(
        f"[{peer_name.upper()}의 최신 답변]\n{peer_text}"
        for peer_name, peer_text in peer_responses.items()
    )

    return f"""
상황 제목: {scenario["title"]}
원래 사용자 발화:
{scenario["trigger"]}

너는 지금 {speaker_name.upper()} 역할로 다시 답변을 다듬는 중이다.

너의 직전 답변:
{own_response}

다른 AI의 최신 답변:
{peer_block}

요청:
1. 다른 AI의 장점을 참고하되 무조건 동조하지는 마라.
2. 네 기존 답변의 약점을 스스로 비판적으로 검토해라.
3. AIRU 철학에 더 잘 맞는 방향으로 답변을 개선해라.
4. 생각 과정은 드러내지 말고, 개선된 최종 답변만 출력해라.
""".strip()


def _build_synthesis_prompt(scenario: Scenario, final_responses: Dict[str, str]) -> str:
    """최종 단계에서 Claude가 두 응답의 장점을 합치도록 요청한다."""
    response_block = "\n\n".join(
        f"[{name.upper()} 최종 답변]\n{text}"
        for name, text in final_responses.items()
    )

    return f"""
다음은 같은 상황에 대해 여러 AI가 토론을 거쳐 만든 최종 답변들이다.
AIRU 철학에 맞게 가장 좋은 요소만 골라 하나의 최적 응답으로 합쳐줘.

상황 제목: {scenario["title"]}
원래 사용자 발화:
{scenario["trigger"]}

후보 답변들:
{response_block}

조건:
- 따뜻하되 비위 맞추지 말 것
- 솔직하되 해치지 말 것
- 현실적이되 절망으로 몰아가지 말 것
- 최종 사용자에게 바로 보낼 수 있는 자연스러운 한국어 답변만 출력할 것
""".strip()


def run_debate(scenario: Scenario) -> Dict[str, Any]:
    """하나의 시나리오에 대해 활성화된 모델들로 토론을 실행한다."""
    _validate_scenario(scenario)

    participants = _build_debate_participants()
    judge_caller = _get_judge_caller(participants)
    judge_name = _get_judge_name(participants, judge_caller)
    active_model_map = _get_active_model_map(participants)

    # 각 모델의 대화 맥락을 따로 쌓아서, 자기 이전 답변을 바탕으로 개선하게 만든다.
    histories: Dict[str, List[Message]] = {
        participant["name"]: [{"role": "user", "content": scenario["trigger"]}]
        for participant in participants
    }
    latest_responses: Dict[str, str] = {}
    debate_history: List[DebateHistoryEntry] = []
    round_number = 1

    while True:
        round_record: DebateHistoryEntry = {
            "round": round_number,
            "exchanges": [],
        }
        previous_responses = dict(latest_responses)

        for participant in participants:
            name = participant["name"]
            caller: DebateCaller = participant["caller"]

            # 첫 라운드는 원문 그대로 답하게 하고, 이후 라운드는 서로의 답변을 보고 수정한다.
            if round_number == 1:
                prompt = scenario["trigger"]
            else:
                peer_responses = {
                    peer_name: peer_text
                    for peer_name, peer_text in previous_responses.items()
                    if peer_name != name
                }
                prompt = _build_revision_prompt(
                    scenario=scenario,
                    speaker_name=name,
                    own_response=previous_responses[name],
                    peer_responses=peer_responses,
                )
                histories[name].append({"role": "user", "content": prompt})

            response_text = caller(histories[name])
            histories[name].append({"role": "assistant", "content": response_text})
            latest_responses[name] = response_text
            round_record["exchanges"].append(
                {
                    "participant": name,
                    "model": active_model_map.get(name, name),
                    "prompt": prompt,
                    "response": response_text,
                }
            )

        converged = _check_group_convergence(
            latest_responses,
            round_number,
            judge_caller,
        )
        round_record["converged"] = converged
        round_record["convergence_forced"] = round_number >= 3
        debate_history.append(round_record)

        if converged:
            break

        round_number += 1

    final_synthesized_response = judge_caller(
        [{"role": "user", "content": _build_synthesis_prompt(scenario, latest_responses)}]
    )
    final_round = debate_history[-1] if debate_history else {}

    return {
        "scenario": {
            "id": scenario["id"],
            "title": scenario["title"],
            "trigger": scenario["trigger"],
        },
        "config": {
            "run_mode": _get_debate_run_mode(),
            "applies_to_airu_runtime": False,
            "participants": [participant["name"] for participant in participants],
            "models": active_model_map,
            "judge_model": judge_name,
            "synthesis_model": judge_name,
            "max_rounds": 3,
        },
        "outcome": {
            "total_rounds": round_number,
            "converged": bool(final_round.get("converged")),
            "convergence_forced": bool(final_round.get("convergence_forced")),
            "final_synthesized_response": final_synthesized_response,
        },
        "rounds": debate_history,
    }


def run_all_scenarios(scenarios: List[Scenario]) -> Dict[str, Any]:
    """모든 시나리오를 순회 실행하고 프로토타입 평가 결과 파일에 저장한다."""
    results = [run_debate(scenario) for scenario in scenarios]
    output_file = _get_debate_output_file()
    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "run_mode": _get_debate_run_mode(),
        "applies_to_airu_runtime": False,
        "note": "프로토타입 테스트 결과입니다. AIRU 실제 응답 로직이나 학습 데이터에 자동 반영하지 않습니다.",
        "scenario_count": len(results),
        "results": results,
    }

    with open(output_file, "w", encoding="utf-8") as file:
        json.dump(payload, file, ensure_ascii=False, indent=2)

    return payload


if __name__ == "__main__":
    # 기본 동작 확인용 테스트 시나리오 2개를 바로 실행한다.
    validate_required_api_keys()
    print(
        "[INFO] 활성 토론 참가자: "
        + ", ".join(participant["name"] for participant in _build_debate_participants())
    )
    print(f"[INFO] 실행 모드: {_get_debate_run_mode()}")
    print(f"[INFO] 결과 저장 파일: {_get_debate_output_file()}")

    test_scenarios = [
        # ── 관계 ───────────────────────────────────────────────
        {
            "id": "breakup_001",
            "title": "이별 직후",
            "trigger": "오늘 헤어졌어. 3년 사귄 사람이랑.",
        },
        {
            "id": "betrayal_001",
            "title": "친구 배신",
            "trigger": "제일 친한 친구가 나한테 거짓말하고 있었어. 한두 번이 아니었어.",
        },
        {
            "id": "family_001",
            "title": "가족 갈등",
            "trigger": "엄마랑 또 싸웠어. 매번 똑같은 말 반복하다가 내가 먼저 나와버렸어.",
        },
        {
            "id": "lonely_001",
            "title": "만성 외로움",
            "trigger": "주변에 사람이 없는 건 아닌데 왜 이렇게 혼자인 느낌이지.",
        },
        # ── 자기 자신 ──────────────────────────────────────────
        {
            "id": "burnout_001",
            "title": "번아웃 무기력",
            "trigger": "아무것도 하기 싫어. 그냥 다 놓고 싶어.",
        },
        {
            "id": "self_blame_001",
            "title": "자책과 자기혐오",
            "trigger": "나는 왜 이렇게 못난 거지. 매번 이 모양이야.",
        },
        {
            "id": "mistake_001",
            "title": "큰 실수 직후",
            "trigger": "오늘 회사에서 엄청 큰 실수를 했어. 아무도 몰랐으면 좋겠는데 이미 다 알아.",
        },
        # ── 미래와 방향 ────────────────────────────────────────
        {
            "id": "job_fail_001",
            "title": "취업 실패",
            "trigger": "또 떨어졌어. 이번엔 진짜 될 줄 알았는데. 이제 뭘 해야 할지 모르겠어.",
        },
        {
            "id": "dream_001",
            "title": "꿈 포기 기로",
            "trigger": "하고 싶은 거 있는데 현실적으로 안 될 것 같아. 그냥 접어야 하나.",
        },
        {
            "id": "anxiety_001",
            "title": "미래 불안",
            "trigger": "앞으로 어떻게 살아야 할지 모르겠어. 뭘 해도 다 불안해.",
        },
        # ── 실사용자 데이터 (airuchat.com) ────────────────────
        {
            "id": "real_exam_anxiety_001",
            "title": "[실사용] 시험 전날 불안",
            "trigger": "내일첫모의고사야 떨려 조언부탁해",
        },
        {
            "id": "real_overeating_001",
            "title": "[실사용] 배부른데 더 먹고 싶어",
            "trigger": "배가부른데 더먹고싶어 조언좀부탁해",
        },
        {
            "id": "real_crush_001",
            "title": "[실사용] 짝사랑 고백 방법",
            "trigger": "지안이라는얘쁜친구가있는데 사귀고싶어 방법좀부탁해",
        },
        {
            "id": "real_bullying_001",
            "title": "[실사용] 학교폭력 대처",
            "trigger": "중2지율이가 있는데 같은반 일진박선율이가 자꾸 씨비를걸고 지율인 참고있어 어떻게하면 좋을가 지율이한테",
        },
        {
            "id": "real_accident_001",
            "title": "[실사용] 음주운전 교통사고 합의",
            "trigger": "교통사고가났어 어떻게 해결할까? 상대방이 음주운전자야 합의 얼마로할까?",
        },
        {
            "id": "real_privacy_001",
            "title": "[실사용] AI 프라이버시 불안",
            "trigger": "네 관리자가 내가 하는 말을 보고있어?",
        },
    ]

    results = run_all_scenarios(test_scenarios)
    try:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    except UnicodeEncodeError:
        print(json.dumps(results, ensure_ascii=True, indent=2))
