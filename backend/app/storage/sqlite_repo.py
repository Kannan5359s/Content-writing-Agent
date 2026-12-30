"""SQLite RunRepository implementation backed by aiosqlite."""

from __future__ import annotations

import json
from pathlib import Path

import aiosqlite

from app.schemas.domain import (
    AgentExecutionRecord,
    DraftVersion,
    PlannerOutput,
    ResearchOutput,
    ReviewReport,
    RunDetail,
    RunStatus,
    RunSummary,
    WorkflowEvent,
    utc_now_iso,
)


SCHEMA_SQL = """
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY,
    topic TEXT NOT NULL,
    content_format TEXT NOT NULL,
    target_audience TEXT NOT NULL,
    tone TEXT NOT NULL,
    additional_instructions TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL,
    revision_count INTEGER NOT NULL DEFAULT 0,
    max_revisions INTEGER NOT NULL DEFAULT 2,
    plan_json TEXT,
    research_json TEXT,
    error_message TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    completed_at TEXT
);

CREATE TABLE IF NOT EXISTS draft_versions (
    run_id TEXT NOT NULL,
    version INTEGER NOT NULL,
    title TEXT NOT NULL,
    subtitle TEXT NOT NULL DEFAULT '',
    content_markdown TEXT NOT NULL,
    sections_covered_json TEXT NOT NULL DEFAULT '[]',
    cited_source_urls_json TEXT NOT NULL DEFAULT '[]',
    unrecognized_urls_json TEXT NOT NULL DEFAULT '[]',
    revision_notes TEXT NOT NULL DEFAULT '',
    word_count INTEGER NOT NULL,
    character_count INTEGER NOT NULL,
    truncated INTEGER NOT NULL DEFAULT 0,
    is_user_edit INTEGER NOT NULL DEFAULT 0,
    is_regeneration INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    PRIMARY KEY (run_id, version),
    FOREIGN KEY (run_id) REFERENCES runs(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS reviews (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    draft_version INTEGER NOT NULL,
    decision TEXT NOT NULL,
    llm_raw_decision TEXT NOT NULL,
    overall_score REAL NOT NULL,
    approval_threshold REAL NOT NULL,
    criteria_scores_json TEXT NOT NULL,
    unsupported_claims_json TEXT NOT NULL DEFAULT '[]',
    grammar_and_clarity_issues_json TEXT NOT NULL DEFAULT '[]',
    corrections_json TEXT NOT NULL DEFAULT '[]',
    summary TEXT NOT NULL,
    approval_rationale TEXT NOT NULL DEFAULT '',
    guardrail_overrides_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    FOREIGN KEY (run_id) REFERENCES runs(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS agent_executions (
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    agent_name TEXT NOT NULL,
    attempt INTEGER NOT NULL DEFAULT 1,
    cycle INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL,
    started_at TEXT NOT NULL,
    completed_at TEXT,
    duration_ms INTEGER,
    model_used TEXT,
    input_summary TEXT NOT NULL DEFAULT '',
    output_json TEXT,
    error_message TEXT,
    metadata_json TEXT NOT NULL DEFAULT '{}',
    FOREIGN KEY (run_id) REFERENCES runs(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    agent_name TEXT,
    status TEXT,
    message TEXT NOT NULL,
    payload_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    FOREIGN KEY (run_id) REFERENCES runs(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_runs_created_at ON runs(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_executions_run_id ON agent_executions(run_id, started_at);
CREATE INDEX IF NOT EXISTS idx_reviews_run_id ON reviews(run_id, id);
CREATE INDEX IF NOT EXISTS idx_events_run_id ON events(run_id, id);
"""


