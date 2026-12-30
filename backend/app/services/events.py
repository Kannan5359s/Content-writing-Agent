"""In-memory async EventBus for real-time Server-Sent Events (SSE) delivery."""

from __future__ import annotations

import asyncio
from collections import defaultdict
from contextlib import asynccontextmanager
from typing import AsyncIterator

from app.schemas.domain import WorkflowEvent


class EventBus:
    """Broadcasts persisted WorkflowEvents to active SSE subscribers per run."""

    def __init__(self) -> None:
        self._subscribers: dict[str, set[asyncio.Queue[WorkflowEvent]]] = defaultdict(set)

    @asynccontextmanager
    async def subscribe(self, run_id: str) -> AsyncIterator[asyncio.Queue[WorkflowEvent]]:
        queue: asyncio.Queue[WorkflowEvent] = asyncio.Queue(maxsize=256)
        self._subscribers[run_id].add(queue)
        try:
            yield queue
        finally:
            subs = self._subscribers.get(run_id)
            if subs is not None:
                subs.discard(queue)
                if not subs:
                    self._subscribers.pop(run_id, None)

    async def publish(self, event: WorkflowEvent) -> None:
        subs = list(self._subscribers.get(event.run_id, ()))
        for queue in subs:
            try:
                queue.put_nowait(event)
            except asyncio.QueueFull:
                # Drop oldest buffered event rather than stalling agent execution
                try:
                    queue.get_nowait()
                    queue.put_nowait(event)
                except (asyncio.QueueEmpty, asyncio.QueueFull):
                    pass
