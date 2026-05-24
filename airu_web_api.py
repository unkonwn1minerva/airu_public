import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from airu.auth_store import (
    AUTH_SESSION_TTL_SECONDS as LOGIN_SESSION_TTL_SECONDS,
    authenticate_user,
    create_session as create_auth_session,
    delete_session as delete_auth_session,
    get_session_user,
    link_oauth_user,
    register_user,
    save_onboarding,
)
from airu.content_router import collect_request_urls
from airu.core import ask_llm, llm_provider, sanitize_chat_text
from airu.evidence import evidence_to_prompt_block
from airu.eval_survey import (
    SURVEY_SCHEMA,
    VALID_EVAL_CATEGORIES,
    build_eval_candidate,
    build_submission_record,
)
from airu.link_fetchers import DEFAULT_FETCH_TIMEOUT, fetch_link_evidence
from airu.live_lookup import build_live_lookup_context
from airu.memory import append_jsonl, build_retrieval_context, read_jsonl
from airu.oauth_login import build_authorize_url, enabled_providers, finish_oauth_login
from airu.paths import (
    eval_survey_review_queue_path,
    eval_survey_submissions_path,
    guest_workspace_path,
    logs_dir,
    runtime_root,
    unified_log_path,
    user_workspace_path,
    web_workspace_path,
)
from airu.persona import DEFAULT_PERSONA_ID, get_persona_prompt, normalize_persona_id
from airu.web_search_lookup import (
    DEFAULT_WEB_SEARCH_MAX_RESULTS,
    DEFAULT_WEB_SEARCH_TIMEOUT,
    build_web_search_context,
)
from airu.youtube_pipeline import analyze_youtube_url, is_youtube_url
from airu.workspace_store import load_workspace, save_workspace

load_dotenv()

HISTORY_MAX = 24


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


SESSION_TTL_SECONDS = _env_int("AIRU_WEB_SESSION_TTL_SECONDS", 1800)
UNIFIED_MEMORY_ENABLED = os.getenv("AIRU_UNIFIED_MEMORY_ENABLED", "1").strip() == "1"
UNIFIED_MEMORY_TOP_K = max(1, _env_int("AIRU_UNIFIED_MEMORY_TOP_K", 4))
UNIFIED_MEMORY_TAIL = max(100, _env_int("AIRU_UNIFIED_MEMORY_TAIL", 5000))
UNIFIED_MEMORY_MAX_CHARS = max(200, _env_int("AIRU_UNIFIED_MEMORY_MAX_CHARS", 700))
LINK_ANALYSIS_TIMEOUT_SECONDS = max(
    1,
    _env_int("AIRU_LINK_ANALYSIS_TIMEOUT_SECONDS", DEFAULT_FETCH_TIMEOUT),
)
LINK_ANALYSIS_MAX_URLS = max(1, _env_int("AIRU_LINK_ANALYSIS_MAX_URLS", 3))
WEB_SEARCH_TIMEOUT_SECONDS = max(
    1,
    _env_int("AIRU_WEB_SEARCH_TIMEOUT_SECONDS", DEFAULT_WEB_SEARCH_TIMEOUT),
)
WEB_SEARCH_MAX_RESULTS = max(
    1,
    _env_int("AIRU_WEB_SEARCH_MAX_RESULTS", DEFAULT_WEB_SEARCH_MAX_RESULTS),
)
SESSION_STORE: Dict[str, Dict[str, object]] = {}
FRONTEND_NO_STORE_HEADERS = {
    "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
    "Pragma": "no-cache",
    "Expires": "0",
}
FRONTEND_NO_STORE_PATHS = {
    "/",
    "/index.html",
    "/app.js",
    "/onboarding.js",
    "/eval-survey",
    "/eval-survey.html",
    "/eval-survey.js",
    "/styles.css",
    "/sw.js",
    "/manifest.webmanifest",
}
AUTH_COOKIE_NAME = "airu_session"
CLIENT_ID_HEADER = "x-airu-client-id"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _web_log_path() -> str:
    return str(logs_dir() / "web_chat_log.jsonl")


def _unified_log_path() -> str:
    return str(unified_log_path())


