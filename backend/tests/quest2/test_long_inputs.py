"""Quest 2 — Category 4: Extremely Long Inputs & Resource Bounds (Q2-LI-01 .. Q2-LI-05)."""

from __future__ import annotations

import time
from pathlib import Path

from httpx import ASGITransport, AsyncClient

from app.agents.base import RunContext
from app.agents.writer import run_writer
from app.api.main import create_app
from app.config import Settings
from app.schemas.domain import PlannerOutput, ResearchOutput, RunDetail, utc_now_iso
from app.services.sanitizer import sanitize_untrusted_text
from app.storage.sqlite_repo import SQLiteRunRepository
from tests.conftest import (
    ScriptedLLMClient,
    ScriptedSearchClient,
    sample_planner_payload,
    sample_sources,
    sample_writer_payload,
)


async def test_q2_li_01_rejects_oversized_api_brief_fields(tmp_path: Path) -> None:
    repo = SQLiteRunRepository(tmp_path / "li.db")
    await repo.initialize()
    app = create_app(
        settings_factory=lambda: Settings(_env_file=None, GEMINI_API_KEY="k", TAVILY_API_KEY="t", DATABASE_URL=str(tmp_path / "li.db")),  # type: ignore[call-arg]
        repository=repo,
        enable_checkpointer=False,
    )
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        assert (
            await client.post(
                "/api/runs",
                json={"topic": "x" * 401, "content_format": "article", "target_audience": "Devs", "tone": "technical"},
            )
        ).status_code == 422
        assert (
            await client.post(
                "/api/runs",
                json={"topic": "Valid topic", "content_format": "article", "target_audience": "x" * 241, "tone": "technical"},
            )
        ).status_code == 422
        assert (
            await client.post(
                "/api/runs",
                json={
                    "topic": "Valid topic",
                    "content_format": "article",
                    "target_audience": "Devs",
                    "tone": "technical",
                    "additional_instructions": "y" * 1201,
                },
            )
        ).status_code == 422


def test_q2_li_02_repeated_paragraphs_and_250kb_html_sanitize_fast() -> None:
    """Q2-LI-02/03: 250KB HTML + script soup must sanitize quickly with bounded output."""
    chunk = "<div><script>var x=1;</script><!-- comment -->Battery storage analysis paragraph.</div>\n"
    huge = chunk * 2800  # ~250KB
    t0 = time.monotonic()
    cleaned, _ = sanitize_untrusted_text(huge, max_chars=1200)
    elapsed = time.monotonic() - t0
    assert len(cleaned) <= 1200
    assert "<script>" not in cleaned
    assert elapsed < 1.5, f"Sanitizer took too long on 250KB input: {elapsed:.2f}s"


def test_q2_li_03_handles_unclosed_html_comment_without_redos() -> None:
    """Q2-LI-03: Malformed unclosed HTML comments must not stall regex engine."""
    evil = "<!-- " + ("a " * 30000)
    t0 = time.monotonic()
    cleaned, _ = sanitize_untrusted_text(evil, max_chars=1000)
    assert len(cleaned) <= 1000
    assert (time.monotonic() - t0) < 1.0


async def test_q2_li_04_writer_truncation_closes_open_code_fence(temp_repo, event_bus) -> None:
    """Q2-LI-04: Truncating mid-code-block must append a closing fence so Markdown stays valid."""
    run = RunDetail(
        id="q2_li_04",
        topic="Code heavy guide",
        content_format="technical_guide",
        target_audience="Developers",
        tone="technical",
        status="running",
        created_at=utc_now_iso(),
        updated_at=utc_now_iso(),
    )
    await temp_repo.create_run(run)

    payload = sample_writer_payload()
    payload.content_markdown = "Intro paragraph.\n\n```python\n" + ("print('hello world')\n" * 80) + "```"
    llm = ScriptedLLMClient([payload])
    ctx = RunContext(run_id=run.id, llm_client=llm, search_client=ScriptedSearchClient(), repository=temp_repo, event_bus=event_bus)

    out = await run_writer(
        {
            "run_id": run.id,
            "topic": run.topic,
            "content_format": "technical_guide",
            "target_audience": "Developers",
            "tone": "technical",
            "plan": PlannerOutput(**sample_planner_payload().model_dump()),
            "research": ResearchOutput(research_status="complete", research_summary="ok", sources=sample_sources()),
            "max_content_length": 450,
            "draft_sequence": 0,
            "revision_count": 0,
        },
        ctx,
    )
    draft = out["current_draft"]
    assert draft.truncated is True
    assert draft.content_markdown.count("```") % 2 == 0, "Truncated draft left an unclosed code fence!"


async def test_q2_li_05_patch_draft_rejects_over_limit_markdown(tmp_path: Path) -> None:
    repo = SQLiteRunRepository(tmp_path / "li5.db")
    await repo.initialize()
    app = create_app(
        settings_factory=lambda: Settings(_env_file=None, GEMINI_API_KEY="k", TAVILY_API_KEY="t", DATABASE_URL=str(tmp_path / "li5.db")),  # type: ignore[call-arg]
        repository=repo,
        enable_checkpointer=False,
    )
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        res = await client.patch("/api/runs/run_any/draft", json={"content_markdown": "z" * 100001})
        assert res.status_code == 422
