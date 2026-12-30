"""REST and SSE endpoints for ContentFlow AI."""

from __future__ import annotations

import asyncio
import json
import re
from typing import AsyncIterator

from fastapi import APIRouter, Header, HTTPException, Query, Request, Response, status
from fastapi.responses import StreamingResponse

from app.config import Settings
from app.schemas.domain import (
    ConfigStatusResponse,
    CreateRunRequest,
    DraftVersion,
    HealthResponse,
    RegenerateRequest,
    RunDetail,
    RunSummary,
    UpdateDraftRequest,
    WorkflowEvent,
    new_id,
    utc_now_iso,
)
from app.services.errors import ConfigurationError
from app.services.events import EventBus
from app.services.llm_client import GeminiLLMClient, LLMClient
from app.services.runner import (
    WorkflowRunner,
    build_initial_state_from_run,
    execute_editorial_workflow,
)
from app.services.sanitizer import count_words
from app.services.search_client import SearchClient, TavilySearchClient
from app.storage.repository import RunRepository


router = APIRouter(prefix="/api", tags=["contentflow"])

_TERMINAL_EVENTS = {"run_completed", "run_failed", "run_cancelled"}
_TERMINAL_RUN_STATUSES = {"approved", "completed_with_warnings", "rejected", "failed", "cancelled"}


def _get_settings(request: Request) -> Settings:
    factory = request.app.state.settings_factory
    return factory()


def _get_repo(request: Request) -> RunRepository:
    return request.app.state.repository


def _get_bus(request: Request) -> EventBus:
    return request.app.state.event_bus


def _get_runner(request: Request) -> WorkflowRunner:
    return request.app.state.runner


def _resolve_llm_client(request: Request, settings: Settings) -> LLMClient:
    override = getattr(request.app.state, "llm_client_override", None)
    if override is not None:
        return override
    key = settings.get_gemini_key()
    if not key:
        raise ConfigurationError(
            "GEMINI_API_KEY is missing. Copy .env.example to backend/.env and set GEMINI_API_KEY.",
            missing_keys=["GEMINI_API_KEY"],
        )
    return GeminiLLMClient(
        api_key=key,
        model_name=settings.gemini_model,
        timeout_seconds=settings.llm_timeout_seconds,
        max_retries=settings.llm_max_retries,
    )


def _resolve_search_client(request: Request, settings: Settings) -> SearchClient:
    override = getattr(request.app.state, "search_client_override", None)
    if override is not None:
        return override
    key = settings.get_tavily_key()
    if not key:
        raise ConfigurationError(
            "TAVILY_API_KEY is missing. Copy .env.example to backend/.env and set TAVILY_API_KEY.",
            missing_keys=["TAVILY_API_KEY"],
        )
    return TavilySearchClient(
        api_key=key,
        timeout_seconds=settings.search_timeout_seconds,
        max_retries=settings.search_max_retries,
    )