def _allowed_origins() -> List[str]:
    raw = os.getenv(
        "AIRU_WEB_ALLOWED_ORIGINS",
        "http://localhost:8000,http://127.0.0.1:8000",
    )
    if raw.strip() == "*":
        return ["*"]
    return [item.strip() for item in raw.split(",") if item.strip()]


def _api_key_required() -> str:
    return os.getenv("AIRU_WEB_API_KEY", "").strip()


def _auth_guard(x_airu_key: str | None):
    expected = _api_key_required()
    if not expected:
        return
    if x_airu_key != expected:
        raise HTTPException(status_code=401, detail="Invalid API key")


def _set_auth_cookie(response: Response, request: Request, session_token: str) -> None:
    response.set_cookie(
        AUTH_COOKIE_NAME,
        session_token,
        httponly=True,
        secure=request.url.scheme == "https",
        samesite="lax",
        max_age=LOGIN_SESSION_TTL_SECONDS,
        path="/",
    )


def _clear_auth_cookie(response: Response) -> None:
    response.delete_cookie(AUTH_COOKIE_NAME, path="/")


def _request_user(request: Request) -> Dict[str, str] | None:
    return get_session_user(request.cookies.get(AUTH_COOKIE_NAME))


def _extract_client_id(raw: str | None) -> str:
    clean = []
    for ch in str(raw or "").strip():
        if ch.isalnum() or ch in {"_", "-"}:
            clean.append(ch)
    return "".join(clean)[:120]


def _resolve_workspace_path(request: Request) -> Tuple[Path, bool]:
    user = _request_user(request)
    if user and user.get("id"):
        return user_workspace_path(user["id"]), False
    client_id = _extract_client_id(request.headers.get(CLIENT_ID_HEADER))
    if client_id:
        return guest_workspace_path(client_id), True
    return web_workspace_path(), True


def _load_request_workspace(request: Request) -> Dict[str, Any]:
    target, is_guest = _resolve_workspace_path(request)
    if is_guest and target != web_workspace_path() and not target.is_file():
        legacy = web_workspace_path()
        if legacy.is_file():
            legacy_workspace = load_workspace(legacy)
            save_workspace(legacy_workspace, target)
            return legacy_workspace
    return load_workspace(target)


def _save_request_workspace(request: Request, payload: Dict[str, Any]) -> Dict[str, Any]:
    target, _is_guest = _resolve_workspace_path(request)
    return save_workspace(payload, target)


def _auth_session_payload(request: Request) -> Dict[str, Any]:
    user = _request_user(request)
    return {
        "ok": True,
        "authenticated": bool(user),
        "user": user,
        "workspace_owner": "user" if user else "guest",
        "guest_client_id": _extract_client_id(request.headers.get(CLIENT_ID_HEADER)),
    }


def _touch_session(session_id: str, history: List[dict]):
    SESSION_STORE[session_id] = {
        "history": history,
        "updated_at": datetime.now(timezone.utc).timestamp(),
    }


def _build_unified_context(query: str) -> str:
    if not UNIFIED_MEMORY_ENABLED:
        return ""
    return build_retrieval_context(
        _unified_log_path(),
        query=query,
        top_k=UNIFIED_MEMORY_TOP_K,
        tail=UNIFIED_MEMORY_TAIL,
        max_chars=UNIFIED_MEMORY_MAX_CHARS,
        exclude_text=query,
    )


def _build_link_evidence(
    message: str,
    attachments: List[str],
    analyze_links: bool,
) -> Tuple[List[Dict[str, Any]], List[str], str]:
    if not analyze_links:
        return [], [], ""

    all_urls = collect_request_urls(message, attachments)
    urls = all_urls[:LINK_ANALYSIS_MAX_URLS]
    warnings: List[str] = []
    evidence_items = []

    if len(all_urls) > len(urls):
        warnings.append(f"링크 분석은 최대 {LINK_ANALYSIS_MAX_URLS}개까지만 처리했습니다.")

    for url in urls:
        if is_youtube_url(url):
            item, warning = analyze_youtube_url(url, timeout=LINK_ANALYSIS_TIMEOUT_SECONDS)
        else:
            item, warning = fetch_link_evidence(url, timeout=LINK_ANALYSIS_TIMEOUT_SECONDS)

        if item:
            evidence_items.append(item)
        if warning and warning not in warnings:
            warnings.append(warning)

    return [item.to_dict() for item in evidence_items], warnings, evidence_to_prompt_block(evidence_items)


