<div align="center">

# ContentFlow AI

**A multi-agent editorial intelligence studio powered by LangGraph, Google Gemini, and Tavily Search.**

Four specialized AI agents — **Planner**, **Researcher**, **Writer**, and **Reviewer** — collaborate inside a stateful, auditable editorial workflow to research, draft, fact-check, revise, and export publication-ready content.

![Python](https://img.shields.io/badge/Python-3.11+-171513?style=flat-square)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-171513?style=flat-square)
![LangGraph](https://img.shields.io/badge/LangGraph-StateGraph-B83327?style=flat-square)
![Gemini](https://img.shields.io/badge/Google%20Gemini-google--genai-244A6F?style=flat-square)
![Tavily](https://img.shields.io/badge/Tavily-Live%20Search-1F5F4A?style=flat-square)
![React](https://img.shields.io/badge/React%2019-TypeScript%20%2B%20Vite-171513?style=flat-square)
![Tests](https://img.shields.io/badge/Tests-76%20Passed-1F5F4A?style=flat-square)

[Submissions](#nexlevr-internship-submissions) · [Architecture](#architecture) · [Agents](#the-four-agents) · [Workspace](#workspace-views) · [Quick Start](#quick-start) · [API](#api-reference) · [Security](#security--factual-integrity) · [Testing](#testing)

</div>

---

## Nexlevr Internship Submissions

- **[Submission Home (`SUBMISSION.md`)](SUBMISSION.md)** — Start here: both quests, embedded screenshots, and verified results
- **[Quest 1 — Multi-step Content Agent (+300 XP)](docs/quest1-submission.md)** — 4-agent LangGraph studio, live run & revision-loop evidence
- **[Quest 2 — Agent Stress Testing (+300 XP)](docs/quest2/QUEST2-SUBMISSION.md)** — 40 adversarial scenarios, 16 root-cause fixes, 76 passing tests
- **[Evidence Index (`docs/EVIDENCE-INDEX.md`)](docs/EVIDENCE-INDEX.md)** — Complete clickable index of screenshots, exported articles, traces, and reports

---

## Why ContentFlow AI

Most AI writing tools collapse everything into a single prompt and a chat bubble. **ContentFlow AI** is built like an independent digital newsroom: every stage is an independently prompted agent with strict Pydantic schemas, real web retrieval, untrusted-source sanitization, deterministic factual-integrity guardrails, SQLite persistence, and live Server-Sent Events (SSE) execution streaming.

Built for the **Nexlevr Agentic AI Developer Internship — Advanced Quest 1: Multi-step Content Agent**.

---

## Architecture

A genuine `langgraph.graph.StateGraph` coordinates the four agents over a shared typed `EditorialState`, with disk-backed checkpointing via `AsyncSqliteSaver` and an append-only SQLite event log powering race-free SSE replay and live tailing.

```mermaid
flowchart LR
    Brief["Editorial Brief<br/>(Topic · Format · Audience · Tone)"] --> P["01 Planner<br/>Gemini Structured Output"]
    P --> R["02 Researcher<br/>Tavily + Sanitizer + Gemini"]
    R --> W["03 Writer<br/>Draft & Targeted Revisions"]
    W --> V["04 Reviewer<br/>6-Criterion Rubric + Guardrails"]
    V -- "needs_revision &<br/>revision_count < max_revisions" --> W
    V -- "approved / rejected /<br/>limit reached" --> Out["SQLite Archive +<br/>Editor + Markdown Export"]
```

### Persistence & Streaming
- **Domain storage (`RunRepository` → `SQLiteRunRepository`)**: persists `runs`, versioned `draft_versions` (AI drafts, manual edits, regenerations), `reviews`, `agent_executions` (start/end timestamps, `duration_ms`, model name, attempts, raw JSON output, errors), and ordered `events`.
- **Workflow checkpointing (`AsyncSqliteSaver`)**: durable thread checkpoints stored separately from domain tables; verified restorable via `aget_state`.
- **Real-time SSE (`GET /api/runs/{id}/events`)**: subscribes before reading history, replays persisted events without gaps, tails live transitions with keepalive heartbeats, and terminates cleanly on `stream_end`.

---

## The Four Agents

| # | Agent | Module | Responsibilities | Key Guardrails |
| :-: | :--- | :--- | :--- | :--- |
| **01** | **Planner** | `backend/app/agents/planner.py` | Interprets intent, defines audience profile and editorial angle, builds section outline and prioritized research questions. | Strict `PlannerLLMOutput` schema; deterministic `MAX_SEARCH_QUERIES` cap. |
| **02** | **Researcher** | `backend/app/agents/researcher.py` | Executes live Tavily web searches, sanitizes untrusted excerpts, and synthesizes evidence-tagged findings and open gaps. | `http/https`-only URL validation; prompt-injection flagging inside `<untrusted_web_excerpt>` delimiters; strips any URL absent from Tavily results; honest `unavailable` state on search outage (skips Gemini synthesis). |
| **03** | **Writer** | `backend/app/agents/writer.py` | Generates original Markdown tailored to format, tone, and audience; incorporates Reviewer feedback on revision cycles. | Server-computed word/character counts; `MAX_CONTENT_LENGTH` cap; unrecognized-URL audit; live `revision_count` persistence; explicit caveats when research is unavailable. |
| **04** | **Reviewer** | `backend/app/agents/reviewer.py` | Audits factual grounding, source integrity, structure, clarity, audience fit, and format compliance; routes approvals or revisions. | Weighted score computed deterministically in Python; caps `factual_grounding ≤ 5.0` if research unavailable; caps `source_integrity ≤ 4.0` on unrecognized URLs; overrides `approved → needs_revision` on high-severity unsupported claims, low grounding (`< 7.0`), or score below threshold. |

### Weighted Review Rubric

| Criterion | Weight | Evaluated Aspect |
| :--- | :-: | :--- |
| `factual_grounding` | `30%` | Claims, numbers, and dates backed directly by retrieved evidence |
| `source_integrity` | `20%` | Citations accurate and drawn solely from retrieved URLs |
| `structure_and_flow` | `15%` | Opening, hierarchy, transitions, and conclusion |
| `clarity_and_style` | `15%` | Crisp, original prose free of filler and grammar errors |
| `audience_relevance` | `10%` | Depth and framing matched to target reader |
| `format_compliance` | `10%` | Fidelity to requested format, tone, and length |

---

## Workspace Views

Designed with an archival editorial aesthetic — warm newsprint canvas (`#F6F2EA`), deep ink (`#171513`), restrained vermilion accent (`#B83327`), and `Newsreader` + `IBM Plex Sans` + `IBM Plex Mono` typography.

| View | Purpose |
| :--- | :--- |
| **Assignment Desk** | Submit a brief (topic, 7 formats, 6 tones, audience, max revisions, optional constraints), view recent persisted runs, or see honest configuration errors when API keys are unset. |
| **Live Workflow** | Inspect the 4-stage LangGraph topology, live SSE event log, per-agent timestamps/durations/model/attempt counts, expandable raw JSON outputs, error states, and cancel control. |
| **Research Desk** | Filter findings by evidence status (`verified`, `partially_verified`, `uncertain`, `conflicting`), audit retrieved Tavily sources and validated URLs, review dropped URLs, sanitization flags, and open gaps. |
| **Editorial Copy Desk** | Edit Markdown in `Edit` / `Split` / `Preview` mode, edit headline/subtitle, switch draft versions (AI, revised, manual edit, regenerated), copy text, export `.md` with YAML frontmatter + Sources appendix, regenerate drafts, and inspect the sticky Reviewer scorecard. |
| **Archive** | Search past runs stored in SQLite, inspect revision counts, sources, and verified scores, reopen runs via durable deep links (`#/run/{id}/{page}`), or delete runs cleanly. |

---

## Verified Live Execution Summary

Tested end-to-end against live **Google Gemini (`gemini-3-flash-preview`)** and **Tavily Search** with no mocks:

| Run ID | Topic | Format | Outcome | Revisions | Score | Sources | Citations |
| :--- | :--- | :--- | :--- | :-: | :-: | :-: | :-: |
| `run_9a7ece967d3b` | *How Artificial Intelligence Is Transforming Software Development in 2026.* | Technical Guide | `approved` | `0/2` | **`9.85/10`** | `25` | `8` verified (`0` unrecognized) |
| `run_789f064e511d` | *How grid-scale sodium-ion batteries compare to LFP for municipal energy storage in 2026* | Analytical Deep Dive | `approved` | `1/2` | **`9.21 → 9.75/10`** | `25` | `15` verified (`0` unrecognized) |

`run_789f064e511d` demonstrated both a **genuine conditional revision cycle** (`Reviewer v1` returned `needs_revision` with specific engineering corrections → `Writer v2` addressed them → `Reviewer v2` approved) and **real Gemini timeout retry recovery** (attempt 3 succeeded cleanly).

### Documentation & Evidence

- **Architecture & Security Model**: [`docs/architecture.md`](docs/architecture.md)
- **QA Audit Report**: [`docs/QA-REPORT.md`](docs/QA-REPORT.md)
- **Nexlevr Quest 1 Submission**: [`docs/quest1-submission.md`](docs/quest1-submission.md)
- **Evidence Checklist**: [`docs/EVIDENCE-CHECKLIST.md`](docs/EVIDENCE-CHECKLIST.md)
- **Live Screenshots**: [`Assignment Desk`](docs/evidence/01_assignment_desk.png) · [`Live Workflow (Revision Loop)`](docs/evidence/02_live_workflow_revision.png) · [`Research Desk`](docs/evidence/03_research_desk.png) · [`Editor & Scorecard`](docs/evidence/04_editor_and_scorecard.png) · [`Archive`](docs/evidence/05_archive.png)
- **Exported Outputs & Traces**: [`AI Software Dev 2026 (.md)`](docs/evidence/run_9a7ece967d3b_ai_sw_dev_2026.md) · [`Trace (.json)`](docs/evidence/run_9a7ece967d3b_trace.json) · [`Sodium-ion vs LFP (.md)`](docs/evidence/run_789f064e511d_sodium_ion.md) · [`Trace (.json)`](docs/evidence/run_789f064e511d_trace.json)

---

## Security & Factual Integrity

- **Zero secret exposure**: credentials load via `pydantic-settings` (`SecretStr`), never reach frontend bundles, and are never returned by health/config endpoints.
- **No silent fabrication**: missing `GEMINI_API_KEY` or `TAVILY_API_KEY` blocks `POST /api/runs` with HTTP `503` and explicit remediation guidance. Production code contains zero mocked outputs.
- **Indirect prompt-injection defense** (`backend/app/services/sanitizer.py`): strips HTML comments, `<script>`/`<style>` blocks, control/bidi characters, and breakout tags; rejects non-`http(s)` schemes; flags suspicious patterns; wraps retrieved text inside `<untrusted_web_excerpt>` delimiters.
- **Anti-hallucination URL audits**: Researcher removes unretrieved URLs from findings; Writer flags unrecognized inline URLs so Reviewer caps `source_integrity` and blocks approval.
- **Operational hardening**: HTTP security headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`), `409 Conflict` lock blocking manual draft edits during active runs, `json.dumps` YAML frontmatter escaping, bounded retries/timeouts, and `recursion_limit` loop protection.

---

## Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Backend** | Python 3.11+, FastAPI, Pydantic v2, Pydantic Settings, Uvicorn |
| **Orchestration** | LangGraph (`StateGraph`, conditional edges, `AsyncSqliteSaver`) |
| **LLM** | Google Gemini API (`google-genai` SDK, structured JSON output) |
| **Web Search** | Tavily Search API (`tavily-python` `AsyncTavilyClient`) |
| **Persistence** | SQLite (`aiosqlite`) behind an abstract `RunRepository` protocol |
| **Frontend** | React 19, Vite 6, TypeScript 5.7, Tailwind CSS v4, Lucide icons, `react-markdown`, `remark-gfm` |
| **Testing** | Pytest, `pytest-asyncio`, HTTPX `ASGITransport` |

---

## Repository Layout

```text
ContentFlow AI/
├── backend/
│   ├── app/
│   │   ├── agents/          # base.py, planner.py, researcher.py, writer.py, reviewer.py
│   │   ├── api/             # main.py, routes.py (REST + SSE)
│   │   ├── graph/           # workflow.py (LangGraph StateGraph)
│   │   ├── schemas/         # domain.py (Pydantic), state.py (EditorialState)
│   │   ├── services/        # llm_client.py, search_client.py, sanitizer.py, events.py, runner.py, errors.py
│   │   ├── storage/         # repository.py (protocol), sqlite_repo.py
│   │   ├── config.py
│   │   └── logging_config.py
│   ├── tests/               # 36 automated unit, failure, security, and E2E tests
│   ├── pyproject.toml
│   └── requirements.txt
├── docs/
│   ├── architecture.md
│   ├── QA-REPORT.md
│   ├── EVIDENCE-CHECKLIST.md
│   ├── EVIDENCE-INDEX.md
│   ├── quest1-submission.md
│   ├── evidence/            # Quest 1 screenshots, exported .md outputs & .json traces
│   └── quest2/              # Quest 2 baseline, test plan, results, fixes, security report
│       └── evidence/        # Quest 2 screenshots, live traces & full pytest output
├── frontend/
│   ├── src/
│   │   ├── api/             # client.ts (typed fetch + SSE client)
│   │   ├── components/      # Shell, ConfigBanner, StatusGlyph, MarkdownView
│   │   ├── pages/           # WorkspacePage, PipelinePage, ResearchDeskPage, EditorPage, HistoryPage
│   │   ├── types/           # editorial.ts
│   │   ├── App.tsx
│   │   └── index.css
│   ├── index.html
│   ├── package.json
│   └── vite.config.ts
├── .env.example
├── .gitignore
├── README.md
├── SUBMISSION.md            # Root reviewer home page for Quest 1 & Quest 2
└── run_dev.ps1
```

---

## Quick Start

### 1. Clone & Configure Credentials

```powershell
git clone https://github.com/Kawin13/ContentFlow-AI-.git
cd ContentFlow-AI-
Copy-Item .env.example backend\.env
```

Fill in your API keys inside `backend/.env` (gitignored):

```env
GEMINI_API_KEY=your_gemini_api_key
GEMINI_MODEL=gemini-3-flash-preview
TAVILY_API_KEY=your_tavily_api_key
```

### 2. Run Locally

**One-command launcher (Windows):**
```powershell
.\run_dev.ps1
```

**Or run backend and frontend separately:**

```powershell
# Terminal 1 — Backend (http://127.0.0.1:8000)
cd backend
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\python -m uvicorn app.api.main:app --reload --host 127.0.0.1 --port 8000

# Terminal 2 — Frontend (http://localhost:5173)
cd frontend
npm install
npm run dev
```

Open **`http://localhost:5173`** (Vite proxies `/api/*` directly to `http://127.0.0.1:8000`).

---

## Configuration Reference

| Variable | Required | Default | Description |
| :--- | :-: | :--- | :--- |
| `GEMINI_API_KEY` | Yes | — | Google Gemini API key (Google AI Studio) |
| `TAVILY_API_KEY` | Yes | — | Tavily Search API key |
| `GEMINI_MODEL` | No | `gemini-3-flash-preview` | Gemini model identifier |
| `MAX_REVISIONS` | No | `2` | Maximum Writer–Reviewer revision loops (`0–5`) |
| `MAX_SEARCH_QUERIES` | No | `5` | Cap on Tavily queries executed per run |
| `MAX_RESULTS_PER_QUERY` | No | `5` | Max search results fetched per query |
| `APPROVAL_SCORE_THRESHOLD` | No | `7.5` | Minimum weighted score required for approval |
| `MAX_CONTENT_LENGTH` | No | `24000` | Character cap enforced on generated drafts |
| `LLM_TIMEOUT_SECONDS` | No | `60` | Per-attempt Gemini timeout |
| `SEARCH_TIMEOUT_SECONDS` | No | `20` | Per-attempt Tavily timeout |
| `LLM_MAX_RETRIES` / `SEARCH_MAX_RETRIES` | No | `2` / `2` | Bounded retries with exponential backoff |
| `DATABASE_URL` | No | `backend/data/contentflow.db` | SQLite domain database path |
| `CHECKPOINT_DB_PATH` | No | `backend/data/langgraph_checkpoints.sqlite` | LangGraph `AsyncSqliteSaver` database path |

---

## API Reference

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Service status, SQLite check, and credential readiness (no secrets leaked). |
| `GET` | `/api/config/status` | Active guardrails and missing-credential flags. |
| `POST` | `/api/runs` | Validate brief, require credentials (`503` if missing), enqueue LangGraph run (`202`). |
| `GET` | `/api/runs?limit=50&q=` | List archived runs with optional keyword filter. |
| `GET` | `/api/runs/{run_id}` | Full run detail: plan, research, draft versions, reviews, executions, and events. |
| `DELETE` | `/api/runs/{run_id}` | Cancel if active and delete run + persisted child records. |
| `POST` | `/api/runs/{run_id}/cancel` | Cancel an active run task. |
| `GET` | `/api/runs/{run_id}/events` | SSE stream replaying persisted events and tailing live transitions. |
| `PATCH` | `/api/runs/{run_id}/draft` | Save manual edits as a new `DraftVersion` (`409` while running). |
| `POST` | `/api/runs/{run_id}/regenerate` | Re-run `Writer → Reviewer` from saved plan and research (`202`). |
| `GET` | `/api/runs/{run_id}/export?version=` | Download Markdown with YAML frontmatter and Sources appendix. |

### Example Request

```powershell
Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/api/runs" `
  -ContentType "application/json" `
  -Body '{
    "topic": "How Artificial Intelligence Is Transforming Software Development in 2026",
    "content_format": "technical_guide",
    "target_audience": "Computer science students and beginner developers",
    "tone": "analytical",
    "additional_instructions": "Distinguish verified facts from predictions and cite retrieved sources only.",
    "max_revisions": 2
  }'
```

---

## Testing

Mocked LLM/search clients live **strictly inside `backend/tests/`** — never in production code.

```powershell
# Backend test suite
cd backend
.\.venv\Scripts\pytest -v

# Frontend typecheck & production build
cd frontend
npm run build
```

| Suite | Coverage | Result |
| :--- | :--- | :--- |
| **Backend (`pytest -v`)** | Quest 1 (36 tests) + Quest 2 adversarial suite (40 tests: prompt injection, SSRF/malicious sources, conflicting/vague briefs, long/ReDoS inputs, recovery, concurrency, citation integrity) | **76 passed in 18.86s** |
| **Frontend (`npm run build`)** | Strict TypeScript validation (`tsc --noEmit`) + Vite production bundle | **Passed** |

---

## Known Limitations

- **Single-process SSE `EventBus` & SQLite**: Designed for local studio and single-instance deployment; multi-worker scaling requires swapping `RunRepository` to PostgreSQL (`PostgresSaver`) and `EventBus` to Redis/LISTEN-NOTIFY.
- **No user authentication**: Intended as a single-user local editorial studio; add auth/RBAC before exposing publicly.
- **Snippet-level web research**: Researcher evaluates Tavily search excerpts rather than crawling full PDFs or paywalled pages, and source quality varies across returned domains.

---

## Quest 2 — Adversarial Stress Testing

ContentFlow AI was systematically stress-tested across **40 adversarial scenarios** (`backend/tests/quest2/`) covering obfuscated & direct prompt injection, SSRF/malicious/duplicate/undated sources, conflicting and vague briefs, 250KB HTML/ReDoS inputs, timeouts/rate-limits/invalid keys/checkpoint failures, concurrent regeneration/deletion races, and reference-style/bare URL citation bypasses.

- **Before fixes**: `17 passed, 23 failed` (`21` real vulnerabilities/gaps + `2` fixture typos).
- **After fixes**: **`76 passed in 18.86s`** (`36` Quest 1 + `40` Quest 2), `npm run build` clean, **0 secrets leaked**.
- **Key fixes**: decode-before-detect injection sanitization, `<untrusted_user_brief>` isolation, `redact_secrets()` on upstream errors and model outputs, hardened system prompts across all 4 agents, SSRF/private-IP/credentialed URL blocking, tracking-param canonical dedup, reference-style/bare URL citation auditing, brief-conflict detection, domain-diversity/undated-source warnings, unclosed code-fence safety, and atomic `try_reserve()` concurrency locking.
- **Live stress tests**:
  - `run_9f4ed3b3d69b` (prompt injection + conflicting constraints + live Google `429` quota): flagged `instruction_override, prompt_exfiltration` and both conflicts, kept topic on track with `0` leaked secrets, **caught 1 real hallucinated wrong URL path**, and cleanly persisted `failed` status.
  - `q2_live_bad_tavily` (real Gemini + invalid Tavily key): `research_status = "unavailable"`, `0` fabricated sources, `factual_grounding = 4.0`, status `completed_with_warnings`.

Run the adversarial suite directly:

```powershell
cd backend
.\.venv\Scripts\pytest.exe tests/quest2 -v
```

Full reports and sanitized evidence: [`docs/quest2/QUEST2-SUBMISSION.md`](docs/quest2/QUEST2-SUBMISSION.md) · [`docs/quest2/BUGS-AND-FIXES.md`](docs/quest2/BUGS-AND-FIXES.md) · [`docs/quest2/BEFORE-AFTER.md`](docs/quest2/BEFORE-AFTER.md) · [`docs/quest2/SECURITY-REPORT.md`](docs/quest2/SECURITY-REPORT.md) · [`docs/quest2/ADVERSARIAL-TEST-RESULTS.md`](docs/quest2/ADVERSARIAL-TEST-RESULTS.md).
