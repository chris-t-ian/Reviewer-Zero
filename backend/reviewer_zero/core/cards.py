"""The one result format shared by all checks. Verdicts and numbers are written by code."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from reviewer_zero.checks.plan.model import Plan, PlanCheck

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


class TellingWord(_Strict):
    word: str
    members: int  # percent of member texts that contain it
    nonmembers: int


class WordEvidence(_Strict):
    """Words from the uploaded texts. Only for the visitor's browser: never log or store."""

    kind: Literal["words"] = "words"
    words: list[TellingWord]


class Snippet(_Strict):
    strength: int  # percent of the feature's maximum activation
    before: str
    token: str
    after: str
    hit: bool


class SnippetEvidence(_Strict):
    kind: Literal["snippets"] = "snippets"
    word: str
    snippets: list[Snippet]


class PlanEvidence(_Strict):
    """The structured plan. The page draws the diagram from it."""

    kind: Literal["plan"] = "plan"
    plan: Plan
    checks: list[PlanCheck]


class ComparedPoint(_Strict):
    name: str
    same: bool
    text: str


class PaperQuote(_Strict):
    section: str
    text: str


class ComparedPaper(_Strict):
    title: str
    year: int | None
    authors: str
    title_withheld: bool = False  # it reads like an instruction, so models must not get it
    url: str
    full_text: bool  # false: only the abstract was available
    points: list[ComparedPoint]  # empty if no quote could be verified
    open: str
    quotes: list[PaperQuote]  # each one found word for word in the paper


class PaperEvidence(_Strict):
    kind: Literal["papers"] = "papers"
    papers: list[ComparedPaper]


class QueryEvidence(_Strict):
    """The search queries, which the visitor can edit and run again."""

    kind: Literal["queries"] = "queries"
    queries: list[str]


Evidence = Annotated[
    ShuffleEvidence | WordEvidence | SnippetEvidence | PlanEvidence | PaperEvidence | QueryEvidence,
    Field(discriminator="kind"),
]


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
