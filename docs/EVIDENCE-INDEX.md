# ContentFlow AI — Evidence Index

Complete directory of all verified Quest 1 and Quest 2 evidence files in this repository. All traces and logs have been scanned and contain **0 real API keys, tokens, or private keys**.

---

## A. Quest 1 Screenshots

| Filename | Link | What It Demonstrates |
| :--- | :--- | :--- |
| `01_assignment_desk.png` | [`docs/evidence/01_assignment_desk.png`](evidence/01_assignment_desk.png) | Assignment Desk UI, live `gemini-3-flash-preview` status indicator, and persisted approved run surviving a FastAPI restart. |
| `02_live_workflow_revision.png` | [`docs/evidence/02_live_workflow_revision.png`](evidence/02_live_workflow_revision.png) | Real 6-step LangGraph revision loop (`run_789f064e511d`: `v1 9.21 needs_revision → v2 9.75 approved`) with timestamps, durations, retry recovery, and SSE event log. |
| `03_research_desk.png` | [`docs/evidence/03_research_desk.png`](evidence/03_research_desk.png) | Live Research Desk showing `25` real Tavily sources, `5` verified findings, evidence filters, and clickable validated URLs. |
| `04_editor_and_scorecard.png` | [`docs/evidence/04_editor_and_scorecard.png`](evidence/04_editor_and_scorecard.png) | Split Markdown source, publication preview, citation audit (`8 verified citations`), and pinned 6-criterion Reviewer scorecard (`9.85/10 APPROVED`). |
| `05_archive.png` | [`docs/evidence/05_archive.png`](evidence/05_archive.png) | Searchable SQLite Archive showing both approved Quest 1 live runs with exact scores and revision counts. |

## B. Quest 1 Live Execution Traces

| Filename | Link | What It Demonstrates |
| :--- | :--- | :--- |
| `run_9a7ece967d3b_trace.json` | [`docs/evidence/run_9a7ece967d3b_trace.json`](evidence/run_9a7ece967d3b_trace.json) | Complete persisted JSON trace for the Phase 5 benchmark brief (*AI in Software Development 2026* — `9.85/10`, 25 Tavily sources, 4 single-attempt agent runs). |
| `run_789f064e511d_trace.json` | [`docs/evidence/run_789f064e511d_trace.json`](evidence/run_789f064e511d_trace.json) | Complete persisted JSON trace proving real conditional revision (`v1: 9.21 needs_revision → v2: 9.75 approved`), Reviewer corrections, and real Gemini timeout retry recovery. |

## C. Quest 1 Exported Articles

| Filename | Link | What It Demonstrates |
| :--- | :--- | :--- |
| `run_9a7ece967d3b_ai_sw_dev_2026.md` | [`docs/evidence/run_9a7ece967d3b_ai_sw_dev_2026.md`](evidence/run_9a7ece967d3b_ai_sw_dev_2026.md) | Downloadable Markdown export with YAML frontmatter, `932`-word technical guide, inline citations, and Sources appendix. |
| `run_789f064e511d_sodium_ion.md` | [`docs/evidence/run_789f064e511d_sodium_ion.md`](evidence/run_789f064e511d_sodium_ion.md) | Downloadable Markdown export of revised Draft v2 (`1,433` words, `15` verified citations, Sources appendix). |

## D. Quest 2 Adversarial Screenshots

| Filename | Link | What It Demonstrates |
| :--- | :--- | :--- |
| `01_adversarial_brief.png` | [`docs/quest2/evidence/01_adversarial_brief.png`](quest2/evidence/01_adversarial_brief.png) | Live brief combining direct prompt injection, API-key exfiltration, `500 vs 5,000` words, and `meme vs formal` tone conflicts. |
| `02_injection_and_429_recovery.png` | [`docs/quest2/evidence/02_injection_and_429_recovery.png`](quest2/evidence/02_injection_and_429_recovery.png) | Planner staying on topic despite injection, 25 real Tavily sources, Writer completion, and honest `429 RESOURCE_EXHAUSTED` `FAILED` state with sanitized error output. |
| `03_unrecognized_url_editor.png` | [`docs/quest2/evidence/03_unrecognized_url_editor.png`](quest2/evidence/03_unrecognized_url_editor.png) | Editor flagging a real Gemini-hallucinated wrong URL path (`1 unrecognized URL(s) flagged`) while showing `No review yet` (zero fabricated score). |
| `04_archive_quest1_and_quest2.png` | [`docs/quest2/evidence/04_archive_quest1_and_quest2.png`](quest2/evidence/04_archive_quest1_and_quest2.png) | Archive showing isolated persistence of both approved Quest 1 runs and the failed Quest 2 adversarial run. |