def _append_unified_entry(
    *,
    session_id: str,
    persona_id: str,
    role: str,
    content: str,
    source: str,
    client_ip: str | None = None,
    client_id: str | None = None,
) -> None:
    append_jsonl(
        _unified_log_path(),
        {
            "ts": _now_iso(),
            "session_id": session_id,
            "persona_id": persona_id,
            "role": role,
            "source": source,
            "author_id": None,
            "author_name": "AIRU_WEB" if role == "assistant" else "WEB_USER",
            "guild_id": None,
            "channel_id": "web",
            "message_id": None,
            "content": content,
            "client_ip": client_ip,
            "client_id": client_id,
        },
    )


def _cleanup_sessions():
    if SESSION_TTL_SECONDS <= 0:
        return
    now_ts = datetime.now(timezone.utc).timestamp()
    stale_ids = []
    for sid, payload in SESSION_STORE.items():
        updated_at = float(payload.get("updated_at", 0))
        if now_ts - updated_at > SESSION_TTL_SECONDS:
            stale_ids.append(sid)
    for sid in stale_ids:
        SESSION_STORE.pop(sid, None)


def _new_history(persona_id: str) -> List[dict]:
    key = normalize_persona_id(persona_id)
    return [{"role": "system", "content": get_persona_prompt(key)}]


def _trim_history(history: List[dict]) -> List[dict]:
    if len(history) <= HISTORY_MAX:
        return history
    if history and history[0].get("role") == "system":
        return [history[0]] + history[-(HISTORY_MAX - 1) :]
    return history[-HISTORY_MAX:]


class ChatRequest(BaseModel):
    message: str
    session_id: str | None = None
    persona_id: str = DEFAULT_PERSONA_ID
    attachments: List[str] = Field(default_factory=list)
    analyze_links: bool = True
    response_mode: str = "answer"
    history: List[Dict[str, str]] = Field(default_factory=list)


class ChatResponse(BaseModel):
    session_id: str
    reply: str
    evidence: List[Dict[str, Any]] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)


class ResetRequest(BaseModel):
    session_id: str


class WorkspaceRequest(BaseModel):
    workspace: Dict[str, Any]


class AuthCredentialsRequest(BaseModel):
    username: str
    password: str


class EvalSurveySubmissionRequest(BaseModel):
    respondent: str = ""
    category: str
    intent: str = ""
    history_text: str = ""
    prompt: str
    expected_text: str
    must_include_text: str = ""
    must_not_include_text: str = ""
    attachments_text: str = ""
    image_refs_text: str = ""
    consent: bool = False


def _history_from_request(persona_id: str, items: List[Dict[str, str]]) -> List[dict]:
    history = _new_history(persona_id)
    for item in items:
        role = str(item.get("role", "")).strip().lower()
        if role not in {"user", "assistant"}:
            continue
        content = sanitize_chat_text(item.get("content", ""))
        if not content:
            continue
        history.append({"role": role, "content": content})
    return _trim_history(history)


def _serve_frontend_asset(name: str) -> FileResponse:
    path = runtime_root() / "webapp" / name
    if not path.is_file():
        raise HTTPException(status_code=404, detail=f"Missing frontend asset: {name}")
    return FileResponse(str(path), headers=FRONTEND_NO_STORE_HEADERS)


def _eval_submission_stats() -> Dict[str, Any]:
    rows = read_jsonl(str(eval_survey_submissions_path()), limit=10000)
    counts = {key: 0 for key in VALID_EVAL_CATEGORIES}
    for item in rows:
        category = str(item.get("category", "")).strip().lower()
        if category in counts:
            counts[category] += 1
    return {
        "total": len(rows),
        "by_category": counts,
    }


app = FastAPI(title="AIRU Web API", version="1.0.0")


