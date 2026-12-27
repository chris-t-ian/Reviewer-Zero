"""POST /api/plan: an idea, or a change to the plan the page sends back. Nothing is stored."""

from __future__ import annotations

import threading

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict

from reviewer_zero.api.gate import AlreadyRunning, Busy
from reviewer_zero.api.streaming import TicketedStream
from reviewer_zero.api.visitors import refuse_if_over
from reviewer_zero.checks.plan.card import INJECTION, plan_card
from reviewer_zero.checks.plan.flow import PlanCancelled, PlanRequest, make_plan
from reviewer_zero.checks.plan.model import Plan
from reviewer_zero.core.cards import ResultCard
from reviewer_zero.core.events import EventSink
from reviewer_zero.core.llm import DailyCapReached, LLMError, LLMUnavailable, RunBudget
from reviewer_zero.core.text import TextError, clean_input, looks_like_injection

router = APIRouter()


class PlanBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    idea: str
    change: str = ""
    previous: Plan | None = None


def explain(exc: Exception) -> str:
    if isinstance(exc, DailyCapReached):
        return (
            "The app has used up its budget for language models today. New plans are possible "
            "after midnight UTC. The split check and the feature labels still work."
        )
    if isinstance(exc, LLMUnavailable):
        return (
            "Planning is switched off right now: no provider is available that promises not to "
            "keep your idea. Please try again later."
        )
    if isinstance(exc, LLMError):
        return "The language model did not return a usable plan. Please try again."
    return "Planning stopped because of an error on our side. Please try again."


@router.post("/api/plan")
async def plan(body: PlanBody, request: Request) -> TicketedStream:
    state = request.app.state
    cfg = state.config.plan
    visitor = state.visitors.key(request)
    used = f"You have used your {cfg.per_day} plans for today."
    refuse_if_over(state.plan_window, visitor, used, daily=True)
    try:
        idea = clean_input(body.idea, cfg.max_idea_chars, "your idea")
        change = ""
        if body.previous or body.change:
            change = clean_input(body.change, cfg.max_change_chars, "the change", min_chars=3)
    except TextError as exc:
        raise HTTPException(422, str(exc)) from None
    try:
        ticket = state.plan_gate.enter(visitor)
        ticket.join_line()
    except AlreadyRunning:
        raise HTTPException(
            429, "Your last plan is still running or stopping. Try again in half a minute."
        ) from None
    except Busy:
        raise HTTPException(503, "Too many plans are waiting. Try again in a minute.") from None
    wanted = PlanRequest(idea=idea, change=change, previous=body.previous)
    warnings = [INJECTION] if looks_like_injection(f"{idea}\n{change}") else []

    def run(sink: EventSink, cancelled: threading.Event) -> ResultCard:
        state.plan_window.hit(visitor)  # leaving the queue costs nothing
        try:
            done = make_plan(wanted, state.llm, RunBudget(cfg.run_cap_usd), sink, cancelled)
        except PlanCancelled:
            raise
        except Exception:
            state.plan_window.give_back(visitor)
            raise
        state.count("plan")
        return plan_card(done, warnings)

    return TicketedStream(ticket, run, explain)