class SQLiteRunRepository:
    """Async SQLite storage adapter implementing RunRepository."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)

    async def _connect(self) -> aiosqlite.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = await aiosqlite.connect(str(self.db_path), timeout=30.0)
        conn.row_factory = aiosqlite.Row
        await conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    async def initialize(self) -> None:
        conn = await self._connect()
        try:
            await conn.executescript(SCHEMA_SQL)
            await conn.commit()
        finally:
            await conn.close()

    async def health_check(self) -> bool:
        try:
            conn = await self._connect()
            try:
                async with conn.execute("SELECT 1") as cursor:
                    row = await cursor.fetchone()
                    return row is not None and row[0] == 1
            finally:
                await conn.close()
        except Exception:
            return False

    async def create_run(self, run: RunDetail) -> RunDetail:
        conn = await self._connect()
        try:
            await conn.execute(
                """
                INSERT INTO runs (
                    id, topic, content_format, target_audience, tone,
                    additional_instructions, status, revision_count, max_revisions,
                    plan_json, research_json, error_message, created_at, updated_at, completed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run.id,
                    run.topic,
                    run.content_format,
                    run.target_audience,
                    run.tone,
                    run.additional_instructions,
                    run.status,
                    run.revision_count,
                    run.max_revisions,
                    run.plan.model_dump_json() if run.plan else None,
                    run.research.model_dump_json() if run.research else None,
                    run.error_message,
                    run.created_at,
                    run.updated_at,
                    run.completed_at,
                ),
            )
            await conn.commit()
            return run
        finally:
            await conn.close()

    async def get_run(self, run_id: str) -> RunDetail | None:
        conn = await self._connect()
        try:
            async with conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)) as cur:
                row = await cur.fetchone()
            if row is None:
                return None

            async with conn.execute(
                "SELECT * FROM draft_versions WHERE run_id = ? ORDER BY version ASC", (run_id,)
            ) as cur:
                draft_rows = await cur.fetchall()

            async with conn.execute(
                "SELECT * FROM reviews WHERE run_id = ? ORDER BY id ASC", (run_id,)
            ) as cur:
                review_rows = await cur.fetchall()

            async with conn.execute(
                "SELECT * FROM agent_executions WHERE run_id = ? ORDER BY started_at ASC, rowid ASC",
                (run_id,),
            ) as cur:
                exec_rows = await cur.fetchall()

            async with conn.execute(
                "SELECT * FROM events WHERE run_id = ? ORDER BY id ASC", (run_id,)
            ) as cur:
                event_rows = await cur.fetchall()

            drafts = [
                DraftVersion(
                    version=r["version"],
                    title=r["title"],
                    subtitle=r["subtitle"],
                    content_markdown=r["content_markdown"],
                    sections_covered=json.loads(r["sections_covered_json"]),
                    cited_source_urls=json.loads(r["cited_source_urls_json"]),
                    unrecognized_urls=json.loads(r["unrecognized_urls_json"]),
                    revision_notes=r["revision_notes"],
                    word_count=r["word_count"],
                    character_count=r["character_count"],
                    truncated=bool(r["truncated"]),
                    is_user_edit=bool(r["is_user_edit"]),
                    is_regeneration=bool(r["is_regeneration"]),
                    created_at=r["created_at"],
                )
                for r in draft_rows
            ]

            reviews = [
                ReviewReport(
                    draft_version=r["draft_version"],
                    decision=r["decision"],
                    llm_raw_decision=r["llm_raw_decision"],
                    overall_score=r["overall_score"],
                    approval_threshold=r["approval_threshold"],
                    criteria_scores=json.loads(r["criteria_scores_json"]),
                    unsupported_claims=json.loads(r["unsupported_claims_json"]),
                    grammar_and_clarity_issues=json.loads(r["grammar_and_clarity_issues_json"]),
                    corrections=json.loads(r["corrections_json"]),
                    summary=r["summary"],
                    approval_rationale=r["approval_rationale"],
                    guardrail_overrides=json.loads(r["guardrail_overrides_json"]),
                    created_at=r["created_at"],
                )
                for r in review_rows
            ]

            executions = [
                AgentExecutionRecord(
                    id=r["id"],
                    run_id=r["run_id"],
                    agent_name=r["agent_name"],
                    attempt=r["attempt"],
                    cycle=r["cycle"],
                    status=r["status"],
                    started_at=r["started_at"],
                    completed_at=r["completed_at"],
                    duration_ms=r["duration_ms"],
                    model_used=r["model_used"],
                    input_summary=r["input_summary"],
                    output_data=json.loads(r["output_json"]) if r["output_json"] else None,
                    error_message=r["error_message"],
                    metadata=json.loads(r["metadata_json"]),
                )
                for r in exec_rows
            ]

            events = [
                WorkflowEvent(
                    id=r["id"],
                    run_id=r["run_id"],
                    event_type=r["event_type"],
                    agent_name=r["agent_name"],
                    status=r["status"],
                    message=r["message"],
                    payload=json.loads(r["payload_json"]),
                    created_at=r["created_at"],
                )
                for r in event_rows
            ]

            plan = PlannerOutput.model_validate_json(row["plan_json"]) if row["plan_json"] else None
            research = (
                ResearchOutput.model_validate_json(row["research_json"])
                if row["research_json"]
                else None
            )

            return RunDetail(
                id=row["id"],
                topic=row["topic"],
                content_format=row["content_format"],
                target_audience=row["target_audience"],
                tone=row["tone"],
                additional_instructions=row["additional_instructions"],
                status=row["status"],
                revision_count=row["revision_count"],
                max_revisions=row["max_revisions"],
                plan=plan,
                research=research,
                drafts=drafts,
                reviews=reviews,
                final_draft=drafts[-1] if drafts else None,
                latest_review=reviews[-1] if reviews else None,
                executions=executions,
                events=events,
                error_message=row["error_message"],
                created_at=row["created_at"],
                updated_at=row["updated_at"],
                completed_at=row["completed_at"],
            )
        finally:
            await conn.close()

    async def list_runs(self, *, limit: int = 50, search: str | None = None) -> list[RunSummary]:
        conn = await self._connect()
        try:
            params: list[object] = []
            where_clause = ""
            if search and search.strip():
                like = f"%{search.strip()}%"
                where_clause = "WHERE (r.topic LIKE ? OR r.target_audience LIKE ? OR r.content_format LIKE ?)"
                params.extend([like, like, like])
            params.append(max(1, min(limit, 200)))

            query = f"""
                SELECT
                    r.id, r.topic, r.content_format, r.target_audience, r.tone,
                    r.status, r.revision_count, r.max_revisions, r.research_json,
                    r.error_message, r.created_at, r.updated_at, r.completed_at,
                    (SELECT d.title FROM draft_versions d WHERE d.run_id = r.id ORDER BY d.version DESC LIMIT 1) AS final_title,
                    (SELECT d.word_count FROM draft_versions d WHERE d.run_id = r.id ORDER BY d.version DESC LIMIT 1) AS word_count,
                    (SELECT rv.overall_score FROM reviews rv WHERE rv.run_id = r.id ORDER BY rv.id DESC LIMIT 1) AS latest_score
                FROM runs r
                {where_clause}
                ORDER BY r.created_at DESC
                LIMIT ?
            """
            async with conn.execute(query, params) as cur:
                rows = await cur.fetchall()

            summaries: list[RunSummary] = []
            for r in rows:
                research_status = None
                source_count = 0
                if r["research_json"]:
                    parsed = json.loads(r["research_json"])
                    research_status = parsed.get("research_status")
                    source_count = len(parsed.get("sources") or [])
                summaries.append(
                    RunSummary(
                        id=r["id"],
                        topic=r["topic"],
                        content_format=r["content_format"],
                        target_audience=r["target_audience"],
                        tone=r["tone"],
                        status=r["status"],
                        revision_count=r["revision_count"],
                        max_revisions=r["max_revisions"],
                        final_title=r["final_title"],
                        latest_score=r["latest_score"],
                        research_status=research_status,
                        source_count=source_count,
                        word_count=r["word_count"],
                        error_message=r["error_message"],
                        created_at=r["created_at"],
                        updated_at=r["updated_at"],
                        completed_at=r["completed_at"],
                    )
                )
            return summaries
        finally:
            await conn.close()

    async def delete_run(self, run_id: str) -> bool:
        conn = await self._connect()
        try:
            cur = await conn.execute("DELETE FROM runs WHERE id = ?", (run_id,))
            await conn.commit()
            return cur.rowcount > 0
        finally:
            await conn.close()

    async def update_run_status(
        self,
        run_id: str,
        status: RunStatus,
        *,
        revision_count: int | None = None,
        error_message: str | None = None,
        completed_at: str | None = None,
    ) -> None:
        conn = await self._connect()
        try:
            updates = ["status = ?", "updated_at = ?"]
            params: list[object] = [status, utc_now_iso()]
            if revision_count is not None:
                updates.append("revision_count = ?")
                params.append(revision_count)
            if error_message is not None:
                updates.append("error_message = ?")
                params.append(error_message[:2000])
            if completed_at is not None:
                updates.append("completed_at = ?")
                params.append(completed_at)
            params.append(run_id)
            await conn.execute(f"UPDATE runs SET {', '.join(updates)} WHERE id = ?", params)
            await conn.commit()
        finally:
            await conn.close()

    async def save_plan(self, run_id: str, plan: PlannerOutput) -> None:
        conn = await self._connect()
        try:
            await conn.execute(
                "UPDATE runs SET plan_json = ?, updated_at = ? WHERE id = ?",
                (plan.model_dump_json(), utc_now_iso(), run_id),
            )
            await conn.commit()
        finally:
            await conn.close()

    async def save_research(self, run_id: str, research: ResearchOutput) -> None:
        conn = await self._connect()
        try:
            await conn.execute(
                "UPDATE runs SET research_json = ?, updated_at = ? WHERE id = ?",
                (research.model_dump_json(), utc_now_iso(), run_id),
            )
            await conn.commit()
        finally:
            await conn.close()

    async def save_draft(self, run_id: str, draft: DraftVersion) -> None:
        conn = await self._connect()
        try:
            await conn.execute(
                """
                INSERT OR REPLACE INTO draft_versions (
                    run_id, version, title, subtitle, content_markdown,
                    sections_covered_json, cited_source_urls_json, unrecognized_urls_json,
                    revision_notes, word_count, character_count, truncated,
                    is_user_edit, is_regeneration, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    draft.version,
                    draft.title,
                    draft.subtitle,
                    draft.content_markdown,
                    json.dumps(draft.sections_covered, ensure_ascii=False),
                    json.dumps(draft.cited_source_urls, ensure_ascii=False),
                    json.dumps(draft.unrecognized_urls, ensure_ascii=False),
                    draft.revision_notes,
                    draft.word_count,
                    draft.character_count,
                    1 if draft.truncated else 0,
                    1 if draft.is_user_edit else 0,
                    1 if draft.is_regeneration else 0,
                    draft.created_at,
                ),
            )
            await conn.execute(
                "UPDATE runs SET updated_at = ? WHERE id = ?",
                (utc_now_iso(), run_id),
            )
            await conn.commit()
        finally:
            await conn.close()

    async def save_review(self, run_id: str, review: ReviewReport) -> None:
        conn = await self._connect()
        try:
            await conn.execute(
                """
                INSERT INTO reviews (
                    run_id, draft_version, decision, llm_raw_decision,
                    overall_score, approval_threshold, criteria_scores_json,
                    unsupported_claims_json, grammar_and_clarity_issues_json,
                    corrections_json, summary, approval_rationale,
                    guardrail_overrides_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    review.draft_version,
                    review.decision,
                    review.llm_raw_decision,
                    review.overall_score,
                    review.approval_threshold,
                    json.dumps([c.model_dump() for c in review.criteria_scores], ensure_ascii=False),
                    json.dumps([c.model_dump() for c in review.unsupported_claims], ensure_ascii=False),
                    json.dumps(review.grammar_and_clarity_issues, ensure_ascii=False),
                    json.dumps(review.corrections, ensure_ascii=False),
                    review.summary,
                    review.approval_rationale,
                    json.dumps(review.guardrail_overrides, ensure_ascii=False),
                    review.created_at,
                ),
            )
            await conn.execute(
                "UPDATE runs SET updated_at = ? WHERE id = ?",
                (utc_now_iso(), run_id),
            )
            await conn.commit()
        finally:
            await conn.close()

    async def upsert_execution(self, record: AgentExecutionRecord) -> None:
        conn = await self._connect()
        try:
            await conn.execute(
                """
                INSERT OR REPLACE INTO agent_executions (
                    id, run_id, agent_name, attempt, cycle, status,
                    started_at, completed_at, duration_ms, model_used,
                    input_summary, output_json, error_message, metadata_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record.id,
                    record.run_id,
                    record.agent_name,
                    record.attempt,
                    record.cycle,
                    record.status,
                    record.started_at,
                    record.completed_at,
                    record.duration_ms,
                    record.model_used,
                    record.input_summary,
                    json.dumps(record.output_data, ensure_ascii=False)
                    if record.output_data is not None
                    else None,
                    record.error_message,
                    json.dumps(record.metadata, ensure_ascii=False),
                ),
            )
            await conn.execute(
                "UPDATE runs SET updated_at = ? WHERE id = ?",
                (utc_now_iso(), record.run_id),
            )
            await conn.commit()
        finally:
            await conn.close()

    async def append_event(self, event: WorkflowEvent) -> WorkflowEvent:
        conn = await self._connect()
        try:
            cur = await conn.execute(
                """
                INSERT INTO events (run_id, event_type, agent_name, status, message, payload_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    event.run_id,
                    event.event_type,
                    event.agent_name,
                    event.status,
                    event.message,
                    json.dumps(event.payload, ensure_ascii=False),
                    event.created_at,
                ),
            )
            await conn.commit()
            return event.model_copy(update={"id": cur.lastrowid})
        finally:
            await conn.close()

    async def list_events(self, run_id: str, *, after_id: int = 0) -> list[WorkflowEvent]:
        conn = await self._connect()
        try:
            async with conn.execute(
                "SELECT * FROM events WHERE run_id = ? AND id > ? ORDER BY id ASC",
                (run_id, after_id),
            ) as cur:
                rows = await cur.fetchall()
            return [
                WorkflowEvent(
                    id=r["id"],
                    run_id=r["run_id"],
                    event_type=r["event_type"],
                    agent_name=r["agent_name"],
                    status=r["status"],
                    message=r["message"],
                    payload=json.loads(r["payload_json"]),
                    created_at=r["created_at"],
                )
                for r in rows
            ]
        finally:
            await conn.close()