@app.middleware("http")
async def frontend_cache_buster(request, call_next):
    response = await call_next(request)
    if request.url.path in FRONTEND_NO_STORE_PATHS:
        for key, value in FRONTEND_NO_STORE_HEADERS.items():
            response.headers[key] = value
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health():
    return {
        "ok": True,
        "service": "airu-web-api",
        "session_count": len(SESSION_STORE),
        "llm_provider": llm_provider(),
    }


@app.get("/api/auth/session")
def get_auth_session(request: Request, x_airu_key: str | None = Header(default=None)):
    _auth_guard(x_airu_key)
    return _auth_session_payload(request)


@app.get("/api/auth/providers")
def get_auth_providers(x_airu_key: str | None = Header(default=None)):
    _auth_guard(x_airu_key)
    return {
        "ok": True,
        "providers": enabled_providers(),
    }


@app.post("/api/auth/register")
def register_auth(
    req: AuthCredentialsRequest,
    request: Request,
    response: Response,
    x_airu_key: str | None = Header(default=None),
):
    _auth_guard(x_airu_key)
    try:
        user = register_user(req.username, req.password)
    except ValueError as exc:
        message = str(exc)
        status = 409 if "already exists" in message else 400
        raise HTTPException(status_code=status, detail=message) from exc
    session_token = create_auth_session(user)
    _set_auth_cookie(response, request, session_token)
    return {
        "ok": True,
        "authenticated": True,
        "user": user,
    }


@app.post("/api/auth/login")
def login_auth(
    req: AuthCredentialsRequest,
    request: Request,
    response: Response,
    x_airu_key: str | None = Header(default=None),
):
    _auth_guard(x_airu_key)
    try:
        user = authenticate_user(req.username, req.password)
    except ValueError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    session_token = create_auth_session(user)
    _set_auth_cookie(response, request, session_token)
    return {
        "ok": True,
        "authenticated": True,
        "user": user,
    }


@app.post("/api/auth/logout")
def logout_auth(
    request: Request,
    response: Response,
    x_airu_key: str | None = Header(default=None),
):
    _auth_guard(x_airu_key)
    delete_auth_session(request.cookies.get(AUTH_COOKIE_NAME))
    _clear_auth_cookie(response)
    return {
        "ok": True,
        "authenticated": False,
        "user": None,
    }


class OnboardingRequest(BaseModel):
    group_tag: str = ""
    age_range: str = ""
    gender: str = ""
    consent_eval: bool = False
    referral_note: str = ""


@app.post("/api/auth/onboarding")
def submit_onboarding(
    req: OnboardingRequest,
    request: Request,
    x_airu_key: str | None = Header(default=None),
):
    _auth_guard(x_airu_key)
    user = get_session_user(request.cookies.get(AUTH_COOKIE_NAME))
    if not user:
        raise HTTPException(status_code=401, detail="not authenticated")
    try:
        save_onboarding(user["id"], req.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"ok": True}


