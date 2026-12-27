"""Logging that cannot leak user text: exception messages are dropped, because errors such as
"could not convert string to float: '<cell>'" quote their input."""

from __future__ import annotations

import asyncio
import logging
import resource
import sys
import threading
import traceback
from contextlib import suppress
from types import TracebackType
from typing import Any


def describe(exc: BaseException) -> str:
    """Exception types and code locations of the whole chain, without any message."""
    parts, seen = [], set()
    cur: BaseException | None = exc
    while cur is not None and id(cur) not in seen:
        seen.add(id(cur))
        where = " < ".join(
            f"{f.filename.rsplit('/', 1)[-1]}:{f.lineno}"
            for f in reversed(traceback.extract_tb(cur.__traceback__)[-6:])
        )
        parts.append(f"{type(cur).__name__} at {where or 'unknown'}")
        cur = cur.__cause__ or cur.__context__
    return " | caused by ".join(parts)


class SafeFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        # Libraries log exceptions as arguments or exc_info; both lose their message here.
        if isinstance(record.args, tuple):
            args = tuple(describe(a) if isinstance(a, BaseException) else a for a in record.args)
            record = logging.makeLogRecord({**record.__dict__, "args": args})
        if isinstance(record.msg, BaseException):
            record = logging.makeLogRecord({**record.__dict__, "msg": describe(record.msg)})
        record.exc_text = None
        return super().format(record)

    def formatException(
        self,
        ei: tuple[type[BaseException], BaseException, TracebackType | None]
        | tuple[None, None, None],
    ) -> str:
        return describe(ei[1]) if ei[1] is not None else ""

    def formatStack(self, stack_info: str) -> str:
        return ""


def configure_logging() -> None:
    """One safe handler on the root logger; uvicorn's own handlers and access log are removed."""
    logging.raiseExceptions = False  # a broken log call would print its arguments
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(SafeFormatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(logging.INFO)
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access", "asyncio"):
        logger = logging.getLogger(name)
        logger.handlers[:] = []
        logger.propagate = True
    logging.getLogger("uvicorn.access").disabled = True
    for name in ("httpx", "httpcore"):  # they log request URLs, which contain search queries
        logging.getLogger(name).disabled = True

    def hook(kind: type[BaseException], exc: BaseException, tb: TracebackType | None) -> None:
        logging.getLogger("reviewer_zero").critical("Uncaught %s", describe(exc))

    # The default hooks print messages to stderr, past the formatter.
    sys.excepthook = hook
    threading.excepthook = lambda a: a.exc_value and hook(a.exc_type, a.exc_value, None)
    sys.unraisablehook = lambda a: a.exc_value and hook(a.exc_type, a.exc_value, None)


def loop_exception_handler(_loop: asyncio.AbstractEventLoop, context: dict[str, Any]) -> None:
    """asyncio's default puts repr(exception) into the log message itself."""
    exc = context.get("exception")
    what = describe(exc) if isinstance(exc, BaseException) else "no exception"
    logging.getLogger("reviewer_zero").error("Event loop error: %s", what)


def no_core_dumps() -> None:
    """A crash in native code must not write this process's memory, with uploads in it, to disk."""
    with suppress(ValueError, OSError):
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
