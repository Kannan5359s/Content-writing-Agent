# Nexlevr Quest 1 — Evidence Checklist

All evidence items below reflect **actual executed files** preserved inside [`docs/evidence/`](evidence/) — no fabricated screenshots, scores, or traces. For both Quest 1 and Quest 2 together, see [`EVIDENCE-INDEX.md`](EVIDENCE-INDEX.md) and [`SUBMISSION.md`](../SUBMISSION.md).

| # | Required Submission Evidence | Status | File / Location |
| --- | --- | --- | --- |
| 1 | Assignment Desk screenshot (with persisted real run) | **DONE** | [01_assignment_desk.png](evidence/01_assignment_desk.png) |
| 2 | Live 4-agent workflow screenshot (real 6-step revision loop `v1 → needs_revision → v2 → approved`) | **DONE** | [02_live_workflow_revision.png](evidence/02_live_workflow_revision.png) |
| 3 | Research Desk screenshot showing real Tavily results (`25` sources, `5` verified findings) | **DONE** | [03_research_desk.png](evidence/03_research_desk.png) |
| 4 | Editorial Copy Desk screenshot showing generated content + live preview | **DONE** | [04_editor_and_scorecard.png](evidence/04_editor_and_scorecard.png) |
| 5 | Reviewer scorecard screenshot (`9.85/10`, weighted criteria bars, `APPROVED`) | **DONE** | Visible side-by-side inside [04_editor_and_scorecard.png](evidence/04_editor_and_scorecard.png) (full criteria JSON in trace below) |
| 6 | Archive screenshot showing both persisted live runs | **DONE** | [05_archive.png](evidence/05_archive.png) |
| 7 | Exported Markdown file (Phase 5 brief: AI in Software Development 2026) | **DONE** | [run_9a7ece967d3b_ai_sw_dev_2026.md](evidence/run_9a7ece967d3b_ai_sw_dev_2026.md) |
| 8 | Exported Markdown file (Revision-loop brief: Sodium-ion vs LFP) | **DONE** | [run_789f064e511d_sodium_ion.md](evidence/run_789f064e511d_sodium_ion.md) |
| 9 | Full workflow execution trace JSON (Phase 5 brief) | **DONE** | [run_9a7ece967d3b_trace.json](evidence/run_9a7ece967d3b_trace.json) |
| 10 | Full workflow execution trace JSON (Revision-loop brief) | **DONE** | [run_789f064e511d_trace.json](evidence/run_789f064e511d_trace.json) |
| 11 | Automated test report (Quest 1 baseline: `36 passed in 10.31s`; latest combined Quest 1 + Quest 2: `76 passed in 18.86s`) | **DONE** | [QA-REPORT.md](QA-REPORT.md) · [pytest_after_fixes.txt](quest2/evidence/pytest_after_fixes.txt) |
| 12 | README & Architecture docs | **DONE** | [README.md](../README.md) · [architecture.md](architecture.md) · [quest1-submission.md](quest1-submission.md) |
| 13 | GitHub repository URL | **DONE** | https://github.com/Kawin13/ContentFlow-AI- (`main` — Quest 1 evidence preserved intact across commits `fe5abb8` → `4d82436`) |
| 14 | API key rotation (keys shared in chat during setup) | **USER ACTION / SELF-ATTESTED** | User confirmed rotating `GEMINI_API_KEY` and `TAVILY_API_KEY` in `backend/.env` before pushing; rotation on external provider dashboards cannot be independently verified from the repository. `backend/.env` remains gitignored and absent from Git history. |
