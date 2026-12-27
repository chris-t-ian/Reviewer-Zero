"""Newline-delimited JSON over a POST response: queue position, progress, then card or error."""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import threading
from collections.abc import AsyncIterator, Callable
from typing import Any

from starlette.responses import StreamingResponse
from starlette.types import Receive, Scope, Send

from reviewer_zero.api.gate import Ticket
from reviewer_zero.core.cards import ResultCard
from reviewer_zero.core.events import EventSink, QueueSink

logger = logging.getLogger(__name__)
HEARTBEAT_S = 10.0

# Strong references: asyncio itself only keeps weak ones to running tasks.
_running: set[asyncio.Task[ResultCard]] = set()

Run = Callable[[EventSink, threading.Event], ResultCard]


class TicketedStream(StreamingResponse):
    """Frees the ticket when the check has really ended, even if the visitor has left or
    streaming never started."""

    def __init__(self, ticket: Ticket, run: Run, explain: Callable[[Exception], str]) -> None:
        self._ticket, self._run, self._explain = ticket, run, explain
        self._started = False
        super().__init__(
            self._stream(),
            media_type="application/x-ndjson",
            headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
        )

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            if not self._started:
                self._ticket.release()

    async def _stream(self) -> AsyncIterator[bytes]:
        ticket = self._ticket
        while not ticket.turn.is_set():
            yield _line({"type": "queued", "ahead": ticket.ahead})
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(ticket.turn.wait(), timeout=2.0)
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        cancelled = threading.Event()
        sink = QueueSink(asyncio.get_running_loop(), queue)
        task = asyncio.create_task(asyncio.to_thread(self._run, sink, cancelled))
        self._started = True
        _running.add(task)

        def ended(done: asyncio.Task[ResultCard]) -> None:
            _running.discard(done)
            if not done.cancelled():
                done.exception()  # mark as seen, or asyncio logs it once the visitor has left
            ticket.release()
            queue.put_nowait({"type": "end"})

        task.add_done_callback(ended)
        try:
            while True:
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=HEARTBEAT_S)
                except TimeoutError:
                    event = {"type": "alive"}
                if event["type"] == "end":
                    break
                yield _line(event)
            if exc := task.exception():
                logger.error("check failed", exc_info=exc)
                message = self._explain(exc) if isinstance(exc, Exception) else "Stopped."
                yield _line({"type": "error", "message": message})
            else:
                yield _line({"type": "result", "card": task.result().model_dump(mode="json")})
        finally:
            cancelled.set()  # visitor gone: the remaining shuffles are not run


def _line(event: dict[str, Any]) -> bytes:
    return json.dumps(event, ensure_ascii=False).encode() + b"\n"
