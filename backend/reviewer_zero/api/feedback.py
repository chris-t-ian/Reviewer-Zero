"""“Was this useful?”: one answer per click, then one optional comment."""

from __future__ import annotations

import asyncio
from typing import Annotated

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, StringConstraints

from reviewer_zero.api.visitors import refuse_if_over
from reviewer_zero.core.cards import CheckName
from reviewer_zero.core.config import get_config

router = APIRouter()


class Answer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    check: CheckName
    useful: bool


class Comment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # Not in the URL: the host logs URLs with IP addresses, which would link it to a visitor.
    id: Annotated[str, StringConstraints(max_length=64)]
    comment: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True,
            min_length=1,
            max_length=get_config().feedback.max_comment_chars,
        ),
    ]


@router.post("/api/feedback")
async def answer(body: Answer, request: Request) -> dict[str, str]:
    state = request.app.state
    visitor = state.visitors.key(request)
    refuse_if_over(state.feedback_window, visitor, "Thank you, that is a lot of feedback.")
    state.feedback_window.hit(visitor)
    key = await asyncio.to_thread(state.store.add_feedback, body.check, body.useful)
    return {"id": key}


@router.post("/api/feedback/comment")
async def comment(body: Comment, request: Request) -> dict[str, bool]:
    store = request.app.state.store
    if not await asyncio.to_thread(store.add_comment, body.id, body.comment):
        raise HTTPException(409, "This comment could not be added. It may already be saved.")
    return {"ok": True}
