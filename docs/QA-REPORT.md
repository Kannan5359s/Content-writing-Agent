# ContentFlow AI — QA Audit & Verification Report

**Date**: 2026-12-27

**Scope**: End-to-end QA, security audit, live Gemini + Tavily verification, and submission readiness for the **Nexlevr Advanced Quest 1 baseline**.

**Post-Quest 2 Update**: Following this baseline audit, **40 adversarial stress tests** and **16 hardening fixes** were completed in Quest 2 — see [`docs/quest2/QUEST2-SUBMISSION.md`](quest2/QUEST2-SUBMISSION.md) and [`docs/quest2/evidence/pytest_after_fixes.txt`](quest2/evidence/pytest_after_fixes.txt) for the latest combined **`76 passed in 18.86s`** result. Historical Quest 1 baseline metrics below are preserved verbatim.

## 1. Executive Summary

| Check | Result |
| --- | --- |
| Backend automated suite (Quest 1 baseline, `pytest -v`) | **PASSED — 36 passed in 10.31s** (0 failed; latest combined Quest 1 + 2: **76 passed in 18.86s**) |
| Frontend TypeScript + Vite build (`npm run build`) | **PASSED** (`dist/assets/index-DQ9pd24g.js`, 471.61 kB, 7.18s) |
| Live Gemini API (`gemini-3-flash-preview`) | **PASSED** (structured Pydantic JSON verified across all 4 agents) |
| Live Tavily Search API | **PASSED** (25 real HTTP/HTTPS sources retrieved per live run) |
| Complete Phase 5 Live Workflow (`run_9a7ece967d3b`) | **PASSED** (`approved`, `9.85/10`, 932 words, 8 verified citations, 0 unrecognized URLs, 64.3s total) |
| Live Revision Loop Verification (`run_789f064e511d`) | **PASSED** (`v1: 9.21 needs_revision → v2: 9.75 approved`, 1 revision cycle, real Gemini timeout retry recovery on attempt 3) |
| Server restart SQLite persistence | **PASSED** (`run_789f064e511d` persisted intact across FastAPI restart) |
| Security & secret hygiene | **PASSED** (0 secret hits outside `backend/.env`; security headers verified; prompt-injection sanitizer + URL checks + YAML escaping verified) |
| Browser console (fresh load after fixes) | **PASSED** (0 errors, 0 warnings) |
| Git / GitHub repository | **PUBLISHED** — https://github.com/Kawin13/ContentFlow-AI- (`main`, Quest 1 evidence preserved) |

## 2. Issues Discovered & Fixes Implemented

Total distinct issues identified and resolved during build + QA (including live run monitoring and Playwright inspection):

