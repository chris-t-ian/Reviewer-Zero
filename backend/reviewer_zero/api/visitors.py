"""Visitor limits without login. A visitor is a salted hash of the IP address; the salt changes
every day and lives in memory only, so hashes cannot be linked across days or restarts."""

from __future__ import annotations

import hashlib
import ipaddress
import math
import os
import secrets
import threading
import time
from collections import deque
from collections.abc import Callable

from fastapi import HTTPException
from starlette.requests import Request

from reviewer_zero.core.store import today


def _network(ip: str) -> str:
    """One household usually has a whole IPv6 /64, so that counts as one visitor."""
    try:
        address = ipaddress.ip_address(ip.strip())
    except ValueError:
        return ip
    if address.version == 6 and not address.ipv4_mapped:
        return str(ipaddress.ip_network((address, 64), strict=False))
    return str(getattr(address, "ipv4_mapped", None) or address)


class Visitors:
    def __init__(self) -> None:
        self._day, self._salt = "", b""
        self._lock = threading.Lock()

    def key(self, request: Request) -> str:
        # Railway's proxy sets X-Real-IP itself. Anywhere else the header could be forged.
        ip = request.headers.get("x-real-ip") if os.environ.get("RAILWAY_ENVIRONMENT_ID") else None
        ip = ip or (request.client.host if request.client else "unknown")
        ip = _network(ip)
        with self._lock:
            if (day := today()) != self._day:
                self._day, self._salt = day, secrets.token_bytes(32)
            return hashlib.blake2b(ip.encode(), key=self._salt, digest_size=16).hexdigest()


class SlidingWindow:
    """At most `limit` hits per visitor in `window_s` seconds."""

    def __init__(
        self, limit: int, window_s: float, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._limit, self._window, self._clock = limit, window_s, clock
        self._hits: dict[str, deque[float]] = {}
        self._returned: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def retry_after(self, key: str) -> int:
        """0 if the visitor may go on, else the seconds to wait."""
        with self._lock:
            now = self._clock()
            for k in [k for k, h in self._hits.items() if not h or now - h[-1] >= self._window]:
                del self._hits[k]
            hits = self._hits.get(key, deque())
            while hits and now - hits[0] >= self._window:
                hits.popleft()
            return math.ceil(self._window - (now - hits[0])) if len(hits) >= self._limit else 0

    def hit(self, key: str) -> None:
        with self._lock:
            self._hits.setdefault(key, deque()).append(self._clock())

    def give_back(self, key: str) -> None:
        """A failed run does not count. At most `limit` times per window, because failed runs cost
        money too, and a visitor may cause them on purpose. Called from worker threads."""
        with self._lock:
            now = self._clock()
            for k in [k for k, r in self._returned.items() if now - r[-1] >= self._window]:
                del self._returned[k]
            returned = self._returned.setdefault(key, deque())
            while returned and now - returned[0] >= self._window:
                returned.popleft()
            if len(returned) < self._limit and (hits := self._hits.get(key)):
                hits.pop()
                returned.append(now)
            if not returned:
                del self._returned[key]


def refuse_if_over(
    window: SlidingWindow, visitor: str, message: str, *, daily: bool = False
) -> None:
    """429 with a waiting time in words if the visitor has used up this window."""
    if daily and window.retry_after(visitor):  # visitor keys change at midnight UTC
        raise HTTPException(429, f"{message} You can go on after midnight UTC.")
    if wait_s := window.retry_after(visitor):
        wait = f"{wait_s} seconds" if wait_s < 90 else f"about {round(wait_s / 60)} minutes"
        raise HTTPException(
            429, f"{message} Try again in {wait}.", headers={"Retry-After": str(wait_s)}
        )
