"""Async execution manager that runs LangGraph workflows with lifecycle & checkpointing."""

from __future__ import annotations

import asyncio
import logging
from contextlib import AsyncExitStack
from pathlib import Path
from typing import Literal

from app.agents.base import RunContext
from app.graph.workflow import build_editorial_graph, derive_final_status
from app.schemas.domain import RunDetail, WorkflowEvent, utc_now_iso
from app.schemas.state import EditorialState
from app.services.events import EventBus
from app.services.llm_client import LLMClient
from app.services.search_client import SearchClient
from app.storage.repository import RunRepository


logger = logging.getLogger(__name__)


async def execute_editorial_workflow(
    *,
    initial_state: EditorialState,
    llm_client: LLMClient,
    search_client: SearchClient,
    repository: RunRepository,
    event_bus: EventBus,
    start_from: Literal["planner", "writer"] = "planner",
    checkpoint_db_path: Path | None = None,
    thread_id: str | None = None,
) -> EditorialState:
    """Run the compiled LangGraph workflow and persist terminal run status + events."""
    run_id = initial_state["run_id"]
    ctx = RunContext(
        run_id=run_id,
        llm_client=llm_client,
        search_client=search_client,
        repository=repository,
        event_bus=event_bus,
    )

    # Hard upper bound guarding against accidental graph recursion loops
    max_revs = int(initial_state.get("max_revisions", 2))
    recursion_limit = 6 + (max_revs * 2) + 4
    effective_thread = thread_id or run_id

    try:
        await repository.update_run_status(run_id, "running", error_message="")
        await ctx.emit(
            event_type="run_started",
            status="running",
            message=(
                "Starting full 4-agent editorial workflow."
                if start_from == "planner"
                else "Starting editorial regeneration (Writer -> Reviewer cycle)."
            ),
            payload={"start_from": start_from, "max_revisions": initial_state.get("max_revisions", 2)},
        )

        async with AsyncExitStack() as stack:
            checkpointer = None
            if checkpoint_db_path is not None:
                from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

                checkpoint_db_path.parent.mkdir(parents=True, exist_ok=True)
                checkpointer = await stack.enter_async_context(
                    AsyncSqliteSaver.from_conn_string(str(checkpoint_db_path))
                )

            compiled = build_editorial_graph(
                ctx,
                start_from=start_from,
                checkpointer=checkpointer,
            )

            invoke_config: dict = {"recursion_limit": recursion_limit}
            if checkpointer is not None:
                invoke_config["configurable"] = {"thread_id": effective_thread}

            final_state: EditorialState = await compiled.ainvoke(
                initial_state,
                config=invoke_config,
            )

        final_status = derive_final_status(final_state)
        completed_at = utc_now_iso()
        revision_count = int(final_state.get("revision_count", 0))
        final_state["final_status"] = final_status

        await repository.update_run_status(
            run_id,
            final_status,
            revision_count=revision_count,
            completed_at=completed_at,
        )

        review = final_state.get("current_review")
        await ctx.emit(
            event_type="run_completed",
            status=final_status,
            message=(
                f"Workflow finished with status '{final_status}'"
                + (
                    f" (score {review.overall_score:.2f}/10, {revision_count} revision(s))."
                    if review
                    else "."
                )
            ),
            payload={
                "final_status": final_status,
                "revision_count": revision_count,
                "overall_score": review.overall_score if review else None,
                "decision": review.decision if review else None,
                "completed_at": completed_at,
            },
        )
        return final_state

    except asyncio.CancelledError:
        completed_at = utc_now_iso()
        try:
            existing = await repository.get_run(run_id)
            if existing is not None:
                await repository.update_run_status(
                    run_id,
                    "cancelled",
                    error_message="Workflow cancelled.",
                    completed_at=completed_at,
                )
                await ctx.emit(
                    event_type="run_cancelled",
                    status="cancelled",
                    message="Workflow execution was cancelled.",
                )
        except Exception:
            # Run was likely deleted concurrently while cancelling
            pass
        raise

    except Exception as exc:
        completed_at = utc_now_iso()
        err_text = str(exc)
        await repository.update_run_status(
            run_id,
            "failed",
            error_message=err_text[:2000],
            completed_at=completed_at,
        )
        await ctx.emit(
            event_type="run_failed",
            status="failed",
            message=f"Workflow failed: {err_text[:300]}",
            payload={"error": err_text[:800]},
        )
        logger.error("workflow_failed", extra={"run_id": run_id, "error": err_text[:500]})
        raise


class WorkflowRunner:
    """Tracks background workflow asyncio tasks so FastAPI returns 202 promptly and SSE streams live."""

    def __init__(self) -> None:
        self._tasks: dict[str, asyncio.Task[None]] = {}
        self._reserved: set[str] = set()

    def is_running(self, run_id: str) -> bool:
        if run_id in self._reserved:
            return True
        task = self._tasks.get(run_id)
        return task is not None and not task.done()

    def try_reserve(self, run_id: str) -> bool:
        """Atomically reserve run_id before async setup so concurrent requests cannot race."""
        if self.is_running(run_id):
            return False
        self._reserved.add(run_id)
        return True

    def release_reservation(self, run_id: str) -> None:
        self._reserved.discard(run_id)

    def start(self, run_id: str, coro) -> asyncio.Task[None]:
        async def _guarded() -> None:
            try:
                await coro
            except Exception:
                # Errors are already persisted and emitted inside execute_editorial_workflow
                pass
            finally:
                self._tasks.pop(run_id, None)
                self._reserved.discard(run_id)

        task = asyncio.create_task(_guarded(), name=f"contentflow-run-{run_id}")
        self._tasks[run_id] = task
        self._reserved.discard(run_id)
        return task

    def cancel(self, run_id: str) -> bool:
        task = self._tasks.get(run_id)
        if task is not None and not task.done():
            task.cancel()
            return True
        return False

    async def shutdown(self) -> None:
        pending = [t for t in self._tasks.values() if not t.done()]
        for t in pending:
            t.cancel()
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)
        self._tasks.clear()


def build_initial_state_from_run(
    run: RunDetail,
    *,
    max_content_length: int,
    max_search_queries: int,
    max_results_per_query: int,
    approval_score_threshold: float,
    regeneration_instructions: str = "",
    is_regeneration: bool = False,
) -> EditorialState:
    """Create a typed EditorialState dict from a RunDetail record."""
    return {
        "run_id": run.id,
        "topic": run.topic,
        "content_format": run.content_format,
        "target_audience": run.target_audience,
        "tone": run.tone,
        "additional_instructions": run.additional_instructions,
        "max_revisions": run.max_revisions,
        "approval_score_threshold": approval_score_threshold,
        "max_content_length": max_content_length,
        "max_search_queries": max_search_queries,
        "max_results_per_query": max_results_per_query,
        "regeneration_instructions": regeneration_instructions,
        "is_regeneration": is_regeneration,
        "plan": run.plan,
        "research": run.research,
        "current_draft": run.final_draft if not is_regeneration else None,
        "current_review": None,
        "drafts": [],
        "reviews": [],
        "executions": [],
        "revision_count": 0 if is_regeneration else run.revision_count,
        "draft_sequence": max((d.version for d in run.drafts), default=0),
        "error_message": None,
    }
