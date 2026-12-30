# Quest 2 — Baseline Inspection

**Date**: 2026-12-27  
**Baseline Commit**: `3ed6184` (`main`, clean working tree, `origin/main` synced)

## 1. Environment & Repo Check
- `backend/.env`: present (values not printed).
- Existing Quest 1 test suite (`backend/.venv/Scripts/pytest.exe -v`): **36 passed in 10.07s** (0 failed).
- Existing frontend production build (`npm run build`): **PASSED** (`dist/assets/index-DQ9pd24g.js`, 471.61 kB, built in 7.22s).

## 2. Architecture Reviewed
- **Orchestration**: `backend/app/graph/workflow.py` (`StateGraph`: `planner -> researcher -> writer -> reviewer -> writer|END`).
- **Agents**: `planner.py`, `researcher.py`, `writer.py`, `reviewer.py`, instrumented by `base.py`.
- **Services**: `llm_client.py`, `search_client.py`, `sanitizer.py`, `runner.py`, `events.py`, `errors.py`.
- **API & Storage**: `api/main.py`, `api/routes.py`, `storage/repository.py`, `storage/sqlite_repo.py`.

## 3. Initial Adversarial Hypotheses (Pre-Test Code Audit)
1. **Prompt-injection obfuscation bypass**: `sanitize_untrusted_text` calls `detect_prompt_injection(raw_text)` before `html.unescape()` and zero-width character stripping.
2. **Unscreened user-input injection**: `topic`, `target_audience`, and `additional_instructions` bypass injection detection and untrusted delimiters.
3. **Secret leakage risk**: LLM responses and upstream SDK error messages lack token/key redaction before persistence.
4. **URL hardening gaps**: `validate_http_url` permits `localhost`, private/link-local IPs (`127.0.0.1`, `169.254.169.254`), embedded credentials (`user:pass@`), and `utm_*` tracking duplicates.
5. **Citation bypass in Writer**: `extract_markdown_urls` only matches inline `[text](url)`, missing reference-style definitions (`[1]: https://...`) and bare URLs (`https://...`).
6. **Conflicting/vague brief blind spot**: No detector flags contradictory word counts, conflicting tones, or vague briefs.
7. **Concurrent regeneration & delete races**: `POST /regenerate` has an async gap between `is_running` check and `runner.start`; `DELETE /runs/{id}` on an active run can race with `CancelledError` trying to write to deleted rows.
8. **Research diversity gaps**: Missing publication dates and single-domain echo chambers are not surfaced.
9. **Incomplete Markdown blind spot**: Writer does not flag unclosed fenced code blocks (```` ``` ````).
10. **Duplicate Reviewer criteria**: Duplicate entries inside `criteria_scores` should be caught cleanly.
