"""End-to-end API + SQLite + LangGraph workflow tests (mocked providers in tests only)."""

from __future__ import annotations

import asyncio
from pathlib import Path

from httpx import ASGITransport, AsyncClient

from app.api.main import create_app
from app.config import Settings
from app.storage.sqlite_repo import SQLiteRunRepository
from tests.conftest import (
    ScriptedLLMClient,
    ScriptedSearchClient,
    sample_planner_payload,
    sample_researcher_payload,
    sample_reviewer_payload,
    sample_sources,
    sample_writer_payload,
)


async def _wait_for_terminal(client: AsyncClient, run_id: str, timeout: float = 5.0) -> dict:
    deadline = asyncio.get_event_loop().time() + timeout
    while asyncio.get_event_loop().time() < deadline:
        res = await client.get(f"/api/runs/{run_id}")
        assert res.status_code == 200
        data = res.json()
        if data["status"] in ("approved", "completed_with_warnings", "rejected", "failed", "cancelled"):
            return data
        await asyncio.sleep(0.05)
    raise AssertionError(f"Run {run_id} did not finish within {timeout}s")


async def test_full_end_to_end_run_edit_export_regenerate_delete(tmp_path: Path) -> None:
    db_path = tmp_path / "e2e.db"
    ckpt_path = tmp_path / "e2e_ckpt.sqlite"

    def settings_fn() -> Settings:
        return Settings(
            _env_file=None,  # type: ignore[call-arg]
            GEMINI_API_KEY="test-only",
            TAVILY_API_KEY="test-only",
            DATABASE_URL=str(db_path),
            CHECKPOINT_DB_PATH=str(ckpt_path),
            MAX_REVISIONS=2,
            APPROVAL_SCORE_THRESHOLD=7.5,
        )

    llm = ScriptedLLMClient(
        [
            # Initial run with 1 revision cycle
            sample_planner_payload(),
            sample_researcher_payload(),
            sample_writer_payload(title="Initial Draft Title"),
            sample_reviewer_payload(decision="needs_revision", base_score=6.2),
            sample_writer_payload(title="Approved Editorial Title", revision_notes="Resolved review items."),
            sample_reviewer_payload(decision="approved", base_score=8.7),
            # Regeneration cycle (Writer -> Reviewer only)
            sample_writer_payload(title="Regenerated Executive Draft", revision_notes="Reframed for executives."),
            sample_reviewer_payload(decision="approved", base_score=8.9),
        ]
    )
    search = ScriptedSearchClient(lambda _q, _m: sample_sources())

    repo = SQLiteRunRepository(db_path)
    await repo.initialize()
    app = create_app(
        settings_factory=settings_fn,
        repository=repo,
        llm_client_override=llm,
        search_client_override=search,
        enable_checkpointer=True,
    )

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Start workflow
        create_res = await client.post(
            "/api/runs",
            json={
                "topic": "Sodium-ion batteries for municipal grid storage",
                "content_format": "deep_dive",
                "target_audience": "Utility planners",
                "tone": "analytical",
                "max_revisions": 2,
            },
        )
        assert create_res.status_code == 202
        run_id = create_res.json()["id"]

        # 2. Wait for real LangGraph background execution
        final_run = await _wait_for_terminal(client, run_id)
        assert final_run["status"] == "approved"
        assert final_run["revision_count"] == 1
        assert len(final_run["drafts"]) == 2
        assert len(final_run["reviews"]) == 2
        assert final_run["final_draft"]["title"] == "Approved Editorial Title"
        assert final_run["research"]["research_status"] == "complete"
        assert len(final_run["research"]["sources"]) == 2
        assert len(final_run["executions"]) == 6
        assert ckpt_path.exists()

        # 3. Verify persisted SSE event stream replay
        sse_res = await client.get(f"/api/runs/{run_id}/events")
        assert sse_res.status_code == 200
        assert "event: run_completed" in sse_res.text
        assert "event: agent_completed" in sse_res.text

        # 4. Save manual edit
        edit_res = await client.patch(
            f"/api/runs/{run_id}/draft",
            json={
                "title": "Human-Edited Final Title",
                "subtitle": "Tightened subtitle.",
                "content_markdown": "Edited body citing [Assessment](https://energy.example.org/sodium-ion-2026).",
            },
        )
        assert edit_res.status_code == 200
        edited = edit_res.json()
        assert edited["version"] == 3
        assert edited["is_user_edit"] is True

        # 5. Export Markdown
        export_res = await client.get(f"/api/runs/{run_id}/export?version=3")
        assert export_res.status_code == 200
        assert "text/markdown" in export_res.headers["content-type"]
        assert "Human-Edited Final Title" in export_res.text
        assert "## Sources" in export_res.text

        # 6. Regenerate from saved plan & research
        regen_res = await client.post(
            f"/api/runs/{run_id}/regenerate",
            json={"instructions": "Make it tighter for executives.", "tone": "authoritative"},
        )
        assert regen_res.status_code == 202
        regen_final = await _wait_for_terminal(client, run_id)
        assert regen_final["status"] == "approved"
        assert len(regen_final["drafts"]) == 4
        assert regen_final["final_draft"]["title"] == "Regenerated Executive Draft"

        # 7. History list & search
        list_res = await client.get("/api/runs?q=Sodium-ion")
        assert list_res.status_code == 200
        rows = list_res.json()
        assert len(rows) == 1
        assert rows[0]["id"] == run_id

        # 8. Delete run
        del_res = await client.delete(f"/api/runs/{run_id}")
        assert del_res.status_code == 204
        gone_res = await client.get(f"/api/runs/{run_id}")
        assert gone_res.status_code == 404
