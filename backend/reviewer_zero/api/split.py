"""POST /api/split: the only way in for split texts.

The body is the raw file. It is read into memory here: FastAPI's UploadFile would write files
over 1 MB to a temporary file on disk.
"""

from __future__ import annotations

import asyncio
import logging
import threading
from urllib.parse import unquote

from fastapi import APIRouter, HTTPException, Request
from starlette.requests import ClientDisconnect

from reviewer_zero.api.gate import AlreadyRunning, Busy
from reviewer_zero.api.streaming import TicketedStream
from reviewer_zero.checks.split.card import split_card
from reviewer_zero.checks.split.classifier import NoWordsError, check_split
from reviewer_zero.checks.split.parse import UploadError, parse_split
from reviewer_zero.core.cards import ResultCard
from reviewer_zero.core.events import EventSink

logger = logging.getLogger(__name__)
router = APIRouter()

_FULL = "Too many checks are waiting. Try again in a minute."


async def _read_body(request: Request, max_bytes: int, timeout_s: float) -> bytes:
    too_big = HTTPException(413, f"The file is larger than {max_bytes // 1_000_000} MB.")
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > max_bytes:
        raise too_big
    body = bytearray()
    try:
        async with asyncio.timeout(timeout_s):
            async for part in request.stream():
                body += part
                if len(body) > max_bytes:
                    raise too_big
    except TimeoutError:
        raise HTTPException(408, "The upload took too long. Please try again.") from None
    except ClientDisconnect:
        raise HTTPException(400, "The upload was interrupted.") from None
    return bytes(body)


def _explain(exc: Exception) -> str:
    if isinstance(exc, NoWordsError):
        return "The texts have no words in common, so there is nothing to compare."
    return "The check stopped because of an error on our side. Please try again."


@router.post("/api/split")
async def split(request: Request) -> TicketedStream:
    state = request.app.state
    cfg = state.config.split
    visitor = state.visitors.key(request)
    for window, used in (
        (state.split_window, f"You have used your {cfg.per_hour} checks for this hour."),
        (state.upload_window, "You have uploaded too many files this hour."),
    ):
        if wait_s := window.retry_after(visitor):
            raise HTTPException(
                429,
                f"{used} Try again in about {max(1, round(wait_s / 60))} min.",
                headers={"Retry-After": str(wait_s)},
            )
    try:
        ticket = state.split_gate.enter(visitor)
    except AlreadyRunning:
        raise HTTPException(
            429, "Your last check is still running or stopping. Try again in a few seconds."
        ) from None
    except Busy:
        raise HTTPException(503, _FULL) from None

    state.upload_window.hit(visitor)
    try:
        raw = await _read_body(request, int(cfg.max_upload_mb * 1_000_000), cfg.upload_timeout_s)
        columns = [
            unquote(request.headers.get(h, "")) for h in ("x-text-column", "x-member-column")
        ]
        async with state.parse_lock:  # one file in parsed form at a time keeps memory bounded
            parsed = await asyncio.to_thread(parse_split, raw, cfg, *columns)
        del raw
        ticket.join_line()
    except Busy:
        ticket.release()
        raise HTTPException(503, _FULL) from None
    except UploadError as exc:
        ticket.release()
        raise HTTPException(422, str(exc)) from None
    except BaseException:
        ticket.release()
        raise
    state.split_window.hit(visitor)

    def run(sink: EventSink, cancelled: threading.Event) -> ResultCard:
        result = check_split(
            parsed.members, parsed.nonmembers, state.pool, cfg.shuffles, sink, cancelled
        )
        card = split_card(result, parsed, cfg)
        try:
            state.store.count("split")
        except Exception as exc:  # a full disk must not cost the visitor the result
            logger.error("count not stored", exc_info=exc)
        return card

    return TicketedStream(ticket, run, _explain)
