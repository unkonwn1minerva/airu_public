# AIRU — Technical Decisions

This document records the key technical decisions made during development. Each entry follows a consistent structure to show the reasoning, not just the outcome. These decisions are direct evidence of the build process behind AIRU.

---

## Decision 1: Provider-Agnostic LLM Layer

**Problem**  
I wanted to develop locally without burning API credits and deploy with a cloud model in production. Hardcoding to one provider would mean rewriting every time the model or API changed.

**Candidates considered**  
- A: Hardcode OpenAI calls everywhere (fast, but brittle).  
- B: Abstract behind a single `ask_llm()` function with an env-var switch.  
- C: Use LangChain as an abstraction layer.

**Choice**  
Option B — a hand-rolled thin abstraction in `airu/core.py`.

**Rationale**  
LangChain (option C) was evaluated but rejected: it added significant import overhead, its abstractions leaked in unexpected ways, and the feature set was far larger than what AIRU needed. A single function with two branches (`ollama` vs `openai_compatible`) achieves the same goal in ~80 lines and is trivially debuggable.

**Tradeoff**  
Manual maintenance: when provider APIs diverge, I need to update both branches. Accepted because the interface surface is tiny (just `messages` + `model`).

**Retrospective**  
The decision paid off immediately. Switching from Ollama during development to OpenRouter in production required changing one `.env` variable. When I later needed to test Gemini 2.5 Flash, I could do it without touching the AIRU codebase — just a new `OPENAI_COMPAT_BASE_URL`.

---

## Decision 2: Korean Language Enforcement via Character-Ratio Analysis

**Problem**  
LLMs accessed through OpenRouter consistently replied in English to Korean input, or mixed in CJK characters from Chinese. This broke the expected UX for Korean users even when the system prompt said "answer in Korean."

**Candidates considered**  
- A: Only rely on the system prompt ("respond in Korean always").  
- B: Post-process: detect the response language and retry if wrong.  
- C: Filter by model — only use models that reliably respond in Korean.

**Choice**  
Option B — character-ratio analysis in `core.py → assess_response_quality()` with one automatic retry.

**Rationale**  
Option A failed in practice: some models ignored it ~20% of the time. Option C locked the product to specific models and removed flexibility. A lightweight retry kept the provider-agnostic design while fixing the UX failure.

The detector counts Hangul (가-힣) vs CJK (Chinese characters) vs Latin characters. Three heuristics trigger a retry:
- `hangul_ratio_low`: too much Latin relative to Hangul
- `contains_cjk`: Chinese characters dominate
- `no_hangul`: pure English response to a Korean message

**Tradeoff**  
The retry doubles worst-case latency on failures (~1-2s extra). Accepted because the alternative was a broken Korean UX. The retry also carries an explicit language re-injection in the system prompt for the second attempt, which succeeds in >95% of cases.

**Retrospective**  
Writing regression tests (`tests/test_language_guard.py`) for the detection thresholds was critical. Three times the thresholds needed tuning when a new model started returning Korean-English hybrid responses that fooled earlier versions of the check.

---

## Decision 3: JSONL Append-Only Log as the Memory Backend

**Problem**  
The AI needed memory across sessions. How do you give it relevant context from past conversations without adding a database?

**Candidates considered**  
- A: SQLite with a conversations table and full-text search.  
- B: A vector database (Chroma, Weaviate) with semantic embeddings.  
- C: Append-only JSONL log with keyword-based retrieval.

**Choice**  
Option C — `airu/memory.py` implements read/append helpers over plain JSONL files.

**Rationale**  
SQLite (A) would work but introduces schema migrations, connection management, and a gap between the dev and prod environments. A vector DB (B) would give better recall but requires running an additional service, running embeddings on every message, and significant operational complexity — all for a solo project.

JSONL with keyword retrieval is inspectable in a text editor, trivially backed up (`cp`), and has no external dependencies. The retrieval strategy scans the tail of the log (most recent ~5000 characters), scores entries by word overlap with the current query, and injects the top-k matches. This works well enough for conversational context where recency matters most.

**Tradeoff**  
Deep retrieval (months-old entries) is unreliable because the tail window cuts them off. Semantic similarity is not captured — "car accident" won't match a past entry about "vehicle collision." Accepted as an intentional scope limitation for v1.

**Retrospective**  
The JSONL format turned out to be unexpectedly useful for the eval pipeline: the same file feeds both the memory retrieval and the eval survey analysis. If I were to scale beyond a single server, I'd replace this with a proper vector store, but for the current load it has never been the bottleneck.

---

## Decision 4: Folder-Based Workspace Stored as Per-User JSON

**Problem**  
Users wanted to organise conversations into folders — similar to the folder structure in ChatGPT. The question was where and how to persist this structure.

**Candidates considered**  
- A: Database table (conversations with folder_id FK).  
- B: One JSON file per folder.  
- C: One JSON file per user containing the full folder/chat tree.

**Choice**  
Option C — `workspaces/user/{user_id}.json` (or `guest/{client_id}.json` for anonymous users).

