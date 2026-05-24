# AIRU — Architecture Reference

This document describes the internal architecture of the AIRU system: how data flows through the stack, how auth works, how storage is organised, and how the production deployment is structured.

---

## 1. Request Lifecycle — Web Chat

A typical user message travels through this path:

```
Browser POST /api/chat
  → FastAPI (airu_web_api.py)
    → session/auth resolution
    → URL detection (content_router.py)
    → parallel tool fetches (link_fetchers / web_search / live_lookup / youtube)
    → memory retrieval (memory.py)
    → LLM call (core.py → ask_llm)
      → language guard (Korean enforcement + retry)
    → response + evidence written to unified log (JSONL)
    → workspace save (workspace_store.py)
  ← JSON response with message + evidence + warnings
```

### Chat Endpoint Detail (`/api/chat`)

```
POST /api/chat
Body: {
  session_id,        # UUID identifying this browser session
  message,           # user's text
  history,           # prior messages (max 24 turns in prompt)
  attachments,       # list of URLs explicitly attached by user
  analyze_links,     # bool: should AIRU fetch URL content?
  use_web_search,    # bool: should AIRU run a web search?
  persona_id,        # which AIRU persona prompt to use
  workspace          # full workspace state (folders + chats) for sync
}

Response: {
  reply,             # AIRU's text response
  evidence,          # list of fetched sources with title/url/excerpt
  warnings,          # e.g. "link timeout", "too many URLs"
  workspace          # updated workspace state
}
```

---

## 2. LLM Backend (`airu/core.py`)

The LLM layer is fully abstracted behind a single function `ask_llm(messages, persona_id)`.

### Provider Selection

```
AIRU_LLM_PROVIDER=ollama            → Ollama HTTP API (local)
AIRU_LLM_PROVIDER=openai_compatible → OpenAI-compatible REST (e.g. OpenRouter)
```

Both paths are handled by the same `ask_llm()` function; the env var controls which branch executes. This means the same codebase runs offline (Ollama) and in production (OpenRouter) without modification.

### Language Guard

LLMs — especially when accessed via OpenRouter — will often respond in English to Korean input. `core.py` detects this and retries:

1. Call the LLM.
2. Count Hangul vs CJK vs Latin characters in the response.
3. If the user's message was Korean and the response has insufficient Hangul ratio: retry once with an explicit language instruction injected.
4. If the retry also fails: return a fixed Korean fallback message and log the failure.

The detection skips enforcement when the user explicitly requests a different language (e.g. "영어로 답해줘").

### Prompt Sanitisation

Before sending to the LLM, all messages are sanitised:
- Leaked chat-template tokens (`<|im_start|>`) are stripped.
- Empty or role-only messages are removed.
- Null bytes and CRLF normalised.

---

## 3. Real-Time Context Tools

When `analyze_links=true` or `use_web_search=true`, tool fetches run before the LLM call and inject evidence into the prompt.

### Tool Routing (`airu/content_router.py`)

Detects URLs in the message and attachment list, then routes each:

| URL type | Handler |
|----------|---------|
| `youtube.com`, `youtu.be` | `youtube_pipeline.py` |
| All other HTTP URLs | `link_fetchers.py` |

Web search runs independently of URL detection.

### Evidence Structure (`airu/evidence.py`)

Every tool returns an `EvidenceItem`:
```python
@dataclass
class EvidenceItem:
    source_type: str    # "web_search" | "link" | "youtube" | "live"
    url: str
    title: str
    excerpt: str        # truncated text for model context
    full_text: str      # kept for UI display only
    fetched_at: str     # ISO timestamp
```

These are:
1. Serialised to JSON and returned to the frontend (so sources are shown to the user).
2. Formatted into a `[CONTEXT]` block and prepended to the LLM prompt.

---

## 4. Memory System (`airu/memory.py`)

AIRU does not maintain a vector database. Instead it uses a **retrieval-from-log** pattern:

```
unified_all_logs.jsonl   ← append-only log of all conversations
  ↓
build_retrieval_context(query, top_k=4, tail=5000, max_chars=700)
  → scans the tail of the log (most recent 5000 chars)
  → scores entries by keyword overlap with the current query
  → injects the top-k matches as a [MEMORY] block into the system prompt
```

This gives the AI awareness of recent relevant exchanges without a heavy semantic search backend. The tradeoff is recall depth — very old entries are not retrieved unless they appear near the tail.

---

## 5. Storage Layout (`airu/paths.py`)

All runtime data lives under `AIRU_DATA_DIR` (defaults to the project root in dev mode; `/data` Docker volume in production).