| # | Severity | Issue | Root Cause | Fix |
| --- | --- | --- | --- | --- |
| 1 | High | Default model `gemini-flash-latest` returned `503 UNAVAILABLE` and `gemini-2.5-flash` returned `404` on this account | Endpoint availability / high-demand spike on alias | Verified live models; switched default to `gemini-3-flash-preview` in `backend/.env`, `.env.example`, `config.py`, and `README.md`. |
| 2 | High | Manual draft edit (`PATCH /api/runs/{id}/draft`) could race with an actively running `Writer` node | Missing active-task guard before computing `latest.version + 1` | Added `409 Conflict` check via `runner.is_running(run_id)` in `routes.py` + regression test. |
| 3 | High | Hash deep-link navigation between two different runs (`#/run/A/... → #/run/B/...`) reverted URL back to `A` | `onHashChange` called async `loadRun(B)` without synchronously updating `activeRunId`, so `writeHash` overwrote the hash with old `A` | Updated `onHashChange` in `App.tsx` to call `setActiveRunId(parsed.runId)` synchronously before `loadRun`. |
| 4 | High | `EditorPage` initialization triggered a 1-frame empty flash, and an intermediate fix briefly caused TDZ `ReferenceError` | `useState` referenced `activeDraft` before declaration; initial values waited for `useEffect` | Computed `initialDraft` before `useState` hooks; verified 0 console errors/warnings on fresh load. |
| 5 | Medium | `reviewer#c2` took 136s across 3 attempts due to a 60s timeout on attempt 1 | Full 1,200-char snippets across 25 Tavily sources inflated prompt payload on revision cycles | Ordered cited sources first and trimmed snippets to 700 chars inside `reviewer.py`. Result: Phase 5 Reviewer finished in 17.95s on attempt 1. |
| 6 | Medium | Live `revision_count` stayed `0/2` in UI while `writer#c2` / `reviewer#c2` executed | `revision_count` was persisted only when the terminal workflow status was written | Persisted `revision_count` immediately in `writer.py` before invoking LLM on revision cycles. |
| 7 | Medium | Cancellation right after `POST /api/runs` returned `202` could miss marking run `cancelled` | `update_run_status("running")` ran before the `try/except asyncio.CancelledError` block | Moved `try:` above startup status update in `runner.py`; added cancellation regression test. |
| 8 | Medium | SSE replay burst fired multiple redundant `GET /api/runs/{id}` calls | Every replayed `agent_started`/`agent_completed` event triggered immediate `loadRun` | Coalesced `loadRun` calls in `App.tsx` with a 180ms debounce timer. |
| 9 | Medium | Unsaved edits in `EditorPage` could be clobbered if `drafts.length` changed | Auto-selection `useEffect` switched to latest draft unconditionally | Guarded auto-advance with `if (dirty) return;`. |
| 10 | Medium | Missing security headers on FastAPI responses | No response header middleware | Added `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and `Referrer-Policy: strict-origin-when-cross-origin` in `main.py` (verified live via `curl.exe`). |
| 11 | Low | YAML frontmatter in `.md` export only replaced `"` with `'` instead of proper escaping | Naive string formatting for `title` and `audience` | Switched to `json.dumps(..., ensure_ascii=False)` in `routes.py` + regression test. |
| 12 | Low | Running execution records displayed `"Waiting for execution."` subtitle | Missing `status === "running"` branch in `summarizeOutput` | Updated `PipelinePage.tsx` to display active model/search copy. |
| 13 | Low | Browser logged 2× `favicon.ico` 404 console errors | No favicon declared in `index.html` | Added inline SVG favicon matching the `ContentFlow` press mark. |
| 14 | Low | Route navigation retained previous scroll position; tall Research Desk & Editor rails left blank side space | Missing `window.scrollTo` on route change and non-sticky side rails | Added `window.scrollTo({ top: 0 })` in `App.tsx`, sticky `Evidence ledger` in `ResearchDeskPage.tsx`, and sticky `Standards Review` rail in `EditorPage.tsx`. |
| 15 | Low | Score rounding discrepancy (`9.8/10` on Assignment Desk vs `9.75/10` in Archive/Editor) | `toFixed(1)` in `WorkspacePage.tsx` vs `toFixed(2)` elsewhere | Standardized `WorkspacePage.tsx` to `toFixed(2)`. |
| 16 | Low | `Max Revisions` dropdown defaulted to `2` even if backend configured another value before health resolved | Local state not synced to fetched `config.max_revisions` | Added `useEffect` sync guarded by `revisionsTouched`. |

*(Two initial test assertion bugs were also fixed during initial build: `count_words` expected `6` instead of `5` words, and `test_api.py` matched the env-var name string inside `missing_credentials` instead of checking secret keys/values.)*

## 3. Automated Test Coverage (`backend/tests/`)

Command: `backend\.venv\Scripts\pytest.exe -v` → **36 passed in 10.31s**

- `test_planner.py`: Schema validation, priority query capping, malformed output handling.
- `test_researcher.py`: Fabricated URL stripping, deduplication, prompt-injection delimiter wrapping, total search outage honest `unavailable` mode.
- `test_writer.py`: Unrecognized URL flagging, length cap truncation, revision feedback propagation.
- `test_reviewer.py`: Exact Python weighted scoring, unavailable-research cap (`≤ 5.0`), unrecognized-URL cap (`≤ 4.0`), high-severity unsupported claim override, approval threshold override.
- `test_workflow.py`: First-pass approval, conditional `Writer → Reviewer → Writer → Reviewer` loop, `max_revisions` termination guard, rejected and unavailable-research routing stops.
- `test_sanitizer.py`: `http/https`-only URL validation, HTML/script/tag stripping, prompt-injection pattern detection, length cap, word count.
- `test_failures.py`: Missing Gemini/Tavily keys, Tavily URL filter & injection flags, Gemini retry after empty response, invalid JSON failure, `429` rate limit, `401` auth error, timeout, empty response.
- `test_api.py`: Honest HTTP `503` when credentials missing, no secret keys exposed, `422` payload validation, `404` missing run.
- `test_e2e_workflow.py`: Full API + SQLite + `AsyncSqliteSaver` run, revision cycle, SSE replay, manual edit (`v3`), Markdown export, regeneration (`v4`), history search, delete.
- `test_security_and_recovery.py`: Durable disk `AsyncSqliteSaver` checkpoint restoration (`aget_state`), active cancellation (`cancelled`), concurrent edit lock (`409`), security headers, mid-run LLM failure persistence (`failed`), extremely long input rejection (`422`), YAML escaping, Tavily auth error & empty result handling, bad SQLite path health check (`False`).

Mocks are used **strictly inside `backend/tests/`** — production code never returns mocked responses.

## 4. Live Integration Results

