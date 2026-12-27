"""POST /api/route picks a check for the start page, POST /api/chat explains a result.
Neither stores anything: the page sends the conversation along."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from reviewer_zero.agent.chat import Answer, Facts, Message, Route, reply, route
from reviewer_zero.api.visitors import refuse_if_over
from reviewer_zero.core.llm import DailyCapReached, LLMError, RunBudget
from reviewer_zero.core.text import TextError, clean_input

router = APIRouter()


class RouteBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str


class ChatBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    about: Facts
    messages: Annotated[list[Message], Field(min_length=1, max_length=12)]


async def _ask[T](request: Request, call: Callable[[RunBudget], T]) -> T:
    """One small model call within the visitor's daily number of messages."""
    state = request.app.state
    cfg = state.config.chat
    visitor = state.visitors.key(request)
    used = f"You have used your {cfg.per_day} messages for today."
    refuse_if_over(state.chat_window, visitor, used, daily=True)
    state.chat_window.hit(visitor)
    try:
        return await asyncio.to_thread(call, RunBudget(cfg.run_cap_usd))
    except DailyCapReached:
        raise HTTPException(
            503, "The app has used up its budget for language models today. Try again tomorrow."
        ) from None
    except LLMError:
        raise HTTPException(503, "The language model did not answer. Please try again.") from None


@router.post("/api/route")
async def pick(body: RouteBody, request: Request) -> Route:
    state = request.app.state
    try:
        text = clean_input(body.text, state.config.novelty.max_idea_chars, "what you want", 3)
    except TextError as exc:
        raise HTTPException(422, str(exc)) from None
    return await _ask(request, lambda budget: route(state.llm, budget, text))


@router.post("/api/chat")
async def chat(body: ChatBody, request: Request) -> Answer:
    state = request.app.state
    if body.messages[-1].role != "visitor":
        raise HTTPException(422, "The last message has to be a question.")
    if body.about.check == "label" and body.about.feature not in state.labels:
        raise HTTPException(404, "This feature has no checked label.")
    return await _ask(
        request, lambda budget: reply(state.llm, budget, body.about, body.messages, state.labels)
    )
