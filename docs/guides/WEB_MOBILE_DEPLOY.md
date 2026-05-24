# AIRU Web + Mobile Distribution Guide

## Goal

- PC: use AIRU as a website.
- Mobile: install via App Store / Play Store.

## 1) Run web service locally

```bat
run_AIRU_web.bat
```

Open:

- `http://localhost:8000`

## 1-1) Share AIRU as a public website now (temporary URL)

Install Cloudflare Tunnel once:

```bat
winget install --id Cloudflare.cloudflared -e
```

Run:

```bat
run_AIRU_public.bat
```

This prints a public URL like `https://xxxx.trycloudflare.com` that anyone can open.

## 1-2) Run with Docker (recommended for portability)

```bash
docker compose -f docker-compose.web.yml up --build
```

Open:

- `http://localhost:8000`

## 2) Deploy website (server)

Deploy `airu_web_api.py` to a Python host (Render/Fly.io/Railway/Cloud Run/VPS).

For 24/7 production (PC can stay off), use:

- `docker-compose.prod.yml`
- `deploy/Caddyfile`
- `DEPLOY_24_7_KR.md`

Required env:

- `AIRU_LLM_PROVIDER` (`ollama` or `openai_compatible`)
- `OLLAMA_BASE_URL` (reachable from deployed server)
- `OLLAMA_MODEL`
- `OPENAI_COMPAT_BASE_URL` / `OPENAI_COMPAT_MODEL` / `OPENAI_COMPAT_API_KEY` (when using `openai_compatible`)
- `AIRU_WEB_ALLOWED_ORIGINS`
- `AIRU_WEB_API_KEY` (recommended in production)

If Ollama is on your home PC, you need either:

- a public/self-hosted Ollama endpoint, or
- a VPN/private network between server and Ollama host.

## 3) Mobile app store distribution

Use a wrapper app for the website URL.

Recommended: Capacitor (iOS + Android from one web app)

High-level steps:

1. Create Capacitor project.
2. Set `server.url` to deployed AIRU web URL.
3. Build iOS/Android packages in Xcode/Android Studio.
4. Submit to App Store / Play Store.

Repository ready files:

- `mobile/package.json`
- `mobile/capacitor.config.json`
- `mobile/configure_mobile.bat`
- `mobile/setup_mobile.bat`
- `mobile/sync_web_assets.bat`
- `mobile/README.md`
- `APP_RELEASE_PROCESS_KR.md`

Notes:

- App Store review requires privacy policy, app metadata, and stable backend URL.
- You cannot submit a plain website directly; it must be packaged as a native app.

## 4) Minimal API endpoints

- `GET /api/health`
- `POST /api/chat`
- `POST /api/reset`

## 5) Production checklist

- Enable `AIRU_WEB_API_KEY`
- Restrict `AIRU_WEB_ALLOWED_ORIGINS` to your domain
- Use HTTPS domain (required for store review quality)
- Keep `AIRU_WEB_SESSION_TTL_SECONDS` set (default: 1800)
