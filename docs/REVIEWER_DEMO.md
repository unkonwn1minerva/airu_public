# AIRU — Reviewer Access Guide

This page is for MIT Maker Portfolio reviewers (or anyone evaluating AIRU). It explains how to access the live service and what to look at.

---

## Live Demo

**URL:** [https://airuchat.com](https://airuchat.com)

No installation required. The service runs 24/7 on a DigitalOcean droplet.

---

## Option A — Guest Mode (no login required)

1. Open [https://airuchat.com](https://airuchat.com) in any browser.
2. You are automatically in guest mode — conversations are stored in your browser session.
3. Try the scenarios below.

---

## Option B — Pre-Seeded Reviewer Workspace

The author can provide a `?reviewer=<token>` URL that loads a pre-built workspace with demo conversations already filled in. This URL is shared privately via SlideRoom notes or direct contact.

When you open the reviewer URL:
- A green banner confirms reviewer mode is active.
- The **AIRU Demo** folder appears in the sidebar with two example conversations.
- A blank **"Try it yourself"** chat is pre-selected — start typing.
- The token is removed from the URL immediately after loading (it is not stored or logged).

---

## 90-Second Demo Scenario

| Step | What to do | What to notice |
|------|-----------|----------------|
| 1 | Open the site, start a new chat | Zero-friction entry — no login required |
| 2 | Ask any question in Korean or English | Response stays in the correct language automatically |
| 3 | Paste any URL into the message | AIRU fetches the page content and uses it to answer |
| 4 | Ask "오늘 서울 날씨 알려줘" | Live weather via structured real-time lookup |
| 5 | Click **New Folder**, drag a chat into it | Folder-based workspace organisation |
| 6 | Refresh the page | Conversation history persists (server-synced) |

---

## What to Look For

**Build process evidence:** See [DECISIONS.md](../DECISIONS.md) for 7 key decisions with code references — these describe the *why* behind each architectural choice, not just the *what*.

**Architecture overview:** See [ARCHITECTURE.md](../ARCHITECTURE.md) for data flow diagrams and storage schema.

**Code:** The repository is at [github.com/unkonwn1minerva/AIRU](https://github.com/unkonwn1minerva/AIRU). Entry points:
- `airu_web_api.py` — FastAPI server (~850 lines)
- `airu/core.py` — LLM calls, language guard, retry logic
- `webapp/app.js` — full frontend (~1500 lines, no framework)

---

## FAQ

**Is the service always on?**  
Yes. It runs on Docker Compose with `restart: unless-stopped`. Uptime since March 2026: >99%.

**Who built this?**  
Mir (고등학교 3학년, Korea), solely. AI coding tools (Claude Code, Cursor) were used as assistants — see the AI tool disclosure in [README.md](../README.md).

**Can I register an account?**  
Yes. Registration is open. Your data (conversations, folders) is stored server-side and persists across devices.

**Is my data private?**  
Conversations are stored in the server's Docker volume. They are not shared with third parties or used for training.