**Rationale**  
At the user scale AIRU is designed for (tens to low hundreds of users), the entire workspace for one user fits comfortably in a single JSON file. Reading and writing it is a single I/O operation. The frontend already maintains the full workspace state in memory (JavaScript), so the API contract is simply "POST your current workspace state, receive the saved state back." This is a CRDT-adjacent pattern: last-write-wins per user, no merge conflicts.

Option B would require listing directories on every workspace load. Option A would require a schema and ORM.

**Tradeoff**  
If a user accumulates thousands of long conversations, the single file grows large (potentially MBs) and the full read/write cost increases linearly. Accepted for v1; migration to a DB-backed approach would be straightforward since the JSON schema already maps cleanly to relational tables.

**Retrospective**  
The guest fallback path (`guest/{client_id}.json`) required careful handling: when an anonymous user logs in, the system migrates the guest workspace to their user-scoped file. This edge case took two bug fixes to get right and is now covered by the workspace migration logic in `_load_request_workspace()`.

---

## Decision 5: Caddy as the Reverse Proxy Instead of Nginx

**Problem**  
Production needs HTTPS. Nginx is the standard choice, but TLS setup with Let's Encrypt requires certbot, cron renewal, and manual config.

**Candidates considered**  
- A: Nginx + certbot (standard, lots of documentation).  
- B: Caddy (automatic TLS, minimal config).  
- C: Traefik (powerful but heavyweight for a single service).

**Choice**  
Option B — Caddy 2.

**Rationale**  
Caddy handles certificate issuance and renewal automatically via ACME (Let's Encrypt) with zero configuration beyond specifying the domain name. The entire proxy config for AIRU is 8 lines:

```caddy
airuchat.com, www.airuchat.com {
    encode zstd gzip
    reverse_proxy airu-web:8000
}
```

Nginx would require a separate certbot container, a renewal cron job, and manual cert path wiring. For a solo operator, eliminating that operational surface area was worth the tradeoff of using a less-documented option.

**Tradeoff**  
Less community documentation and fewer production examples compared to Nginx. Edge cases (e.g. certificate revocation, wildcard certs) require learning Caddy-specific patterns. Accepted because AIRU's proxy needs are simple.

**Retrospective**  
Caddy has renewed the TLS certificate automatically on every cycle since deployment without any intervention. The `encode zstd gzip` line alone reduced transfer sizes for the JS/CSS assets by ~60%.

---

## Decision 6: Vanilla JavaScript Frontend (No Framework)

**Problem**  
The web chat interface is stateful (conversation history, folder tree, active chat, sync state). I needed to choose a frontend approach.

**Candidates considered**  
- A: React (industry standard, component model, large ecosystem).  
- B: Vue (lighter than React, progressive adoption).  
- C: Vanilla JS with direct DOM manipulation.

**Choice**  
Option C — plain JavaScript, no build step.

**Rationale**  
At the start of the project I had limited frontend experience and wanted to understand what was happening in the browser. Frameworks abstract that away. Without a build step, I could edit `webapp/app.js` and reload instantly — no `npm run dev`, no Webpack, no TypeScript compilation.

The chat UI is also a single page with limited component reuse. The complexity that justifies a framework (routing, large component trees, complex state lifting) is absent. The full `app.js` is ~1500 lines and handles everything: WebSocket-style API polling, workspace sync, folder drag logic, and message rendering.

**Tradeoff**  
No reactivity system: DOM updates are manual and verbose. No component encapsulation: adding a new UI element means careful placement in a large file. If the project scales significantly, a migration to a framework would be worthwhile. For current scope, the zero-dependency approach has no build failures, no vulnerability alerts from `npm audit`, and sub-10ms page loads.

**Retrospective**  
The most painful part was implementing real-time streaming response rendering (showing text as it arrives) without a framework. I built a custom token-accumulation pattern that appends to a single DOM node. It works, but it was tedious. If I were starting over with more time, I'd consider Preact for its near-zero bundle size and React-compatible API.

---

## Decision 7: Unified Log as a Shared Source for Memory, Evals, and Audit

**Problem**  
The system has three separate consumers of conversation data: the memory retrieval system, the evaluation survey pipeline, and operational logging. Should these be separate write paths or share a single log?

**Candidates considered**  
- A: Separate JSONL files per consumer (memory.jsonl, eval_log.jsonl, web_chat_log.jsonl).  
- B: One unified log that all consumers append to and read from.

**Choice**  
Option B — `logs/unified_all_logs.jsonl` as the single source of truth.

**Rationale**  
Three separate files mean three write paths in every code path that records a turn. If one write fails or is forgotten, data is inconsistent across consumers. With a unified log, every turn is appended once and all consumers query the same file. The eval survey pipeline can find the exact exchange a user rated by matching timestamps and session IDs. The memory retrieval system sees the full context, not just a filtered subset.

**Tradeoff**  
The unified log grows faster than individual files and contains all sources mixed together. Queries must filter by `source` and `session_id` fields. Accepted because the log is append-only and the filtering overhead is negligible at current scale.

**Retrospective**  
Keeping `source` and `session_id` metadata on every entry turned out to be essential. When debugging a memory retrieval bug (it was injecting entries from the wrong session), having both fields in every entry made the diagnosis immediate.

---

*Last updated: 2026-05-24*
