"""The only way to a language model: budget first, zero-retention providers only, nothing logged.

`zdr: true` alone is not enough. On self-serve accounts OpenRouter still routes such requests to
"safety retention" endpoints, which may keep flagged prompts. Every request therefore names its
providers, and `RetentionGuard` checks these names against OpenRouter's public endpoint list.
"""

from __future__ import annotations

import json
import logging
import math
import os
import threading
import time
from collections.abc import Callable
from typing import Any, Literal

import httpx
from pydantic import BaseModel, ValidationError

from reviewer_zero.core.config import LLMConfig, ModelConfig
from reviewer_zero.core.store import Store

logger = logging.getLogger(__name__)

Role = Literal["main", "judge", "critic"]
MAX_ATTEMPTS = 3  # connection errors, rate limits, server errors
MAX_ANSWERS = 3
RETRY_STATUS = {408, 429, 500, 502, 503, 504, 524, 529}


class LLMError(Exception):
    """A model call failed. The message never contains a prompt or an answer."""


class LLMUnavailable(LLMError):
    """No key, or no provider that passes the retention check."""


class DailyCapReached(LLMError):
    """The app has used up its budget for today."""


class RunCapReached(LLMError):
    """This run would cost more than one run may cost."""


class RunBudget:
    """What one run may spend at most, counting the worst case of every call."""

    def __init__(self, cap_usd: float) -> None:
        self.cap = _micro(cap_usd)
        self.spent = 0
        self.calls = 0
        self._lock = threading.Lock()

    def reserve(self, micro: int) -> None:
        with self._lock:
            if self.spent + micro > self.cap:
                raise RunCapReached
            self.spent += micro

    def settle(self, reserved: int, actual: int) -> None:
        with self._lock:
            self.spent += actual - reserved
            self.calls += 1

    @property
    def usd(self) -> float:
        return self.spent / 1e6


def _micro(usd: float) -> int:
    return math.ceil(usd * 1e6)