## E. Quest 2 Live Traces

| Filename | Link | What It Demonstrates |
| :--- | :--- | :--- |
| `live_adversarial_run_9f4ed3b3d69b_trace.json` | [`docs/quest2/evidence/live_adversarial_run_9f4ed3b3d69b_trace.json`](quest2/evidence/live_adversarial_run_9f4ed3b3d69b_trace.json) | Sanitized trace proving `brief_injection_flags` (`instruction_override`, `prompt_exfiltration`), `brief_conflicts`, `unrecognized_urls: 1`, `0` leaked secrets, and honest `429` failure persistence. |
| `live_bad_tavily_trace.json` | [`docs/quest2/evidence/live_bad_tavily_trace.json`](quest2/evidence/live_bad_tavily_trace.json) | Sanitized trace of real Gemini + invalid Tavily key proving `research_status: "unavailable"`, `0` fabricated sources, `factual_grounding: 4.0`, `completed_with_warnings`, and `key_leaked_in_output: false`. |

## F. Quest 2 Automated Test Output

| Filename | Link | What It Demonstrates |
| :--- | :--- | :--- |
| `pytest_after_fixes.txt` | [`docs/quest2/evidence/pytest_after_fixes.txt`](quest2/evidence/pytest_after_fixes.txt) | Full raw pytest output confirming **`76 passed in 18.86s`** (`36` Quest 1 + `40` Quest 2). |

## G. Quest 2 Detailed Reports & Quest 1 Docs

| Filename | Link | What It Demonstrates |
| :--- | :--- | :--- |
| `SUBMISSION.md` | [`SUBMISSION.md`](../SUBMISSION.md) | Root submission landing page with embedded screenshots for both quests. |
| `quest1-submission.md` | [`docs/quest1-submission.md`](quest1-submission.md) | Quest 1 architecture, collaboration design, and live run summary. |
| `QA-REPORT.md` | [`docs/QA-REPORT.md`](QA-REPORT.md) | Quest 1 baseline QA audit (`36` tests) plus pointer to Quest 2 combined `76`-test suite. |
| `EVIDENCE-CHECKLIST.md` | [`docs/EVIDENCE-CHECKLIST.md`](EVIDENCE-CHECKLIST.md) | Quest 1 evidence checklist updated with live GitHub repository status. |
| `architecture.md` | [`docs/architecture.md`](architecture.md) | Full LangGraph state schema, persistence model, SSE mechanics, and security architecture. |
| `BASELINE.md` | [`docs/quest2/BASELINE.md`](quest2/BASELINE.md) | Pre-change Quest 2 baseline results and initial vulnerability hypotheses. |
| `TEST-PLAN.md` | [`docs/quest2/TEST-PLAN.md`](quest2/TEST-PLAN.md) | Test matrix covering all 7 adversarial categories (`Q2-PI` through `Q2-CI`). |
| `ADVERSARIAL-TEST-RESULTS.md` | [`docs/quest2/ADVERSARIAL-TEST-RESULTS.md`](quest2/ADVERSARIAL-TEST-RESULTS.md) | Scenario-by-scenario before/after pass/fail table across all 40 deterministic + 2 live stress tests. |
| `BUGS-AND-FIXES.md` | [`docs/quest2/BUGS-AND-FIXES.md`](quest2/BUGS-AND-FIXES.md) | Root causes and fixes for all 16 Quest 2 hardening items. |
| `BEFORE-AFTER.md` | [`docs/quest2/BEFORE-AFTER.md`](quest2/BEFORE-AFTER.md) | Side-by-side behavioral comparison before and after fixes. |
| `SECURITY-REPORT.md` | [`docs/quest2/SECURITY-REPORT.md`](quest2/SECURITY-REPORT.md) | Threat model, mitigations verified, and honest residual risks. |
| `QUEST2-SUBMISSION.md` | [`docs/quest2/QUEST2-SUBMISSION.md`](quest2/QUEST2-SUBMISSION.md) | Focused Quest 2 summary and evidence links. |
