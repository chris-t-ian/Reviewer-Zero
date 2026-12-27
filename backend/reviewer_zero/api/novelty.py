"""POST /api/novelty: an idea, optionally with search queries edited by the visitor."""

from __future__ import annotations

import threading

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from reviewer_zero.api.gate import AlreadyRunning, Busy
from reviewer_zero.api.streaming import TicketedStream
from reviewer_zero.api.visitors import refuse_if_over
from reviewer_zero.checks.novelty.card import novelty_card
from reviewer_zero.checks.novelty.flow import (
    NoveltyCancelled,
    NoveltyRequest,
    SearchDown,
    check_novelty,
)
from reviewer_zero.checks.plan.card import INJECTION
from reviewer_zero.core.cards import ResultCard
from reviewer_zero.core.events import EventSink
from reviewer_zero.core.llm import DailyCapReached, LLMError, LLMUnavailable, RunBudget
from reviewer_zero.core.text import TextError, clean_input, looks_like_injection

router = APIRouter()
MAX_QUERIES = 8


class NoveltyBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    idea: str
    queries: list[str] = Field(default=[], max_length=MAX_QUERIES)


def explain(exc: Exception) -> str:
    if isinstance(exc, DailyCapReached):
        return (
            "The app has used up its budget for language models today. New searches are possible "
            "after midnight UTC. The split check and the feature labels still work."
        )
    if isinstance(exc, LLMUnavailable):
        return (
            "This check is switched off right now: no provider is available that promises not to "
            "keep your idea. Please try again later."
        )
    if isinstance(exc, SearchDown):
        return "arXiv and OpenAlex do not answer right now. Please try again in a few minutes."
    if isinstance(exc, LLMError):
        return "The language model did not return a usable answer. Please try again."
    return "The search stopped because of an error on our side. Please try again."


@router.post("/api/novelty")
async def novelty(body: NoveltyBody, request: Request) -> TicketedStream:
    state = request.app.state
    cfg = state.config.novelty
    visitor = state.visitors.key(request)
    used = f"You have used your {cfg.per_day} searches for today."
    refuse_if_over(state.novelty_window, visitor, used, daily=True)
    try:
        idea = clean_input(body.idea, cfg.max_idea_chars, "your idea")
        queries = [clean_input(q, 200, "every query", min_chars=3) for q in body.queries if q]
    except TextError as exc:
        raise HTTPException(422, str(exc)) from None
    try:
        ticket = state.novelty_gate.enter(visitor)
        ticket.join_line()
    except AlreadyRunning:
        raise HTTPException(
            429, "Your last search is still running or stopping. Try again in half a minute."
        ) from None
    except Busy:
        raise HTTPException(503, "Too many searches are waiting. Try again in a minute.") from None
    wanted = NoveltyRequest(idea=idea, queries=tuple(dict.fromkeys(queries)))
    warnings = [INJECTION] if looks_like_injection(idea) else []

    def run(sink: EventSink, cancelled: threading.Event) -> ResultCard:
        state.novelty_window.hit(visitor)  # leaving the queue costs nothing
        budget = RunBudget(cfg.run_cap_usd)
        try:
            result = check_novelty(wanted, state.llm, budget, state.library, sink, cancelled)
        except NoveltyCancelled:
            raise
        except Exception:
            state.novelty_window.give_back(visitor)
            raise
        state.count("novelty")
        return novelty_card(result, warnings)

    return TicketedStream(ticket, run, explain)