def _slugify_filename(text: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", text.lower()).strip("-")
    return (slug[:64] or "contentflow-draft") + ".md"


def _format_sse(event: WorkflowEvent) -> str:
    payload = event.model_dump_json()
    id_line = f"id: {event.id}\n" if event.id is not None else ""
    return f"{id_line}event: {event.event_type}\ndata: {payload}\n\n"


@router.get("/health", response_model=HealthResponse)
async def health(request: Request) -> HealthResponse:
    settings = _get_settings(request)
    repo = _get_repo(request)
    db_ok = await repo.health_check()
    cfg = ConfigStatusResponse(**settings.config_status())
    return HealthResponse(
        status="ok" if db_ok else "degraded",
        database_ok=db_ok,
        config=cfg,
    )


@router.get("/config/status", response_model=ConfigStatusResponse)
async def config_status(request: Request) -> ConfigStatusResponse:
    settings = _get_settings(request)
    return ConfigStatusResponse(**settings.config_status())


@router.post("/runs", response_model=RunDetail, status_code=status.HTTP_202_ACCEPTED)
async def create_run(body: CreateRunRequest, request: Request) -> RunDetail:
    settings = _get_settings(request)
    repo = _get_repo(request)
    bus = _get_bus(request)
    runner = _get_runner(request)

    missing: list[str] = []
    if getattr(request.app.state, "llm_client_override", None) is None and not settings.get_gemini_key():
        missing.append("GEMINI_API_KEY")
    if getattr(request.app.state, "search_client_override", None) is None and not settings.get_tavily_key():
        missing.append("TAVILY_API_KEY")

    if missing:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "error": "missing_credentials",
                "missing_credentials": missing,
                "message": (
                    "Cannot start a live editorial workflow because required API credential(s) "
                    f"are missing: {', '.join(missing)}. Copy .env.example to backend/.env and configure real keys."
                ),
            },
        )

    try:
        llm_client = _resolve_llm_client(request, settings)
        search_client = _resolve_search_client(request, settings)
    except ConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "error": "missing_credentials",
                "missing_credentials": exc.missing_keys,
                "message": str(exc),
            },
        ) from exc

    now = utc_now_iso()
    run_id = new_id("run")
    effective_max_revisions = (
        body.max_revisions if body.max_revisions is not None else settings.max_revisions
    )
    run = RunDetail(
        id=run_id,
        topic=body.topic,
        content_format=body.content_format,
        target_audience=body.target_audience,
        tone=body.tone,
        additional_instructions=body.additional_instructions,
        status="queued",
        revision_count=0,
        max_revisions=effective_max_revisions,
        created_at=now,
        updated_at=now,
    )
    await repo.create_run(run)

    queued_event = await repo.append_event(
        WorkflowEvent(
            run_id=run_id,
            event_type="run_queued",
            status="queued",
            message=f"Assignment queued: '{body.topic}' ({body.content_format}).",
            payload={"topic": body.topic, "content_format": body.content_format},
            created_at=now,
        )
    )
    await bus.publish(queued_event)

    initial_state = build_initial_state_from_run(
        run,
        max_content_length=settings.max_content_length,
        max_search_queries=settings.max_search_queries,
        max_results_per_query=settings.max_results_per_query,
        approval_score_threshold=settings.approval_score_threshold,
    )

    checkpoint_path = (
        settings.resolved_checkpoint_path()
        if getattr(request.app.state, "enable_checkpointer", True)
        else None
    )

    coro = execute_editorial_workflow(
        initial_state=initial_state,
        llm_client=llm_client,
        search_client=search_client,
        repository=repo,
        event_bus=bus,
        start_from="planner",
        checkpoint_db_path=checkpoint_path,
        thread_id=run_id,
    )
    runner.start(run_id, coro)

    refreshed = await repo.get_run(run_id)
    assert refreshed is not None
    return refreshed


@router.get("/runs", response_model=list[RunSummary])
async def list_runs(
    request: Request,
    limit: int = Query(default=50, ge=1, le=200),
    q: str | None = Query(default=None, max_length=200),
) -> list[RunSummary]:
    repo = _get_repo(request)
    return await repo.list_runs(limit=limit, search=q)


@router.get("/runs/{run_id}", response_model=RunDetail)
async def get_run(run_id: str, request: Request) -> RunDetail:
    repo = _get_repo(request)
    run = await repo.get_run(run_id)
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Run '{run_id}' not found.")
    return run


