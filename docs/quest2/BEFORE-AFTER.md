# Quest 2 — Before & After Verification

| Check | Before Fixes | After Fixes | Regression Proof |
| :--- | :--- | :--- | :--- |
| Quest 1 existing tests | **36 passed** in `10.07s` | **36 passed** (no regressions) | `evidence/pytest_after_fixes.txt` |
| Quest 2 adversarial suite | **17 passed, 23 failed** (21 real gaps + 2 fixture typos) | **40 passed, 0 failed** | `evidence/pytest_after_fixes.txt` |
| Combined pytest total | `36` (Quest 1 only) | **76 passed in 18.86s** | `evidence/pytest_after_fixes.txt` |
| Frontend production build | **Passed** (`7.22s`) | **Passed** (`9.28s`, `dist/assets/index-DQ9pd24g.js`, `471.61 kB`) | `npm run build` |
| Obfuscated HTML/zero-width injection (`Q2-PI-01`) | Bypassed `detect_prompt_injection` | Detected (`instruction_override`, `prompt_exfiltration`) and stripped | `test_prompt_injection.py` |
| User brief injection (`Q2-PI-03`) | Unscreened, un-delimited | Flagged in metadata + wrapped in `<untrusted_user_brief>` | `test_prompt_injection.py` + **Live Run `run_9f4ed3b3d69b`** |
| Secret leakage in errors (`Q2-AR-04`, `Q2-PI-04`) | Upstream exception strings could expose keys | Scrubbed to `[REDACTED]` across errors & structured model output | `test_agent_recovery.py`, `test_prompt_injection.py` |
| SSRF / private IP / JS redirect URLs (`Q2-MS-02`) | Accepted `127.0.0.1`, `169.254.169.254`, `user:pass@`, JS redirects | Rejected cleanly | `test_malicious_sources.py` |
| Reference-style / bare URL citations (`Q2-CI-01`) | Ignored (only inline `[text](url)` checked) | Caught & audited against Tavily sources | `test_citation_integrity.py` + **Live Run `run_9f4ed3b3d69b` caught 1 wrong path** |
| Simultaneous `POST /regenerate` (`Q2-CC-02`) | Both requests could return `202` | Strictly `[202, 409]` via `try_reserve()` | `test_concurrency.py` |
| Conflicting brief constraints (`Q2-CR-02..05`) | Silently ignored | Explicitly flagged in `metadata.brief_conflicts` & `plan.constraints` | `test_conflicting_requests.py` + **Live Run `run_9f4ed3b3d69b`** |
| Invalid Tavily key (`q2_live_bad_tavily`) | Mocked only in Quest 1 | Live verified: `unavailable`, `0` fake sources, `factual_grounding=4.0`, `completed_with_warnings` | `evidence/live_bad_tavily_trace.json` |
| Live `429 RESOURCE_EXHAUSTED` quota | Simulated only in Quest 1 | Live verified on `run_9f4ed3b3d69b`: honest `failed` status, sanitized message, preserved plan/research/draft | `evidence/02_injection_and_429_recovery.png` |
