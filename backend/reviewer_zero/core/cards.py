"""The one result format shared by all checks. Verdicts and numbers are written by code."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

CheckName = Literal["split", "label", "plan", "novelty"]
Status = Literal["ok", "warning", "fail", "unsure"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Number(_Strict):
    label: str
    value: str  # formatted by code, exactly as shown
    note: str | None = None


class ShuffleEvidence(_Strict):
    """The real AUC next to the AUCs of the same texts with shuffled labels."""

    kind: Literal["shuffles"] = "shuffles"
    real: float
    as_high: int  # shuffled labellings with an AUC at least as high as the real one
    shuffled: list[float]


Evidence = Annotated[ShuffleEvidence, Field(discriminator="kind")]


class NextStep(_Strict):
    title: str
    text: str


class ResultCard(_Strict):
    check: CheckName
    status: Status
    verdict: str
    detail: str
    numbers: list[Number]
    evidence: list[Evidence] = []
    warnings: list[str] = []
    next_step: NextStep
    copy_text: str | None = None