### Run A — Phase 5 Required Brief (`run_9a7ece967d3b`)
- **Topic**: `How Artificial Intelligence Is Transforming Software Development in 2026.`
- **Format / Tone / Audience**: `technical_guide` / `analytical` / `Computer science students and beginner developers`
- **Status**: `approved` · **Score**: `9.85/10` · **Revisions**: `0/2`
- **Research**: `complete` — `25` real Tavily sources, `5` findings, `5` queries, `0` dropped unverified URLs, `0` injection flags
- **Draft**: *The Architect’s Shift: A Technical Guide to Software Development in 2026* (`932` words, `8` verified inline citations, `0` unrecognized URLs)
- **Timings**: `planner#c1` `13.05s` → `researcher#c1` `16.86s` → `writer#c1` `16.47s` → `reviewer#c1` `17.95s` (all 1 attempt, `64.32s` total)
- **Evidence**: `docs/evidence/run_9a7ece967d3b_ai_sw_dev_2026.md`, `docs/evidence/run_9a7ece967d3b_trace.json`, `docs/evidence/03_research_desk.png`, `docs/evidence/04_editor_and_scorecard.png`

### Run B — Live Conditional Revision Loop (`run_789f064e511d`)
- **Topic**: `How grid-scale sodium-ion batteries compare to LFP for municipal energy storage in 2026`
- **Format / Tone / Audience**: `deep_dive` / `analytical` / `Municipal utility planners and grid storage engineers`
- **Status**: `approved` · **Scores**: `v1 = 9.21/10 (needs_revision) → v2 = 9.75/10 (approved)` · **Revisions**: `1/2`
- **Research**: `complete` — `25` real Tavily sources, `5` findings, `0` dropped unverified URLs
- **Draft v2**: *Beyond the Lithium Hegemony: A 2026 Comparative Analysis of Sodium-ion and LFP for Municipal Grid Storage* (`1,433` words, `15` verified citations, `0` unrecognized URLs)
- **Actual Reviewer v1 Corrections Applied by Writer v2**: Expand three cathode families (Layered Oxide, Polyanion/NFPP, Prussian Blue), elaborate aluminum vs copper current collector cost mechanics, discuss Prussian Blue commercialization risks, incorporate 2026 capacity targets from retrieved sources.
- **Timings**: `planner#c1` `11.75s` (1 att) → `researcher#c1` `15.58s` (1 att) → `writer#c1` `17.83s` (1 att) → `reviewer#c1` `9.84s` (1 att) → `writer#c2` `22.05s` (1 att) → `reviewer#c2` `136.48s` (3 att — **real Gemini timeout retry recovery observed and succeeded**)
- **Evidence**: `docs/evidence/run_789f064e511d_sodium_ion.md`, `docs/evidence/run_789f064e511d_trace.json`, `docs/evidence/02_live_workflow_revision.png`

## 5. Security & Editorial Quality Observations (Honest Limitations)

1. **API keys shared in chat**: Both `GEMINI_API_KEY` and `TAVILY_API_KEY` are stored strictly in gitignored `backend/.env` (0 occurrences in frontend `dist/` or other repo files), but because they were pasted in chat during setup, rotate both keys after final submission.
2. **Source quality variance & illustrative numbers**: In `run_9a7ece967d3b`, Tavily returned a mix of strong references (`owasp.org`, `arxiv.org`, `codesota.com`) and secondary blog/LinkedIn posts, and the prose included one illustrative un-cited scenario ("70% of the logic was written by an agent") that the Reviewer did not downgrade. Adding domain-tier weighting and stricter hypothetical-figure prompting is a worthwhile v2 enhancement.
3. **Exported Markdown heading level**: `run_9a7ece967d3b_ai_sw_dev_2026.md` contains `# Title` (added by exporter) followed by `# Introduction:...` emitted by Writer; demoting top-level `#` headings inside `content_markdown` during export is a minor cosmetic improvement left for v2.
4. **Git / GitHub publishing (resolved post-audit)**: Repository was initialized, scanned for secrets, and pushed to https://github.com/Kawin13/ContentFlow-AI- (`main`). See [`EVIDENCE-CHECKLIST.md`](EVIDENCE-CHECKLIST.md) for current submission status.
5. **Single-process SSE & SQLite scope**: In-memory `EventBus` + SQLite are ideal for local/single-instance editorial use; swap to Redis + PostgreSQL (`PostgresSaver`) for multi-worker production.
6. **No user authentication**: Local single-user studio; add auth/RBAC before exposing on the public internet.
7. **Tavily snippet markdown artifacts**: Raw retrieved snippets occasionally include `#` / `|` markdown characters when rendered verbatim on the Research Desk (escaped safely as plain text).
