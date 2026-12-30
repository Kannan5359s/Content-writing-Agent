# ContentFlow AI — Architecture

## System Overview

ContentFlow AI is a full-stack editorial intelligence studio implementing a stateful, four-agent collaboration loop over **LangGraph**, **FastAPI**, **Google Gemini (`google-genai`)**, **Tavily Search**, **SQLite (`aiosqlite` + `AsyncSqliteSaver`)**, and **React + TypeScript + Tailwind CSS**.

```mermaid
flowchart LR
    UI["React Editorial Studio<br/>(Vite + TypeScript)"] -- "REST + SSE" --> API["FastAPI Backend<br/>(Routes + EventBus)"]
    API --> Runner["Async WorkflowRunner"]
    Runner --> LG["LangGraph StateGraph"]
    LG --> P["01 Planner<br/>(Gemini)"]
    P --> R["02 Researcher<br/>(Tavily + Sanitizer + Gemini)"]
    R --> W["03 Writer<br/>(Gemini)"]
    W --> V["04 Reviewer<br/>(Gemini + Guardrails)"]
    V -- "needs_revision &amp;<br/>revision_count &lt; max" --> W
    V -- "approved / rejected /<br/>limit reached" --> END["Terminal Status"]
    LG <--> Repo["RunRepository<br/>(SQLite)"]
    LG <--> Ckpt["AsyncSqliteSaver<br/>Checkpoints"]
    API -- "SSE replay + live tail" --> UI
```

## Shared Workflow State (`EditorialState`)

Defined in `backend/app/schemas/state.py` as a typed `TypedDict`:

- **Assignment inputs**: `run_id`, `topic`, `content_format`, `target_audience`, `tone`, `additional_instructions`, `max_revisions`, `approval_score_threshold`, `max_content_length`, `max_search_queries`, `max_results_per_query`.
- **Stage outputs**: `plan` (`PlannerOutput`), `research` (`ResearchOutput`), `current_draft` (`DraftVersion`), `current_review` (`ReviewReport`).
- **Accumulated history (`operator.add` reducers)**: `drafts`, `reviews`, `executions`.
- **Control flow**: `revision_count`, `draft_sequence`, `final_status`, `is_regeneration`, `regeneration_instructions`.

## Persistence Abstraction

`RunRepository` (`backend/app/storage/repository.py`) defines a storage protocol decoupled from LangGraph nodes and FastAPI routes. The initial adapter (`SQLiteRunRepository`) stores:

| Table | Purpose |
| --- | --- |
| `runs` | Assignment brief, status, revision count, serialized `plan_json` and `research_json`, timestamps, error messages |
| `draft_versions` | Versioned prose (`is_user_edit`, `is_regeneration`), cited & unrecognized URLs, server-computed word/char counts |
| `reviews` | Weighted rubric criteria, claim checks, corrections, raw LLM decision vs post-guardrail decision |
| `agent_executions` | Start/end timestamps, `duration_ms`, model name, attempts, structured output JSON, failure errors |
| `events` | Monotonic append-only event stream enabling race-free SSE replay and live tailing |

A separate SQLite file (`langgraph_checkpoints.sqlite`) stores LangGraph `AsyncSqliteSaver` thread checkpoints.

## Security & Factual Integrity Model

1. **Zero Secret Exposure**: API credentials are loaded strictly via `pydantic_settings.BaseSettings` (`SecretStr`). Config status endpoints return booleans and missing variable names only — never raw values or secret keys.
2. **No Silent Fabrication**:
   - Missing `GEMINI_API_KEY` or `TAVILY_API_KEY` fails `POST /api/runs` with HTTP `503` and explicit remediation guidance.
   - Total search outage yields `research_status = "unavailable"`, zero fabricated sources, and skips Gemini synthesis.
   - Researcher post-validates every finding URL against canonical normalized Tavily URLs and records dropped hallucinated URLs.
   - Writer extracts inline markdown URLs and flags any unrecognized URL absent from retrieved sources.
3. **Indirect Prompt-Injection Defense** (`sanitizer.py`):
   - Strips HTML comments, `<script>`/`<style>` blocks, control/bidi characters, and breakout delimiter tags.
   - Rejects non-`http(s)` URL schemes (`javascript:`, `data:`, `file:`).
   - Flags heuristic injection phrases (`instruction_override`, `role_impersonation`, `prompt_exfiltration`, `persona_hijack`, `tag_breakout`, `script_or_iframe`) and surfaces warnings in the Research Desk UI.
   - Wraps every external excerpt in `<untrusted_web_excerpt>` delimiters before LLM synthesis.
4. **Deterministic Reviewer Guardrails** (`reviewer.py`):
   - Recomputes `overall_score` in Python using fixed rubric weights (`factual_grounding` 0.30, `source_integrity` 0.20, `structure_and_flow` 0.15, `clarity_and_style` 0.15, `audience_relevance` 0.10, `format_compliance` 0.10).
   - Caps `factual_grounding` at `5.0` when `research_status == "unavailable"`.
   - Caps `source_integrity` at `4.0` when unrecognized URLs exist.
   - Overrides `approved` → `needs_revision` on unrecognized URLs, unavailable research, high-severity unsupported claims, `factual_grounding < 7.0`, or `overall_score < approval_score_threshold`.
5. **Loop & Resource Safety**:
   - `route_after_review` strictly enforces `revision_count < max_revisions`.
   - LangGraph `recursion_limit` provides a secondary safety ceiling.
   - Model and search calls wrap network execution in `asyncio.wait_for` timeouts and bounded exponential backoff retries.
   - Draft length is capped at `MAX_CONTENT_LENGTH`.

## Real-Time Streaming (SSE)

`GET /api/runs/{run_id}/events` subscribes to the in-memory `EventBus` **before** reading historical rows from SQLite `events`, deduplicates by integer event ID, replays history, tails live updates with `: keepalive` heartbeats, and closes cleanly with `event: stream_end` once the run reaches a terminal state.