@router.delete("/runs/{run_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_run(run_id: str, request: Request) -> Response:
    repo = _get_repo(request)
    runner = _get_runner(request)
    runner.cancel(run_id)
    deleted = await repo.delete_run(run_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Run '{run_id}' not found.")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/runs/{run_id}/cancel")
async def cancel_run(run_id: str, request: Request) -> dict[str, object]:
    repo = _get_repo(request)
    runner = _get_runner(request)
    run = await repo.get_run(run_id)
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Run '{run_id}' not found.")
    cancelled = runner.cancel(run_id)
    return {"run_id": run_id, "cancelled": cancelled, "status": "cancelling" if cancelled else run.status}


@router.get("/runs/{run_id}/events")
async def stream_run_events(
    run_id: str,
    request: Request,
    after_id: int = Query(default=0, ge=0),
    last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
) -> StreamingResponse:
    repo = _get_repo(request)
    bus = _get_bus(request)

    run = await repo.get_run(run_id)
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Run '{run_id}' not found.")

    cursor_id = after_id
    if last_event_id and last_event_id.isdigit():
        cursor_id = max(cursor_id, int(last_event_id))

    async def event_generator() -> AsyncIterator[str]:
        sent_ids: set[int] = set()
        # Subscribe BEFORE reading persisted history to avoid missing events between replay and live tail
        async with bus.subscribe(run_id) as queue:
            historical = await repo.list_events(run_id, after_id=cursor_id)
            saw_terminal = False
            for evt in historical:
                if evt.id is not None:
                    sent_ids.add(evt.id)
                yield _format_sse(evt)
                if evt.event_type in _TERMINAL_EVENTS:
                    saw_terminal = True

            current_run = await repo.get_run(run_id)
            if saw_terminal or (current_run is not None and current_run.status in _TERMINAL_RUN_STATUSES and not _get_runner(request).is_running(run_id)):
                yield "event: stream_end\ndata: {}\n\n"
                return

            while True:
                if await request.is_disconnected():
                    break
                try:
                    evt = await asyncio.wait_for(queue.get(), timeout=15.0)
                except TimeoutError:
                    yield ": keepalive\n\n"
                    continue

                if evt.id is not None and evt.id in sent_ids:
                    continue
                if evt.id is not None:
                    sent_ids.add(evt.id)
                yield _format_sse(evt)
                if evt.event_type in _TERMINAL_EVENTS:
                    yield "event: stream_end\ndata: {}\n\n"
                    break

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.patch("/runs/{run_id}/draft", response_model=DraftVersion)
async def save_manual_draft_edit(
    run_id: str,
    body: UpdateDraftRequest,
    request: Request,
) -> DraftVersion:
    repo = _get_repo(request)
    runner = _get_runner(request)
    if runner.is_running(run_id):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot save manual edits while the workflow is actively running.",
        )
    run = await repo.get_run(run_id)
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Run '{run_id}' not found.")
    if not run.drafts:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This run does not yet have a generated draft to edit.",
        )

    latest = run.drafts[-1]
    next_version = latest.version + 1
    content = body.content_markdown
    edited = DraftVersion(
        version=next_version,
        title=(body.title if body.title is not None else latest.title) or latest.title,
        subtitle=(body.subtitle if body.subtitle is not None else latest.subtitle),
        content_markdown=content,
        sections_covered=latest.sections_covered,
        cited_source_urls=latest.cited_source_urls,
        unrecognized_urls=latest.unrecognized_urls,
        revision_notes="Manual editorial revision saved by user.",
        word_count=count_words(content),
        character_count=len(content),
        truncated=False,
        is_user_edit=True,
        is_regeneration=False,
    )
    await repo.save_draft(run_id, edited)
    await repo.append_event(
        WorkflowEvent(
            run_id=run_id,
            event_type="draft_edited",
            status="saved",
            message=f"Saved manual edit as draft v{next_version} ({edited.word_count} words).",
            payload={"version": next_version, "word_count": edited.word_count},
        )
    )
    return edited