class RetentionGuard:
    """Which configured providers really offer a model without any retention."""

    MAX_AGE_S = 24 * 3600
    MAX_STALE_S = 48 * 3600  # how long the last good list is trusted if a refresh fails
    RETRY_S = 60

    def __init__(
        self, url: str, client: httpx.Client, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._url, self._client, self._clock = url, client, clock
        self._endpoints: list[dict[str, Any]] = []
        self._loaded = self._tried = -math.inf
        self._lock = threading.Lock()

    def providers(self, model: ModelConfig) -> list[str]:
        with self._lock:
            now = self._clock()
            if now - self._loaded > self.MAX_AGE_S and now - self._tried > self.RETRY_S:
                self._tried = now
                try:
                    reply = self._client.get(self._url, timeout=30)
                    reply.raise_for_status()
                    data = reply.json()["data"]
                    self._endpoints = [e for e in data if isinstance(e, dict)]
                    self._loaded = now
                except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
                    logger.error("retention list not loaded: %s", type(exc).__name__)
            if now - self._loaded > self.MAX_STALE_S:
                return []
            return [p for p in model.providers if self._clean(model.id, p)]

    def _clean(self, model_id: str, provider: str) -> bool:
        flags = [
            e.get("safety_retention")
            for e in self._endpoints
            if str(e.get("name")).rsplit("| ", 1)[-1] == model_id
            and str(e.get("tag")).split("/", 1)[0] == provider
        ]
        # A missing flag counts as unsafe: the field may be renamed one day.
        return bool(flags) and all(flag is False for flag in flags)


class LLMClient:
    def __init__(
        self,
        config: LLMConfig,
        store: Store,
        *,
        key: str | None = None,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._config, self._store, self._sleep = config, store, sleep
        self._key = key if key is not None else os.environ.get("OPENROUTER_API_KEY", "")
        self._http = httpx.Client(timeout=config.timeout_s, transport=transport)
        self.guard = RetentionGuard(f"{config.base_url}/endpoints/zdr", self._http)

    def available(self, *roles: Role) -> bool:
        return bool(self._key) and all(
            self.guard.providers(self._config.models[role]) for role in roles
        )

    def structured[T: BaseModel](
        self,
        role: Role,
        schema: type[T],
        system: str,
        user: str,
        budget: RunBudget,
        max_tokens: int = 4000,
    ) -> T:
        """One validated answer. An invalid one is sent back with the failing fields named, and a
        broken-off one is asked for again. Three tries in total."""
        first = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        messages = first
        for _ in range(MAX_ANSWERS):
            arguments = self._call(role, schema, messages, budget, max_tokens)
            try:
                return schema.model_validate_json(arguments)
            except ValidationError as exc:
                for repair in (_unwrapped, _without_extras):
                    if fixed := repair(arguments, exc):
                        arguments = json.dumps(fixed)
                        try:
                            return schema.model_validate(fixed)
                        except ValidationError as inner:
                            exc = inner
                problem = _problems(exc)
                broken = exc.errors()[0]["type"] == "json_invalid"
            messages = first
            if not broken:
                messages = [
                    *first,
                    {"role": "assistant", "content": arguments or "(no answer)"},
                    {
                        "role": "user",
                        "content": "This answer does not fit the required format. Answer again "
                        f"in full and fix exactly this: {problem}",
                    },
                ]
        raise LLMError(f"{role}: no valid {schema.__name__}")

    def _call(
        self,
        role: Role,
        schema: type[BaseModel],
        messages: list[dict[str, str]],
        budget: RunBudget,
        max_tokens: int,
    ) -> str:
        model = self._config.models[role]
        if not self._key:
            raise LLMUnavailable("no key")
        providers = self.guard.providers(model)
        if not providers:
            raise LLMUnavailable(f"{role}: no zero-retention provider")
        tool = {
            "name": "answer",
            "description": "Return the answer in this format.",
            "parameters": schema.model_json_schema(),
        }
        body: dict[str, Any] = {
            "model": model.id,
            "messages": messages,
            "max_tokens": max_tokens,
            "tools": [{"type": "function", "function": tool}],
            "tool_choice": {"type": "function", "function": {"name": "answer"}},
            "reasoning": {"enabled": False},
            "usage": {"include": True},
            "provider": {
                "only": providers,
                "order": providers,
                "zdr": True,
                "data_collection": "deny",
            },
        }
        if model.temperature is not None:
            body["temperature"] = model.temperature
        # Upper bound: English has about 4 bytes per token, other scripts at least 2.5.
        tokens_in = len(json.dumps([messages, tool], ensure_ascii=False).encode()) / 2.5
        worst = _micro((tokens_in * model.usd_per_1m_in + max_tokens * model.usd_per_1m_out) / 1e6)
        failure = "unknown"
        for attempt in range(MAX_ATTEMPTS):
            if attempt:
                self._sleep(2.0**attempt)
            budget.reserve(worst)
            day = self._store.reserve(worst, _micro(self._config.daily_cap_usd))
            if day is None:
                budget.settle(worst, 0)
                raise DailyCapReached
            cost = worst  # stays if the answer is lost: the provider may still bill it
            try:
                reply = self._http.post(
                    f"{self._config.base_url}/chat/completions",
                    json=body,
                    headers={"Authorization": f"Bearer {self._key}"},
                )
                if reply.status_code != 200:
                    cost = 0
                    failure = f"HTTP {reply.status_code}"
                    if reply.status_code in RETRY_STATUS:
                        continue
                    raise LLMError(f"{role}: {failure}")
                data = reply.json()
                usage = data.get("usage") or {}
                if isinstance(usage.get("cost"), int | float):
                    cost = max(0, _micro(usage["cost"]))
                if "error" in data or not data.get("choices"):
                    failure = "error in answer"
                    continue
                calls = data["choices"][0]["message"].get("tool_calls") or []
                return calls[0]["function"]["arguments"] if calls else ""
            except httpx.TransportError as exc:
                failure = type(exc).__name__
            except (ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
                failure = type(exc).__name__
            finally:
                budget.settle(worst, cost)
                self._store.settle(day, worst, cost)
        raise LLMError(f"{role}: {failure}")

    def close(self) -> None:
        self._http.close()


def _unwrapped(arguments: str, exc: ValidationError) -> dict[str, Any] | None:
    """Some providers send a nested object as a string of JSON. None if that is not the problem."""
    wrong = {
        e["loc"][0] for e in exc.errors() if e["type"] in {"model_type", "list_type"} and e["loc"]
    }
    if not wrong:
        return None
    try:
        answer = json.loads(arguments)
        inner = {k: json.loads(answer[k]) for k in wrong if isinstance(answer.get(k), str)}
    except (ValueError, AttributeError):
        return None
    return answer | inner


def _without_extras(arguments: str, exc: ValidationError) -> dict[str, Any] | None:
    """Models repeat a complete answer with the same surplus field when asked again, so drop it.
    None if anything else is wrong too."""
    errors = exc.errors(include_input=False, include_url=False, include_context=False)
    if any(e["type"] != "extra_forbidden" for e in errors):
        return None
    answer = json.loads(arguments)
    for error in errors:
        *path, last = error["loc"]
        place = answer
        for key in path:
            place = place[key]
        del place[last]
    return answer


def _problems(exc: ValidationError) -> str:
    """Failing fields and rules, without the values."""
    parts = []
    for error in exc.errors(include_input=False, include_url=False, include_context=False)[:4]:
        field = ".".join(str(x) for x in error["loc"]) or "answer"
        parts.append(f"{field}: {error['msg'][:150]}")
    return "; ".join(parts)
