"""FastAPI app: the API and the built page from one process."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import AsyncIterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from functools import partial

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from reviewer_zero.api import chat, feedback, label, novelty, operator, plan, split
from reviewer_zero.api.gate import Gate
from reviewer_zero.api.limits import SmallBodies
from reviewer_zero.api.visitors import SlidingWindow, Visitors
from reviewer_zero.checks.label.lookup import load_labels
from reviewer_zero.checks.novelty.flow import Library
from reviewer_zero.checks.split.classifier import ShufflePool
from reviewer_zero.core.config import ROOT, cpu_workers, data_dir, get_config
from reviewer_zero.core.llm import LLMClient
from reviewer_zero.core.logs import configure_logging, loop_exception_handler, no_core_dumps
from reviewer_zero.core.store import Store

logger = logging.getLogger("reviewer_zero")

_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
        "frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    ),
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
}


_METHODS = {"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"}


class HeadersAndLog:
    """Security headers and a log line with method, route, status and time. No IP, no query."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        start, status = time.monotonic(), 0

        async def send_with_headers(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                headers = MutableHeaders(scope=message)
                for name, value in _HEADERS.items():
                    headers.setdefault(name, value)
            await send(message)

        try:
            await self.app(scope, receive, send_with_headers)
        finally:
            route = scope.get("route")
            if path := getattr(route, "path", None):  # the pattern, never what the visitor typed
                method = scope["method"] if scope["method"] in _METHODS else "OTHER"
                ms = round((time.monotonic() - start) * 1000)
                logger.info("%s %s %s %sms", method, path, status, ms)


def _count(store: Store, check: str) -> None:
    try:
        store.count(check)
    except Exception as exc:  # a full disk must not cost the visitor the result
        logger.error("count not stored", exc_info=exc)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    no_core_dumps()
    configure_logging()
    asyncio.get_running_loop().set_exception_handler(loop_exception_handler)
    config = get_config()
    state = app.state
    state.config = config
    state.store = Store(data_dir() / "reviewer_zero.sqlite3")
    state.count = partial(_count, state.store)
    state.visitors = Visitors()
    state.split_window = SlidingWindow(config.split.per_hour, 3600)
    state.upload_window = SlidingWindow(config.split.uploads_per_hour, 3600)
    state.label_window = SlidingWindow(config.label.per_minute, 60)
    state.feedback_window = SlidingWindow(config.feedback.per_hour, 3600)
    state.labels = load_labels(ROOT / "data/labels.json")
    state.split_gate = Gate(config.split.waiting, config.split.uploads)
    state.parse_lock = asyncio.Lock()
    state.plan_window = SlidingWindow(config.plan.per_day, 86_400)
    state.plan_gate = Gate(config.plan.waiting, uploads=1, running=config.plan.running)
    state.novelty_window = SlidingWindow(config.novelty.per_day, 86_400)
    state.novelty_gate = Gate(config.novelty.waiting, uploads=1)
    state.chat_window = SlidingWindow(config.chat.per_day, 86_400)
    state.chatting = set()  # visitors with a message on its way
    state.chat_pool = ThreadPoolExecutor(6, "chat")
    state.llm = LLMClient(config.llm, state.store)
    state.library = Library(config.novelty, data_dir())
    state.pool = ShufflePool(cpu_workers())
    await asyncio.to_thread(state.pool.warm_up)
    logger.info("ready with %s workers", state.pool.workers)
    yield
    await asyncio.to_thread(state.pool.close)
    state.chat_pool.shutdown(wait=False, cancel_futures=True)
    state.llm.close()
    state.library.close()


def create_app() -> FastAPI:
    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(SmallBodies)
    app.add_middleware(HeadersAndLog)  # added last, so it also covers refused bodies
    for part in (split, label, plan, novelty, chat, feedback, operator):
        app.include_router(part.router)

    @app.get("/api/health")
    def health(request: Request) -> dict[str, object]:
        return {"ok": True, "checks_run": request.app.state.store.totals()}

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, exc: RequestValidationError) -> JSONResponse:
        # FastAPI's default repeats the input in the reply.
        return JSONResponse({"detail": "This request is not valid."}, status_code=422)

    @app.exception_handler(Exception)
    async def failed(request: Request, exc: Exception) -> JSONResponse:
        return JSONResponse({"detail": "Something went wrong on our side."}, status_code=500)

    dist = ROOT / "frontend/dist"
    if dist.is_dir():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")
        logo = "reviewer-zero-logo"
        app.mount(f"/{logo}", StaticFiles(directory=dist / logo, check_dir=False), name="logo")
        app.mount("/examples", StaticFiles(directory=ROOT / "data/examples"), name="examples")

        @app.get("/")
        def page() -> FileResponse:
            return FileResponse(dist / "index.html", headers={"Cache-Control": "no-cache"})

    return app


app = create_app()