@router.post("/runs/{run_id}/regenerate", response_model=RunDetail, status_code=status.HTTP_202_ACCEPTED)
async def regenerate_run_draft(
    run_id: str,
    body: RegenerateRequest,
    request: Request,
) -> RunDetail:
    settings = _get_settings(request)
    repo = _get_repo(request)
    bus = _get_bus(request)
    runner = _get_runner(request)

    if not runner.try_reserve(run_id):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A workflow is already running for this run.",
        )

    try:
        run = await repo.get_run(run_id)
        if run is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Run '{run_id}' not found.")
        if run.plan is None or run.research is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Regeneration requires a completed plan and research phase from the original run.",
            )

        try:
            llm_client = _resolve_llm_client(request, settings)
            # Search is not re-executed during Writer regeneration, so provide a guard client
            search_client = getattr(request.app.state, "search_client_override", None) or _UnusedSearchClient()
        except ConfigurationError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail={
                    "error": "missing_credentials",
                    "missing_credentials": exc.missing_keys,
                    "message": str(exc),
                },
            ) from exc

        effective_max_revs = (
            body.max_revisions if body.max_revisions is not None else min(run.max_revisions, 1)
        )
        updated_run = run.model_copy(
            update={
                "tone": body.tone or run.tone,
                "content_format": body.content_format or run.content_format,
                "max_revisions": effective_max_revs,
            }
        )

        initial_state = build_initial_state_from_run(
            updated_run,
            max_content_length=settings.max_content_length,
            max_search_queries=settings.max_search_queries,
            max_results_per_query=settings.max_results_per_query,
            approval_score_threshold=settings.approval_score_threshold,
            regeneration_instructions=body.instructions,
            is_regeneration=True,
        )

        await repo.update_run_status(run_id, "queued", error_message="")
        evt = await repo.append_event(
            WorkflowEvent(
                run_id=run_id,
                event_type="regeneration_queued",
                status="queued",
                message="Queued draft regeneration using existing plan and verified research.",
                payload={"instructions": body.instructions[:300]},
            )
        )
        await bus.publish(evt)

        checkpoint_path = (
            settings.resolved_checkpoint_path()
            if getattr(request.app.state, "enable_checkpointer", True)
            else None
        )
        thread_id = f"{run_id}-regen-{len(run.drafts) + 1}"

        coro = execute_editorial_workflow(
            initial_state=initial_state,
            llm_client=llm_client,
            search_client=search_client,
            repository=repo,
            event_bus=bus,
            start_from="writer",
            checkpoint_db_path=checkpoint_path,
            thread_id=thread_id,
        )
        runner.start(run_id, coro)
    except Exception:
        runner.release_reservation(run_id)
        raise

    refreshed = await repo.get_run(run_id)
    assert refreshed is not None
    return refreshed


@router.get("/runs/{run_id}/export")
async def export_run_markdown(
    run_id: str,
    request: Request,
    version: int | None = Query(default=None, ge=1),
) -> Response:
    repo = _get_repo(request)
    run = await repo.get_run(run_id)
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Run '{run_id}' not found.")
    if not run.drafts:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No generated draft available to export yet.",
        )

    draft = next((d for d in run.drafts if d.version == version), None) if version else run.drafts[-1]
    if draft is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Draft version {version} not found.",
        )

    matching_review = next(
        (r for r in reversed(run.reviews) if r.draft_version == draft.version),
        None,
    )

    lines = [
        "---",
        f"title: {json.dumps(draft.title, ensure_ascii=False)}",
        f"format: {run.content_format}",
        f"tone: {run.tone}",
        f"audience: {json.dumps(run.target_audience, ensure_ascii=False)}",
        f"draft_version: {draft.version}",
        f"word_count: {draft.word_count}",
        f"run_id: {run.id}",
        f"status: {run.status}",
    ]
    if matching_review:
        lines.append(f"review_score: {matching_review.overall_score:.2f}/10")
        lines.append(f"review_decision: {matching_review.decision}")
    lines.extend(
        [
            "---",
            "",
            f"# {draft.title}",
            "",
        ]
    )
    if draft.subtitle:
        lines.extend([f"*{draft.subtitle}*", ""])

    lines.append(draft.content_markdown.strip())

    if run.research and run.research.sources:
        lines.extend(["", "---", "", "## Sources", ""])
        for idx, src in enumerate(run.research.sources, start=1):
            date_note = f" ({src.published_date})" if src.published_date else ""
            lines.append(f"{idx}. [{src.title}]({src.url}) — {src.domain}{date_note}")

    content = "\n".join(lines) + "\n"
    filename = _slugify_filename(draft.title)
    return Response(
        content=content,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


class _UnusedSearchClient:
    async def search(self, query: str, *, max_results: int = 5):
        raise RuntimeError("SearchClient should not be invoked during Writer-only regeneration.")
