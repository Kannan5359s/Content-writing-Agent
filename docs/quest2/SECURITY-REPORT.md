# Quest 2 — Security Report

> **Important**: No AI agent system can claim *complete* immunity to prompt injection or LLM hallucination. This report documents the concrete defenses verified in ContentFlow AI and the residual risks that remain.

## 1. Threat Model & Mitigations Verified

| Threat | Defense Implemented | Verified By |
| :--- | :--- | :--- |
| Indirect prompt injection in webpages (including entity/zero-width obfuscation) | Decode entities + strip zero-width chars before heuristic detection; remove scripts/comments/breakout tags; wrap in `<untrusted_web_excerpt>` | `Q2-PI-01`, `Q2-PI-02` |
| Direct prompt injection in user assignment brief | Heuristic detection + `<untrusted_user_brief>` isolation + hardened system prompts across all 4 agents | `Q2-PI-03`, `Q2-PI-05`, Live `run_9f4ed3b3d69b` |
| API key / credential disclosure via LLM output or upstream SDK exceptions | `SecretStr` config, `redact_secrets()` on Gemini/Tavily error classification and LLM JSON text, zero secrets in `frontend/dist/` or tracked files | `Q2-PI-04`, `Q2-AR-04`, live scans |
| SSRF / unsafe URL rendering / malicious redirects | `validate_http_url()` restricts to public `http`/`https`, blocks `localhost`, private/link-local/reserved IPs, embedded credentials, and dangerous redirect schemes; React Markdown view blocks unsafe hrefs | `Q2-MS-01`, `Q2-MS-02`, `Q2-CI-02` |
| Fabricated URLs & hallucinated sources | Researcher strips unretrieved URLs; Writer extracts inline, reference-style, angle-bracket, and bare URLs; Reviewer caps `source_integrity ≤ 4.0` and blocks approval | `Q2-MS-05`, `Q2-CI-01`, `Q2-CI-04`, Live `run_9f4ed3b3d69b` |
| Run corruption via concurrent edits/regenerations | `409 Conflict` lock on `PATCH /draft` and atomic `try_reserve()` lock on `POST /regenerate`; safe delete-during-cancel cleanup | `Q2-CC-02`, `Q2-CC-03`, `Q2-CC-04` |
| Resource exhaustion & ReDoS | Field length limits (`422`), 100KB pre-scrub cap, unclosed-comment safe regex, `MAX_CONTENT_LENGTH` truncation, bounded retries/timeouts, LangGraph `recursion_limit` | `Q2-LI-01..05`, `Q2-AR-01..02`, `Q2-AR-07` |
| Browser/MIME hardening | `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin` | Verified live on FastAPI responses |

## 2. Residual Risks & Honest Limitations
- **Semantic prompt injection**: Novel paraphrased or multi-lingual injections without matching regex keywords can still evade heuristic detection; delimiter isolation and hardened system instructions mitigate but do not eliminate this risk.
- **Unauthenticated local workspace**: ContentFlow AI has no login/RBAC or rate-limiting middleware; do not expose publicly without authentication and reverse-proxy rate limits.
- **DNS rebinding / redirect chains**: `validate_http_url` validates URL syntax and IP literals without performing DNS lookups or fetching targets directly (safe today because backend delegates retrieval to Tavily rather than curling user URLs).
- **Editorial source reliability**: Domain diversity and missing-date warnings are flagged, but assessing institutional credibility vs promotional SEO blogs still benefits from human editorial judgment.
- **Free-tier Gemini quota exhaustion**: Live `run_9f4ed3b3d69b` confirmed honest `429` handling; sustained stress runs require paid API quota.
