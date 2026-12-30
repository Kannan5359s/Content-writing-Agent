"""Shared execution context and instrumentation wrapper for all agents."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Awaitable, Callable

from app.schemas.domain import (
    AgentExecutionRecord,
    AgentName,
    ExecutionStatus,
    WorkflowEvent,
    new_id,
    utc_now_iso,
)
from app.services.events import EventBus
from app.services.llm_client import LLMClient
from app.services.search_client import SearchClient
from app.storage.repository import RunRepository


logger = logging.getLogger(__name__)


@dataclass
class RunContext:
    """Runtime dependencies injected into LangGraph nodes without polluting serialized state."""

    run_id: str
    llm_client: LLMClient
    search_client: SearchClient
    repository: RunRepository
    event_bus: EventBus

    async def emit(
        self,
        *,
        event_type: str,
        message: str,
        agent_name: AgentName | None = None,
        status: str | None = None,
        payload: dict | None = None,
    ) -> WorkflowEvent:
        event = WorkflowEvent(
            run_id=self.run_id,
            event_type=event_type,
            agent_name=agent_name,
            status=status,
            message=message,
            payload=payload or {},
            created_at=utc_now_iso(),
        )
        saved = await self.repository.append_event(event)
        await self.event_bus.publish(saved)
        return saved


async def execute_agent_step(
    *,
    ctx: RunContext,
    agent_name: AgentName,
    cycle: int,
    input_summary: str,
    runner: Callable[[], Awaitable[tuple[dict, ExecutionStatus, str | None, dict]]],
) -> AgentExecutionRecord:
    """Run an agent body with persistent start/end records, timing, and SSE events.

    `runner` returns (output_data, status, model_used, metadata).
    """
    exec_id = new_id(f"exec_{agent_name[:4]}")
    started_at = utc_now_iso()
    t0 = time.monotonic()

    record = AgentExecutionRecord(
        id=exec_id,
        run_id=ctx.run_id,
        agent_name=agent_name,
        attempt=1,
        cycle=cycle,
        status="running",
        started_at=started_at,
        input_summary=input_summary[:500],
    )
    await ctx.repository.upsert_execution(record)
    await ctx.emit(
        event_type="agent_started",
        agent_name=agent_name,
        status="running",
        message=f"{agent_name.capitalize()} started (cycle {cycle}).",
        payload={"execution_id": exec_id, "cycle": cycle, "started_at": started_at},
    )
    logger.info(
        "agent_started",
        extra={"run_id": ctx.run_id, "agent": agent_name, "cycle": cycle, "execution_id": exec_id},
    )

    try:
        output_data, final_status, model_used, metadata = await runner()
        duration_ms = int((time.monotonic() - t0) * 1000)
        completed_at = utc_now_iso()
        record = record.model_copy(
            update={
                "status": final_status,
                "completed_at": completed_at,
                "duration_ms": duration_ms,
                "model_used": model_used,
                "output_data": output_data,
                "metadata": metadata,
                "attempt": int(metadata.get("llm_attempts", 1)),
            }
        )
        await ctx.repository.upsert_execution(record)
        await ctx.emit(
            event_type="agent_completed",
            agent_name=agent_name,
            status=final_status,
            message=f"{agent_name.capitalize()} finished with status '{final_status}' in {duration_ms}ms.",
            payload={
                "execution_id": exec_id,
                "cycle": cycle,
                "duration_ms": duration_ms,
                "completed_at": completed_at,
                "model_used": model_used,
            },
        )
        logger.info(
            "agent_completed",
            extra={
                "run_id": ctx.run_id,
                "agent": agent_name,
                "cycle": cycle,
                "status": final_status,
                "duration_ms": duration_ms,
            },
        )
        return record

    except Exception as exc:
        duration_ms = int((time.monotonic() - t0) * 1000)
        completed_at = utc_now_iso()
        error_msg = str(exc)
        record = record.model_copy(
            update={
                "status": "failed",
                "completed_at": completed_at,
                "duration_ms": duration_ms,
                "error_message": error_msg[:1500],
            }
        )
        await ctx.repository.upsert_execution(record)
        await ctx.emit(
            event_type="agent_failed",
            agent_name=agent_name,
            status="failed",
            message=f"{agent_name.capitalize()} failed: {error_msg[:240]}",
            payload={
                "execution_id": exec_id,
                "cycle": cycle,
                "duration_ms": duration_ms,
                "error": error_msg[:500],
            },
        )
        logger.error(
            "agent_failed",
            extra={
                "run_id": ctx.run_id,
                "agent": agent_name,
                "cycle": cycle,
                "duration_ms": duration_ms,
                "error": error_msg[:500],
            },
        )
        raise
