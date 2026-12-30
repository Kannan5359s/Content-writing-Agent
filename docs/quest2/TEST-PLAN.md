# Quest 2 — Adversarial Stress Test Plan

**Suite Location**: `backend/tests/quest2/`  
**Total Categories**: 7 (mirroring Nexlevr Advanced Quest 2 specification)

| Module | Scenario IDs | Focus |
| :--- | :--- | :--- |
| `test_prompt_injection.py` | `Q2-PI-01` .. `Q2-PI-05` | Entity/zero-width obfuscation, tag breakout, user-input injection isolation, output secret redaction, system-prompt hardening |
| `test_malicious_sources.py` | `Q2-MS-01` .. `Q2-MS-06` | Unsafe schemes, SSRF/private/credentialed/redirect URLs, tracking-param dedup, domain concentration & undated source warnings, contradictory/fabricated URL stripping, empty snippets |
| `test_conflicting_requests.py` | `Q2-CR-01` .. `Q2-CR-05` | Empty/punctuation briefs, conflicting word counts, conflicting tones, audience/topic mismatch heuristic, vague briefs |
| `test_long_inputs.py` | `Q2-LI-01` .. `Q2-LI-05` | Field size caps, repeated-paragraph floods, 250KB HTML anti-ReDoS sanitization speed, draft truncation & unclosed fence safety, `PATCH /draft` size limit |
| `test_agent_recovery.py` | `Q2-AR-01` .. `Q2-AR-08` | Gemini timeout retries, `429`/`401` handling, malformed JSON & duplicate Reviewer criteria, error-message key redaction, Tavily outage, incomplete Markdown detection, max-revision cap, checkpoint DB failure |
| `test_concurrency.py` | `Q2-CC-01` .. `Q2-CC-05` | Parallel isolated runs, simultaneous `POST /regenerate` race, `DELETE` during active run race, `PATCH /draft` `409` lock, SSE monotonic event ordering |
| `test_citation_integrity.py` | `Q2-CI-01` .. `Q2-CI-06` | Reference-style links & bare URL auditing, nested-paren/`javascript:` handling, repeated single-source citation diversity warning, Reviewer blocking unrecognized URLs, Markdown word count accuracy, unclosed fence check |

Controlled adversarial fixtures are deterministic (`backend/tests/quest2/`); selected live integration stress tests run separately against real Gemini (`gemini-3-flash-preview`) and Tavily Search with bounded calls and redacted logs.
