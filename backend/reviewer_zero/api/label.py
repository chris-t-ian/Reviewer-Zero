"""Label lookup. The search runs in the browser, so what a visitor types is never sent."""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, Response

from reviewer_zero.api.visitors import refuse_if_over
from reviewer_zero.checks.label.lookup import label_card, label_index
from reviewer_zero.core.cards import ResultCard

router = APIRouter()


@router.get("/api/labels")
def labels(request: Request, response: Response) -> list[dict]:
    response.headers["Cache-Control"] = "public, max-age=3600"
    return label_index(request.app.state.labels)


@router.get("/api/labels/{feature}")
async def label(
    feature: int, request: Request, tasks: BackgroundTasks, auto: bool = False
) -> ResultCard:
    state = request.app.state
    visitor = state.visitors.key(request)
    refuse_if_over(state.label_window, visitor, "You are looking up labels very quickly.")
    state.label_window.hit(visitor)
    if (record := state.labels.get(feature)) is None:
        raise HTTPException(404, "There is no finished check for this feature.")
    if not auto:  # the page opens with one label, which nobody asked for
        tasks.add_task(state.count, "label")
    return label_card(record)
