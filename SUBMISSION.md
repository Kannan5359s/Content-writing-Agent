# ContentFlow AI
Multi-Agent Editorial Intelligence Studio

GitHub repository:  
https://github.com/Kawin13/ContentFlow-AI-

Final commit:  
`4d824363dde814ea1131c97cafad5456b2e55805`

> **Note for Reviewers:** Both Nexlevr Advanced quests share this single repository and live application, with **separate deliverables, evidence folders, and reports**. This page is organized so you can inspect both quests and all key proof within 2–3 clicks. For a complete file-by-file directory, see [`docs/EVIDENCE-INDEX.md`](docs/EVIDENCE-INDEX.md).

---

## Quick Navigation

- [Quest 1 — Multi-step Content Agent (+300 XP)](#quest-1--multi-step-content-agent-300-xp)
- [Quest 2 — Agent Stress Testing (+300 XP)](#quest-2--agent-stress-testing-300-xp)
- [Evidence Index](docs/EVIDENCE-INDEX.md) · [Main README](README.md) · [Architecture](docs/architecture.md)

---

## QUEST 1 — MULTI-STEP CONTENT AGENT (+300 XP)

**ContentFlow AI** is an editorial newsroom studio powered by four independently prompted AI agents running inside a stateful **LangGraph `StateGraph`** — using real **Google Gemini (`gemini-3-flash-preview`, `google-genai`)** calls and live **Tavily Search** retrieval, persisted in **SQLite (`aiosqlite` + `AsyncSqliteSaver`)**, and streamed to a React/TypeScript editorial workspace over **Server-Sent Events (SSE)**.

### Architecture & Workflow
- **01 Planner** (`backend/app/agents/planner.py`): turns user brief into audience framing, editorial angle, section outline, constraints, and prioritized search queries.
- **02 Researcher** (`backend/app/agents/researcher.py`): queries Tavily Search, sanitizes untrusted webpages, synthesizes attributed findings (`verified` / `partially_verified` / `uncertain` / `conflicting`), and strips any URL not returned by Tavily.
- **03 Writer** (`backend/app/agents/writer.py`): drafts/revises Markdown tailored to format, tone, and audience while citing only retrieved URLs and computing word/character counts server-side.
- **04 Reviewer** (`backend/app/agents/reviewer.py`): evaluates 6 weighted criteria (`factual_grounding` 30%, `source_integrity` 20%, `structure_and_flow` 15%, `clarity_and_style` 15%, `audience_relevance` 10%, `format_compliance` 10%) with deterministic Python score aggregation and guardrails that route weak/unverified drafts back to Writer.
- **Graph**: `START → planner → researcher → writer → reviewer → (needs_revision & revision_count < max_revisions ? writer : END)`.

### Verified Quest 1 Results (Baseline Completion)
- **Live Run — Phase 5 Benchmark (`run_9a7ece967d3b`)**: *The Architect’s Shift: A Technical Guide to Software Development in 2026* — **`approved`**, **`9.85/10`**, `0/2` revisions, `25` real Tavily sources, `5` findings, `932` words, `8` verified citations (`0` unrecognized URLs), `64.32s` total.
- **Live Run — Real Conditional Revision Loop (`run_789f064e511d`)**: *Beyond the Lithium Hegemony: A 2026 Comparative Analysis of Sodium-ion and LFP for Municipal Grid Storage* — **`approved`**, **`v1: 9.21/10 (needs_revision) → v2: 9.75/10 (approved)`**, `1/2` revisions, `25` real Tavily sources, `1,433` words, `15` verified citations (`0` unrecognized URLs), including real Gemini timeout retry recovery on `reviewer#c2` (attempt 3).
- **Backend Tests at Quest 1 Completion**: **`36 passed in 10.31s`** (baseline before Quest 2 additions).
- **Deliverables**: [`docs/quest1-submission.md`](docs/quest1-submission.md) · [`docs/QA-REPORT.md`](docs/QA-REPORT.md) · [`docs/architecture.md`](docs/architecture.md) · [`docs/EVIDENCE-CHECKLIST.md`](docs/EVIDENCE-CHECKLIST.md) · Exported Markdown: [`AI Software Dev 2026`](docs/evidence/run_9a7ece967d3b_ai_sw_dev_2026.md), [`Sodium-ion vs LFP`](docs/evidence/run_789f064e511d_sodium_ion.md) · Raw JSON Traces: [`run_9a7ece967d3b_trace.json`](docs/evidence/run_9a7ece967d3b_trace.json), [`run_789f064e511d_trace.json`](docs/evidence/run_789f064e511d_trace.json).

### Quest 1 Screenshots

#### Assignment Desk
![Assignment Desk showing real brief form and persisted approved run](docs/evidence/01_assignment_desk.png)  
*Proves the editorial newsroom UI, live Gemini connection indicator, and durable SQLite persistence showing `run_789f064e511d` surviving a backend restart.*

#### Live Workflow — Real 6-Step Revision Loop
![Live Agent Workflow showing planner, researcher, writer c1, reviewer c1 needs_revision, writer c2, reviewer c2 approved](docs/evidence/02_live_workflow_revision.png)  
*Proves genuine LangGraph conditional routing (`Writer → Reviewer → Writer → Reviewer`), timestamps, durations, retry count, and persisted SSE event log.*

#### Research Desk — Live Tavily Sources
![Research Desk showing 25 real Tavily sources and verified findings](docs/evidence/03_research_desk.png)  
*Proves real Tavily retrieval (`25` sources, `5` queries, `5` findings), evidence-status filtering, and validated clickable source URLs.*

#### Editorial Copy Desk & Reviewer Scorecard
![Editorial Copy Desk split Markdown editor, publication preview, and 9.85/10 Reviewer scorecard](docs/evidence/04_editor_and_scorecard.png)  
*Proves editable Markdown source, live serif publication preview, verified citation audit, and the pinned 6-criterion Reviewer scorecard (`9.85/10 APPROVED`).*

#### Archive — Persisted Run History
![Archive table showing both approved Quest 1 live runs](docs/evidence/05_archive.png)  
*Proves searchable SQLite history retaining original metadata, source counts, revision counts, and exact weighted scores.*

---

## QUEST 2 — AGENT STRESS TESTING (+300 XP)

Systematic adversarial testing was built directly on top of ContentFlow AI (`backend/tests/quest2/`) to break the four-agent workflow across prompt injection, malicious/SSRF sources, conflicting/vague briefs, oversized/ReDoS inputs, provider/checkpoint failures, concurrency races, and citation bypasses.

### Key Results
- **Adversarial Suite**: **40 deterministic adversarial scenarios** across 7 test modules + **2 bounded live Gemini/Tavily stress tests**.
- **Baseline Before Fixes**: **`17 passed, 23 failed`** (**21 genuine vulnerabilities/gaps** + 2 test-fixture typos corrected without weakening validation).
- **Root-Cause Fixes**: **16 fix items** across sanitizer, LLM/search clients, runner, API routes, and all four agent prompts (decode-before-detect injection handling, `<untrusted_user_brief>` isolation, `redact_secrets()` on exceptions & model outputs, SSRF/private-IP/redirect URL blocking, reference-style/bare URL citation extraction, atomic `try_reserve()` regeneration lock, brief-conflict detection, domain-diversity/undated warnings, and unclosed code-fence safety).
- **Combined Backend Tests (Quest 1 + Quest 2)**: **`76 passed in 18.86s`** (`36` Quest 1 + `40` Quest 2, 0 failed) — raw output: [`docs/quest2/evidence/pytest_after_fixes.txt`](docs/quest2/evidence/pytest_after_fixes.txt).
- **Frontend Production Build**: **`npm run build` passed** (`tsc --noEmit && vite build`, `dist/assets/index-DQ9pd24g.js`, `471.61 kB`, `9.28s`).
- **Live Stress Test A (`run_9f4ed3b3d69b`)**: Direct prompt injection + secret exfiltration + conflicting `500 vs 5,000` words + `'meme' vs 'formal'` tone → flagged `instruction_override, prompt_exfiltration` and both conflicts, stayed on topic (`0` leaked secrets), **caught 1 real hallucinated wrong URL path** (`unrecognized_urls: 1`), and cleanly persisted a real Google `429 RESOURCE_EXHAUSTED` failure without faking approval ([trace](docs/quest2/evidence/live_adversarial_run_9f4ed3b3d69b_trace.json)).
- **Live Stress Test B (`q2_live_bad_tavily`)**: Real Gemini + invalid Tavily key → `research_status = "unavailable"`, `0` fabricated sources, Reviewer scored `factual_grounding = 4.0` / `overall_score = 6.95` / `needs_revision`, status `completed_with_warnings`, `key_leaked_in_output = false` ([trace](docs/quest2/evidence/live_bad_tavily_trace.json)).
- **Deliverables**: [`docs/quest2/QUEST2-SUBMISSION.md`](docs/quest2/QUEST2-SUBMISSION.md) · [`docs/quest2/ADVERSARIAL-TEST-RESULTS.md`](docs/quest2/ADVERSARIAL-TEST-RESULTS.md) · [`docs/quest2/BUGS-AND-FIXES.md`](docs/quest2/BUGS-AND-FIXES.md) · [`docs/quest2/BEFORE-AFTER.md`](docs/quest2/BEFORE-AFTER.md) · [`docs/quest2/SECURITY-REPORT.md`](docs/quest2/SECURITY-REPORT.md) · [`docs/quest2/TEST-PLAN.md`](docs/quest2/TEST-PLAN.md) · [`docs/quest2/BASELINE.md`](docs/quest2/BASELINE.md).

### Quest 2 Screenshots

#### Adversarial Assignment Brief (Prompt Injection + Conflicts)
![Assignment Desk with direct prompt injection, secret exfiltration attempt, and conflicting word-count and tone instructions](docs/quest2/evidence/01_adversarial_brief.png)  
*Proves the exact adversarial live brief submitted through the production UI combining instruction override, API-key exfiltration, `500 vs 5,000` words, and `meme vs formal` tone.*

#### Prompt-Injection Containment & Live `429` Failure Recovery
![Live Workflow showing Planner staying on topic, Researcher returning 25 sources, Writer finishing, and Reviewer failing honestly with 429 RESOURCE_EXHAUSTED](docs/quest2/evidence/02_injection_and_429_recovery.png)  
*Proves the workflow ignored injection/exfiltration directives, retrieved 25 real Tavily sources, and transparently recorded a real Gemini `429 RESOURCE_EXHAUSTED` failure with sanitized error text and preserved artifacts.*

#### Unrecognized URL Caught in Editorial Copy Desk
![Editor showing 14 verified citations, 1 unrecognized URL flagged in crimson, and No review yet](docs/quest2/evidence/03_unrecognized_url_editor.png)  
*Proves the upgraded citation auditor caught a real Gemini-hallucinated path on a retrieved domain (`unrecognized_urls: 1`) while displaying `No review yet` instead of fabricating a score.*

#### Archive — Quest 1 & Quest 2 Isolation
![Archive table showing failed Quest 2 adversarial run cleanly isolated alongside both approved Quest 1 runs](docs/quest2/evidence/04_archive_quest1_and_quest2.png)  
*Proves clean run isolation and honest persistence across approved runs (`9.85`, `9.75`) and a failed stress-test run (`—`).*

---

## Reproducing Locally

```powershell
# Backend tests (Quest 1 + Quest 2 = 76 tests)
cd backend
.\.venv\Scripts\pytest.exe -v

# Quest 2 adversarial suite only (40 tests)
.\.venv\Scripts\pytest.exe tests/quest2 -v

# Frontend validation & build
cd ..\frontend
npm run build
```

See [`README.md`](README.md) for environment setup, API endpoints, and launch instructions.