```
$AIRU_DATA_DIR/
├── logs/
│   ├── unified_all_logs.jsonl   # all conversation turns, all sessions
│   ├── web_chat_log.jsonl       # web-specific turn log
│   └── long_term_memory.jsonl   # (reserved for future explicit memory writes)
├── workspaces/
│   ├── user/{user_id}.json      # authenticated user's full folder/chat tree
│   └── guest/{client_id}.json   # anonymous browser session workspace
├── auth/
│   ├── users.json               # hashed-password accounts
│   └── sessions.json            # active session tokens → user IDs
└── evals/
    ├── survey_submissions.jsonl # in-chat feedback survey responses
    └── survey_review_queue.jsonl
```

### Workspace Schema

Each workspace file is a single JSON object:
```json
{
  "folders": [
    {
      "id": "uuid",
      "name": "Folder Name",
      "chats": [
        {
          "id": "uuid",
          "title": "Chat Title",
          "history": [
            {"role": "user", "content": "..."},
            {"role": "assistant", "content": "..."}
          ]
        }
      ]
    }
  ]
}
```

---

## 6. Authentication

AIRU uses two parallel auth paths:

### Local Account Auth
- Registration: password is hashed (bcrypt) and stored in `auth/users.json`.
- Login: issues a random session token stored in `auth/sessions.json` with TTL.
- Session token is sent as an `httponly; samesite=lax; secure` cookie (`airu_session`).

### OAuth
Supported providers: Google, GitHub, Microsoft.

Flow:
1. Frontend redirects to `/auth/oauth/authorize?provider=google` (etc.).
2. Server builds the provider's authorization URL and redirects the browser.
3. Provider calls back to `/auth/oauth/callback?provider=google&code=...`.
4. Server exchanges the code for user info, upserts a local user record, and sets the same `airu_session` cookie.

After OAuth, the session is identical to a local-auth session — no provider tokens are persisted.

### Guest Mode
Requests without an `airu_session` cookie are treated as guests. The frontend sends a random `x-airu-client-id` header generated on first load; workspace data is stored in `workspaces/guest/{client_id}.json`.

---

## 7. Production Deployment

```
DigitalOcean Droplet (Ubuntu)
└── Docker Compose (docker-compose.prod.yml)
    ├── airu-web  container
    │   ├── FastAPI + uvicorn on :8000 (internal only)
    │   └── /data volume  →  airu_data Docker volume
    └── caddy  container
        ├── Ports 80 + 443 (public)
        ├── Automatic TLS (Let's Encrypt via Caddy)
        └── Reverse proxy → airu-web:8000
```

### Caddyfile

```caddy
airuchat.com, www.airuchat.com {
    encode zstd gzip
    reverse_proxy airu-web:8000
}
```

Caddy handles certificate issuance, renewal, and HTTPS redirect automatically.

### Deploy Command

```bat
deploy\deploy_to_droplet.bat <SERVER_IP> root %USERPROFILE%\.ssh\airu_do quick
```

`quick` mode uploads only `airu/`, `webapp/`, `deploy/`, and key root files — avoids re-uploading large assets. `full` mode copies the entire tree (excluding `.venv`, `logs`, `data`, etc.).

### `remote_bootstrap.sh`

Runs server-side on every deploy:
1. Checks Docker and Docker Compose are installed.
2. Copies the uploaded `.env.production` into place.
3. Runs `docker compose -f docker-compose.prod.yml up -d --build`.

---

## 8. Desktop GUI (`AIRU_gui_emote_auto.py`)

The Tkinter GUI is a standalone client that calls `ask_llm()` directly (bypasses the web API). It adds:

- **Vosk STT** — local Korean speech-to-text (offline, no API key)
- **ElevenLabs TTS** — cloud Korean voice synthesis for responses
- **Emote system** — persona expression states shown as animated images

The GUI and web API share the same `airu/core.py`, `airu/memory.py`, and `airu/paths.py` — single source of truth for LLM logic and storage.

---

## 9. Multi-Agent Debate Engine (`multi_agent_debate.py`)

An experimental module that runs the same user prompt through multiple LLM providers in parallel (Claude, GPT, Gemini), then synthesises a final answer. Controlled by:

```
AIRU_ENABLE_CLAUDE_DEBATE=1
AIRU_ENABLE_GPT_DEBATE=0
AIRU_ENABLE_GEMINI_DEBATE=1
```

Not yet integrated into the web API; runs as a standalone script via `scripts/run_multi_agent_debate.bat`.
