"""Progress events. Checks report to an EventSink; the API streams them to the browser."""

from __future__ import annotations

import asyncio
from typing import Any, Protocol


class EventSink(Protocol):
    def step_started(self, step_id: str, name: str) -> None: ...

    def step_progress(self, step_id: str, done: int, total: int) -> None: ...

    def step_finished(self, step_id: str) -> None: ...

    def queries(self, queries: list[str]) -> None: ...


class NullSink:
    def step_started(self, step_id: str, name: str) -> None:
        pass

    def step_progress(self, step_id: str, done: int, total: int) -> None:
        pass

    def step_finished(self, step_id: str) -> None:
        pass

    def queries(self, queries: list[str]) -> None:
        pass


class QueueSink:
    """Hands events from a worker thread to an asyncio queue. Events carry no
    user text, except the search queries, which the visitor sees and can edit."""

    def __init__(self, loop: asyncio.AbstractEventLoop, queue: asyncio.Queue[dict[str, Any]]):
        self._loop, self._queue = loop, queue

    def _put(self, event: dict[str, Any]) -> None:
        self._loop.call_soon_threadsafe(self._queue.put_nowait, event)

    def step_started(self, step_id: str, name: str) -> None:
        self._put({"type": "step", "id": step_id, "name": name, "state": "running"})

    def step_progress(self, step_id: str, done: int, total: int) -> None:
        self._put({"type": "progress", "id": step_id, "done": done, "total": total})

    def step_finished(self, step_id: str) -> None:
        self._put({"type": "step", "id": step_id, "state": "done"})

    def queries(self, queries: list[str]) -> None:
        self._put({"type": "queries", "queries": queries})