@app.get("/api/auth/oauth/{provider}/start")
def oauth_start(
    provider: str,
    request: Request,
    x_airu_key: str | None = Header(default=None),
):
    _auth_guard(x_airu_key)
    try:
        authorize_url = build_authorize_url(
            provider.strip().lower(),
            request,
            return_to=str(request.query_params.get("return_to") or "/"),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return RedirectResponse(authorize_url, status_code=302)


@app.get("/api/auth/oauth/{provider}/callback")
def oauth_callback(
    provider: str,
    request: Request,
    response: Response,
    x_airu_key: str | None = Header(default=None),
):
    _auth_guard(x_airu_key)
    provider_clean = provider.strip().lower()
    try:
        profile = finish_oauth_login(provider_clean, request)
        user = link_oauth_user(
            provider=provider_clean,
            subject=str(profile.get("subject") or ""),
            email=str(profile.get("email") or ""),
            display_name=str(profile.get("display_name") or ""),
            email_verified=bool(profile.get("email_verified")),
        )
        session_token = create_auth_session(user)
        redirect_to = str(profile.get("return_to") or "/")
        redirect = RedirectResponse(f"{redirect_to}?auth=success", status_code=302)
        _set_auth_cookie(redirect, request, session_token)
        return redirect
    except Exception as exc:
        error_text = str(exc).strip() or "oauth login failed"
        location = "/?auth_error=" + uuid.uuid4().hex[:8]
        failure = RedirectResponse(location, status_code=302)
        return failure


@app.get("/api/workspace")
def get_workspace(request: Request, x_airu_key: str | None = Header(default=None)):
    _auth_guard(x_airu_key)
    return _load_request_workspace(request)


@app.put("/api/workspace")
def put_workspace(
    req: WorkspaceRequest,
    request: Request,
    x_airu_key: str | None = Header(default=None),
):
    _auth_guard(x_airu_key)
    return _save_request_workspace(request, req.workspace)


@app.get("/api/eval-survey/config")
def get_eval_survey_config():
    return {
        "schema": SURVEY_SCHEMA,
        "stats": _eval_submission_stats(),
    }


@app.post("/api/eval-survey/submit")
def submit_eval_survey(req: EvalSurveySubmissionRequest, request: Request):
    category = req.category.strip().lower()
    if category not in VALID_EVAL_CATEGORIES:
        raise HTTPException(status_code=400, detail="invalid category")
    if not req.consent:
        raise HTTPException(status_code=400, detail="consent is required")

    prompt = sanitize_chat_text(req.prompt)
    expected_text = sanitize_chat_text(req.expected_text)
    if not prompt:
        raise HTTPException(status_code=400, detail="prompt is required")
    if not expected_text:
        raise HTTPException(status_code=400, detail="expected_text is required")

    submission_id = uuid.uuid4().hex[:12]
    payload = req.model_dump()
    payload["prompt"] = prompt
    payload["expected_text"] = expected_text

    candidate = build_eval_candidate(submission_id, payload)
    submission = build_submission_record(submission_id, payload, candidate)
    submission["user_agent"] = request.headers.get("user-agent", "")[:300]

    append_jsonl(str(eval_survey_submissions_path()), submission)
    append_jsonl(str(eval_survey_review_queue_path()), candidate)

    return {
        "ok": True,
        "submission_id": submission_id,
        "message": "평가 후보가 저장되었습니다.",
        "stats": _eval_submission_stats(),
    }


@app.post("/api/chat", response_model=ChatResponse)
def chat(req: ChatRequest, request: Request, x_airu_key: str | None = Header(default=None)):
    _auth_guard(x_airu_key)
    _cleanup_sessions()

    # X-Forwarded-For 우선, 없으면 직접 연결 IP (Caddy가 헤더를 주입함)
    client_ip = (
        request.headers.get("X-Forwarded-For", "").split(",")[0].strip()
        or request.headers.get("X-Real-IP", "").strip()
        or (request.client.host if request.client else None)
    )
    client_id = _extract_client_id(request.headers.get(CLIENT_ID_HEADER))

    message = sanitize_chat_text(req.message)
    if not message:
        return JSONResponse(status_code=400, content={"error": "message is empty"})

    persona_id = normalize_persona_id(req.persona_id)
    session_id = req.session_id or str(uuid.uuid4())
    session_payload = SESSION_STORE.get(session_id, {})
    history = None
    if req.history:
        history = _history_from_request(persona_id, req.history)
    else:
        history = session_payload.get("history")
        if not isinstance(history, list):
            history = _new_history(persona_id)

    history.append({"role": "user", "content": message})
    history = _trim_history(history)

    prompt_messages = list(history)
    live_evidence_items, live_warnings, live_context = build_live_lookup_context(
        message,
        req.history,
        timeout=LINK_ANALYSIS_TIMEOUT_SECONDS,
    )
    search_evidence_items, search_warnings, search_context = build_web_search_context(
        message,
        req.history,
        timeout=WEB_SEARCH_TIMEOUT_SECONDS,
        max_results=WEB_SEARCH_MAX_RESULTS,
    )
    evidence_items, warnings, evidence_context = _build_link_evidence(
        message,
        req.attachments,
        req.analyze_links,
    )
    combined_warnings = list(
        dict.fromkeys([*live_warnings, *search_warnings, *warnings])
    )
    unified_context = _build_unified_context(message)
    if live_context:
        prompt_messages.append(
            {
                "role": "system",
                "content": (
                    "아래는 방금 외부 실시간 조회로 가져온 최신 정보입니다. "
                    "이 정보가 있으면 일반 상식이나 추측보다 이 정보를 우선해서 답하세요.\n\n"
                    + live_context
                ),
            }
        )
    if search_context:
        prompt_messages.append(
            {
                "role": "system",
                "content": (
                    "아래는 방금 웹 검색으로 가져온 최신 참고 정보입니다. "
                    "최신성이나 사실 확인이 필요한 질문이면 이 정보를 우선해서 답하고, "
                    "정보가 서로 다르면 출처 차이를 짧게 설명하세요.\n\n"
                    + search_context
                ),
            }
        )
    if unified_context:
        prompt_messages.append(
            {
                "role": "system",
                "content": (
                    "아래는 과거 통합 로그에서 검색한 참고 기억입니다. "
                    "필요한 부분만 반영하고, 확실하지 않으면 단정하지 마세요.\n\n"
                    + unified_context
                ),
            }
        )
    if evidence_context:
        prompt_messages.append(
            {
                "role": "system",
                "content": (
                    "아래는 사용자가 제공한 링크 또는 첨부 경로에서 추출한 참고 정보입니다. "
                    "확인된 범위만 사용하고, 부족한 내용은 추정이라고 분리해서 답하세요.\n\n"
                    + evidence_context
                ),
            }
        )

    try:
        reply = ask_llm(prompt_messages, persona_id=persona_id)
    except RuntimeError as exc:
        detail = str(exc)
        status = 502
        if "HTTP 401" in detail or "HTTP 403" in detail:
            status = 401
        elif "HTTP 402" in detail:
            status = 402
            detail = (
                "LLM API 결제/크레딧 한도 문제로 답변 생성에 실패했습니다. "
                "OPENAI_COMPAT_MAX_TOKENS를 낮추거나 OpenRouter 크레딧을 충전해 주세요."
            )
        raise HTTPException(status_code=status, detail=detail) from exc
    history.append({"role": "assistant", "content": reply})
    history = _trim_history(history)
    _touch_session(session_id, history)

    append_jsonl(
        _web_log_path(),
        {
            "ts": _now_iso(),
            "session_id": session_id,
            "persona_id": persona_id,
            "role": "user",
            "source": "web",
            "content": message,
        },
    )
    _append_unified_entry(
        session_id=session_id,
        persona_id=persona_id,
        role="user",
        content=message,
        source="web",
        client_ip=client_ip,
        client_id=client_id,
    )
    append_jsonl(
        _web_log_path(),
        {
            "ts": _now_iso(),
            "session_id": session_id,
            "persona_id": persona_id,
            "role": "assistant",
            "source": "web",
            "content": reply,
        },
    )
    _append_unified_entry(
        session_id=session_id,
        persona_id=persona_id,
        role="assistant",
        content=reply,
        source="web",
        client_ip=client_ip,
        client_id=client_id,
    )

    include_evidence = req.response_mode.strip().lower() == "answer_with_evidence"
    return ChatResponse(
        session_id=session_id,
        reply=reply,
        evidence=[*live_evidence_items, *search_evidence_items, *evidence_items]
        if include_evidence
        else [],
        warnings=combined_warnings,
    )


@app.post("/api/reset")
def reset(req: ResetRequest, x_airu_key: str | None = Header(default=None)):
    _auth_guard(x_airu_key)
    SESSION_STORE.pop(req.session_id, None)
    return {"ok": True}


_REVIEWER_WORKSPACE = {
    "folders": [
        {
            "id": "folder_demo_1",
            "name": "AIRU Demo",
            "collapsed": False,
            "createdAt": "2026-05-01T00:00:00.000Z",
        }
    ],
    "chats": [
        {
            "id": "chat_demo_1",
            "title": "What is AIRU?",
            "folderId": "folder_demo_1",
            "sessionId": "",
            "createdAt": "2026-05-01T00:01:00.000Z",
            "updatedAt": "2026-05-01T00:01:30.000Z",
            "messages": [
                {
                    "role": "user",
                    "content": "AIRU가 뭔지 설명해줘",
                    "ts": "2026-05-01T00:01:00.000Z",
                },
                {
                    "role": "assistant",
                    "content": (
                        "안녕하세요! 저는 AIRU예요.\n\n"
                        "AIRU는 미르가 직접 설계·구축한 AI 채팅 서비스예요. "
                        "단순히 LLM을 붙인 게 아니라, 폴더 기반 대화 저장, "
                        "URL 분석, 실시간 웹 검색, 유튜브 요약, 기억 주입 같은 "
                        "기능들을 하나의 파이프라인으로 연결한 오케스트레이션 레이어예요.\n\n"
                        "백엔드는 FastAPI(Python), 프론트는 Vanilla JS, "
                        "배포는 Docker Compose + Caddy로 DigitalOcean에서 운영 중이에요. "
                        "airuchat.com에서 바로 사용해볼 수 있어요!"
                    ),
                    "ts": "2026-05-01T00:01:15.000Z",
                },
            ],
        },
        {
            "id": "chat_demo_2",
            "title": "Link Analysis Demo",
            "folderId": "folder_demo_1",
            "sessionId": "",
            "createdAt": "2026-05-01T00:02:00.000Z",
            "updatedAt": "2026-05-01T00:02:40.000Z",
            "messages": [
                {
                    "role": "user",
                    "content": "https://en.wikipedia.org/wiki/Large_language_model 이 글 요약해줘",
                    "ts": "2026-05-01T00:02:00.000Z",
                },
                {
                    "role": "assistant",
                    "content": (
                        "링크를 분석해볼게요!\n\n"
                        "[링크 분석 예시] 실제 데모에서는 AIRU가 해당 URL의 본문을 가져와서 "
                        "핵심 내용을 요약해드려요. LLM 학습 데이터 이후의 최신 글도 "
                        "실시간으로 읽고 분석할 수 있어요.\n\n"
                        "직접 시도해보시려면 아무 URL이나 메시지에 붙여넣기 하시면 돼요!"
                    ),
                    "ts": "2026-05-01T00:02:30.000Z",
                },
            ],
        },
        {
            "id": "chat_demo_3",
            "title": "Try it yourself",
            "folderId": None,
            "sessionId": "",
            "createdAt": "2026-05-01T00:03:00.000Z",
            "updatedAt": "2026-05-01T00:03:00.000Z",
            "messages": [],
        },
    ],
    "activeChatId": "chat_demo_3",
}


@app.get("/api/reviewer/seed")
def reviewer_seed(token: str = ""):
    expected = os.getenv("AIRU_REVIEWER_TOKEN", "").strip()
    if not expected or token != expected:
        raise HTTPException(status_code=401, detail="invalid reviewer token")
    return {"ok": True, "workspace": _REVIEWER_WORKSPACE}


web_root = runtime_root() / "webapp"
if web_root.is_dir():
    @app.get("/")
    def web_index():
        return _serve_frontend_asset("index.html")


    @app.get("/eval-survey")
    def web_eval_survey():
        return _serve_frontend_asset("eval-survey.html")


    @app.get("/eval-survey.html")
    def web_eval_survey_html():
        return _serve_frontend_asset("eval-survey.html")


    @app.get("/index.html")
    def web_index_html():
        return _serve_frontend_asset("index.html")


    @app.get("/app.js")
    def web_app_js():
        return _serve_frontend_asset("app.js")


    @app.get("/eval-survey.js")
    def web_eval_survey_js():
        return _serve_frontend_asset("eval-survey.js")


    @app.get("/styles.css")
    def web_styles():
        return _serve_frontend_asset("styles.css")


    @app.get("/sw.js")
    def web_sw():
        return _serve_frontend_asset("sw.js")


    @app.get("/manifest.webmanifest")
    def web_manifest():
        return _serve_frontend_asset("manifest.webmanifest")


if web_root.is_dir():
    app.mount("/", StaticFiles(directory=str(web_root), html=True), name="webapp")


if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("AIRU_WEB_PORT", os.getenv("PORT", "8000")))
    uvicorn.run(
        "airu_web_api:app",
        host=os.getenv("AIRU_WEB_HOST", "0.0.0.0"),
        port=port,
        reload=False,
    )
