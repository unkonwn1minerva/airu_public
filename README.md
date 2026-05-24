# AIRU

A production AI chat service built by a single developer — featuring folder-based conversation management, persistent memory, real-time web search, link analysis, and OAuth authentication. Live at **[airuchat.com](https://airuchat.com)**.

---

## What It Is

AIRU is an orchestration layer that wraps external LLMs into a full-stack chat application. Rather than fine-tuning a model, the project focuses on building the infrastructure around one: routing requests, injecting relevant memory, fetching real-time context, and presenting a coherent UI across web, desktop GUI, and Discord.

---

## Architecture

```mermaid
flowchart TD
    subgraph Clients
        WEB["Web Browser\n(airuchat.com)"]
        GUI["Desktop GUI\nAIRU_gui_emote_auto.py"]
        DC["Discord Bot\ndiscord_airu_bot.py"]
    end

    subgraph API ["airu_web_api.py  (FastAPI)"]
        direction TB
        AUTH["Auth & Session\n(cookie + OAuth)"]
        CHAT["/api/chat"]
        WS["/api/workspace"]
        EVAL["/api/eval-survey"]
    end

    subgraph Core ["airu/core.py"]
        LLM["ask_llm()"]
        LANG["Language Guard\n(Korean enforcement)"]
        RETRY["Retry / Fallback"]
    end

    subgraph Tools
        LIVE["live_lookup.py\n(weather, structured)"]
        SEARCH["web_search_lookup.py\n(DuckDuckGo)"]
        LINKS["link_fetchers.py\n(URL preview/body)"]
        YT["youtube_pipeline.py\n(transcript + summary)"]
    end

    subgraph Storage ["airu/paths.py  →  data/"]
        MEM["unified_all_logs.jsonl\n(retrieval memory)"]
        WSPACE["workspaces/\n user/{id}.json\n guest/{cid}.json"]
        AUTHS["auth/\n users.json  sessions.json"]
    end

    subgraph LLMBackend ["LLM Backend (env-switchable)"]
        OLLAMA["Ollama\n(local, qwen2.5)"]
        OR["OpenRouter\n(GPT / Gemini / etc.)"]
    end

    subgraph Deploy ["Production (DigitalOcean)"]
        CADDY["Caddy (HTTPS + reverse proxy)"]
        DOCKER["Docker Compose"]
    end

    WEB -->|"HTTPS"| CADDY
    CADDY --> DOCKER
    DOCKER --> API
    GUI --> Core
    DC --> Core

    API --> AUTH
    API --> CHAT
    CHAT --> Core
    Core --> LLM
    LLM --> LANG
    LANG --> RETRY

    CHAT -->|"evidence injection"| Tools
    Tools -->|"airu/evidence.py"| CHAT
    CHAT --> Storage

    LLM -->|"AIRU_LLM_PROVIDER=ollama"| OLLAMA
    LLM -->|"AIRU_LLM_PROVIDER=openai_compatible"| OR
```

---

## Tech Stack

| Layer | Choice | Why |
|-------|--------|-----|
| API server | FastAPI (Python) | async-native, automatic OpenAPI docs, Pydantic validation |
| Frontend | Vanilla JS (no framework) | zero build step, direct DOM control, fast iteration |
| LLM routing | OpenRouter (prod) / Ollama (local) | swap models without code changes via `AIRU_LLM_PROVIDER` env var |
| Memory | JSONL append-only log + retrieval | no DB dependency; inspectable plain text; trivial to back up |
| Auth | Cookie sessions + OAuth (Google, GitHub, Microsoft) | httponly cookie prevents XSS token theft; OAuth avoids password storage |
| Reverse proxy | Caddy 2 | automatic TLS via Let's Encrypt; single-file config |
| Deployment | Docker Compose on DigitalOcean | right-sized for a solo project; single-command deploy |
| STT (GUI) | Vosk (local, Korean) | fully offline; no API key needed for speech input |
| TTS (GUI) | ElevenLabs | high-quality Korean voice synthesis |

---

## Directory Structure

```
AIRU/
├── airu/                   # Core Python modules
│   ├── core.py             # LLM calls, language guard, retry/fallback
│   ├── paths.py            # All data path definitions
│   ├── memory.py           # JSONL log read/write, retrieval-based injection
│   ├── workspace_store.py  # Folder/conversation persistence (per-user JSON)
│   ├── auth_store.py       # Local account & session management
│   ├── evidence.py         # Standardised structure for tool outputs
│   ├── content_router.py   # URL detection and routing to the right fetcher
│   ├── link_fetchers.py    # URL preview and body extraction
│   ├── live_lookup.py      # Structured real-time lookups (weather etc.)
│   ├── web_search_lookup.py# DuckDuckGo search integration
│   ├── youtube_pipeline.py # YouTube transcript + LLM summary
│   ├── oauth_login.py      # OAuth provider flow
│   └── eval_survey.py      # In-chat quality feedback schema
│
├── webapp/                 # Web frontend (served by FastAPI as static files)
│   ├── index.html
│   ├── app.js              # State management, chat, workspace sync
│   ├── styles.css
│   └── sw.js               # Service worker (offline / PWA)
│
├── deploy/                 # Deployment scripts
│   ├── deploy_to_droplet.bat  # Windows → DigitalOcean one-command deploy
│   ├── deploy_web_quick.bat   # Faster incremental deploy
│   ├── remote_bootstrap.sh    # Server-side setup (Docker, env, restart)
│   └── Caddyfile              # Reverse proxy config
│
├── evals/                  # Quality evaluation datasets (JSONL)
├── data/                   # Training templates and RAG document rules
├── docs/                   # Operation guides and roadmap (Korean)
├── scripts/                # Maintenance and utility scripts
├── tools/                  # Install helpers, media pipeline utilities
├── tests/                  # Regression tests (language guard etc.)
├── mobile/                 # React Native mobile app (in progress)
├── reference/              # Prompt and text asset references
│
├── AIRU_gui_emote_auto.py  # Tkinter desktop GUI (Windows)
├── airu_web_api.py         # FastAPI application entry point
├── discord_airu_bot.py     # Discord bot entry point
├── multi_agent_debate.py   # Multi-agent debate engine (experimental)
├── docker-compose.prod.yml # Production Docker Compose
├── Dockerfile.web          # Web API container image
└── requirements-web.txt    # Python dependencies
```

---

## Running Locally

```bash
# 1. Clone and enter
git clone https://github.com/unkonwn1minerva/AIRU.git
cd AIRU

# 2. Set up Python environment
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # macOS / Linux

pip install -r requirements-web.txt

# 3. Configure environment
copy .env.example .env
# Edit .env — minimum required:
#   AIRU_LLM_PROVIDER=ollama          (local)  OR
#   AIRU_LLM_PROVIDER=openai_compatible + OPENAI_COMPAT_API_KEY=<key>

# 4. Run
uvicorn airu_web_api:app --host 0.0.0.0 --port 8000 --reload
# Open http://localhost:8000
```

### Using Ollama locally

```bash
ollama pull qwen2.5:7b-instruct
# Then set AIRU_LLM_PROVIDER=ollama in .env
```

---

## Live Demo

**URL:** [https://airuchat.com](https://airuchat.com)

- Guest mode is available without registration — conversations are stored locally per browser session.
- Full account features (persistent folders across devices, conversation history) require registration.
- Reviewer access: see the [demo guide](docs/REVIEWER_DEMO.md) or contact the author for a pre-seeded reviewer account.

---

## Key Features

- **Folder-based conversation management** — organise chats into named folders; synced per-user server-side
- **Persistent memory with retrieval** — relevant past exchanges are injected as context automatically
- **Real-time context tools** — web search, link analysis (article extraction), YouTube transcription + summary
- **Language enforcement** — automatic Korean response guard with retry logic for consistent UX
- **OAuth login** — Google, GitHub, Microsoft; no password storage
- **PWA / offline-capable** — service worker caches the shell for fast load and offline access
- **Multi-model backend** — switch between Ollama (local) and any OpenAI-compatible API via one env var
- **Desktop GUI** — standalone Tkinter app with speech input (Vosk STT) and voice output (ElevenLabs TTS)
- **Discord bot** — same core pipeline accessible in a Discord server
- **Eval infrastructure** — in-chat feedback surveys; offline JSONL evaluation sets

---

## Development & AI Tool Disclosure

This project is designed, built, debugged, and operated solely by Mir (고등학교 3학년, Korea).

AI coding assistants (Claude Code via Anthropic API, Cursor) were used during development as pair-programming tools. All architectural decisions, module boundaries, debugging strategies, feature requirements, and operational choices were made independently by the author. AI tools generated initial code drafts that were reviewed, modified, and integrated by the author.

For a detailed breakdown of where human and AI contributions diverge, see [DECISIONS.md](DECISIONS.md).

---

## Running Tests

```bash
python -m unittest tests/test_language_guard.py
```

---

## Security Notes

- `.env.production` is never committed — see `.env.example` for the required keys
- SSH keys live in `%USERPROFILE%\.ssh\`, not the repository
- All auth cookies are `httponly`, `samesite=lax`, `secure` in production
- API key authentication is enforced on the `/api/` routes when `AIRU_WEB_API_KEY` is set
