"""The real app with a check that fails and quotes an uploaded text in every way it can."""

import asyncio
import threading

from reviewer_zero.api import split
from reviewer_zero.api.main import app

__all__ = ["app"]


def crash(members, nonmembers, pool, shuffles, sink, cancelled):
    sink.step_started("classifier", "Train a text classifier on your split")
    cancelled.wait(1)  # long enough for the visitor to leave
    error = ValueError(f"could not use {members[0]}")

    def fail():
        raise error

    thread = threading.Thread(target=fail)
    thread.start()
    thread.join()

    async def forgotten():
        raise error

    sink._loop.call_soon_threadsafe(lambda: asyncio.ensure_future(forgotten()))
    raise error


split.check_split = crash
