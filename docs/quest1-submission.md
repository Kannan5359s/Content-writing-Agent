# Nexlevr Agentic AI Developer Internship — Advanced Quest 1 Submission

**Project**: ContentFlow AI — Multi-Agent Editorial Intelligence System  
**Stack**: Python 3.11 · FastAPI · LangGraph · Google Gemini (`gemini-3-flash-preview` via `google-genai`) · Tavily Search · SQLite (`aiosqlite` + `AsyncSqliteSaver`) · React 19 · Vite 6 · TypeScript · Tailwind CSS v4

## 1. Problem & Product Design

ContentFlow AI models an independent digital editorial newsroom rather than a single-prompt chat wrapper. Four specialized, independently prompted agents run inside a stateful LangGraph `StateGraph`, backed by real web search, prompt-injection sanitization, deterministic Reviewer guardrails, SQLite persistence, and live Server-Sent Events (SSE). The UI uses an archival newsprint palette (`#F6F2EA` paper, `#171513` ink, `#B83327` vermilion accent, `Newsreader` + `IBM Plex Sans` + `IBM Plex Mono`).

## 2. How the Four Agents Collaborate

1. **AGENT 01 — Planner (`backend/app/agents/planner.py`)**: Decomposes user brief into objective, audience profile, editorial angle, section outline, constraints, and prioritized search queries (`MAX_SEARCH_QUERIES` enforced).
2. **AGENT 02 — Researcher (`backend/app/agents/researcher.py`)**: Runs real Tavily searches, validates strictly `http/https` URLs, sanitizes untrusted pages against indirect prompt injection, isolates excerpts in `<untrusted_web_excerpt>` tags, synthesizes attributed findings via Gemini, and strips any URL not returned by Tavily. Returns `research_status = "unavailable"` without calling Gemini if search fails completely.
3. **AGENT 03 — Writer (`backend/app/agents/writer.py`)**: Drafts original Markdown strictly from Planner output and verified Research findings (or revises using Reviewer feedback on cycle 2+), preserving inline citations, computing word/character counts server-side, capping draft length, and flagging unrecognized URLs.
4. **AGENT 04 — Reviewer (`backend/app/agents/reviewer.py`)**: Evaluates factual consistency, source integrity, structure, clarity, audience relevance, and format compliance. Python recomputes the weighted `overall_score` and enforces deterministic guardrails (capping `factual_grounding ≤ 5.0` if research unavailable, `source_integrity ≤ 4.0` on unrecognized URLs, overriding `approved → needs_revision` on high-severity unsupported claims, low grounding, or score below threshold).

## 3. Stateful Orchestration & Verification

- Genuine `langgraph.graph.StateGraph` (`backend/app/graph/workflow.py`) with `AsyncSqliteSaver` disk checkpoints (restoration verified via `aget_state`) and `recursion_limit`.
- Conditional routing (`route_after_review`) loops `Reviewer → Writer` on `needs_revision` up to `max_revisions`, halting cleanly on `approved`, `rejected`, or loop limit.
- Live SSE stream (`GET /api/runs/{id}/events`) replays persisted database events and tails real transitions with coalesced UI refreshes.
- Full test suite (`pytest -v`): **36 passed in 10.31s**.
- Production frontend build (`npm run build`): **passed** (`dist/assets/index-DQ9pd24g.js`, `471.61 kB`, `7.18s`).

## 4. Genuine Live Execution Evidence

### Live Run 1 — Phase 5 Benchmark Brief (`run_9a7ece967d3b`)
- **Topic**: *How Artificial Intelligence Is Transforming Software Development in 2026.*
- **Result**: `approved` · **`9.85/10`** · `0/2` revisions · `25` real Tavily sources · `5` findings · `932` words · `8` verified inline citations · `0` unrecognized URLs
- **Timings**: `planner#c1` `13.05s` → `researcher#c1` `16.86s` → `writer#c1` `16.47s` → `reviewer#c1` `17.95s` (`64.32s` total, all 1 attempt)
- **Artifacts**: [run_9a7ece967d3b_ai_sw_dev_2026.md](evidence/run_9a7ece967d3b_ai_sw_dev_2026.md) · [run_9a7ece967d3b_trace.json](evidence/run_9a7ece967d3b_trace.json) · [03_research_desk.png](evidence/03_research_desk.png) · [04_editor_and_scorecard.png](evidence/04_editor_and_scorecard.png)

### Live Run 2 — Real Conditional Revision Loop (`run_789f064e511d`)
- **Topic**: *How grid-scale sodium-ion batteries compare to LFP for municipal energy storage in 2026*
- **Result**: `approved` · **`v1: 9.21/10 (needs_revision) → v2: 9.75/10 (approved)`** · `1/2` revisions · `25` real Tavily sources · `1,433` words · `15` verified citations · `0` unrecognized URLs
- **Reviewer v1 Real Corrections Applied by Writer v2**: Expand Layered Oxide / Polyanion (NFPP) / Prussian Blue cathode families; detail aluminum vs copper current collector cost mechanics; address Prussian Blue commercialization risks; cite 2026 capacity targets from retrieved sources.
- **Timings**: `planner#c1` `11.75s` → `researcher#c1` `15.58s` → `writer#c1` `17.83s` → `reviewer#c1` `9.84s` → `writer#c2` `22.05s` → `reviewer#c2` `136.48s` (3 attempts — real Gemini timeout retry recovery succeeded)
- **Artifacts**: [run_789f064e511d_sodium_ion.md](evidence/run_789f064e511d_sodium_ion.md) · [run_789f064e511d_trace.json](evidence/run_789f064e511d_trace.json) · [02_live_workflow_revision.png](evidence/02_live_workflow_revision.png) · [01_assignment_desk.png](evidence/01_assignment_desk.png) · [05_archive.png](evidence/05_archive.png)

Full audit findings, bugs fixed, and honest limitations are documented in [QA-REPORT.md](QA-REPORT.md) and [EVIDENCE-CHECKLIST.md](EVIDENCE-CHECKLIST.md).
