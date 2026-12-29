"""The one agent on top of the fixed checks: it picks a check and explains results. It cannot run
checks, change verdicts or see split texts."""

from __future__ import annotations

import re
from functools import cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from reviewer_zero.checks.label.lookup import label_card
from reviewer_zero.checks.plan.checks import run_checks
from reviewer_zero.checks.plan.model import Plan
from reviewer_zero.core.cards import CheckName, ComparedPaper, Status
from reviewer_zero.core.llm import LLMClient, LLMError, RunBudget
from reviewer_zero.core.text import WITHHELD_TITLE, addresses_a_model, data_block, new_boundary


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class SplitFacts(_Strict):
    """Numbers only. There is no field that could carry a text or a telling word."""

    check: Literal["split"]
    status: Literal["ok", "warning", "fail"]
    auc: str = Field(pattern=r"^[01]\.\d\d$")
    p: str = Field(pattern=r"^(≤ )?[01]\.\d{1,4}$")
    members: int = Field(ge=0, le=10_000_000)
    nonmembers: int = Field(ge=0, le=10_000_000)


class LabelFacts(_Strict):
    check: Literal["label"]
    feature: int


class PlanFacts(_Strict):
    check: Literal["plan"]
    plan: Plan


class NoveltyFacts(_Strict):
    check: Literal["novelty"]
    status: Status
    idea: str = Field(max_length=2000)
    papers: list[ComparedPaper] = Field(max_length=3)


Facts = Annotated[SplitFacts | LabelFacts | PlanFacts | NoveltyFacts, Field(discriminator="check")]


class Message(_Strict):
    role: Literal["visitor", "assistant"]
    text: Annotated[str, StringConstraints(min_length=1, max_length=1500)]


class Answer(_Strict):
    answer: str = Field(max_length=1500)
    next: Literal["none", "novelty", "plan", "split", "label"]


class Route(_Strict):
    check: CheckName
    word: str = Field(max_length=60)


@cache
def _prompt(name: str) -> str:
    return (Path(__file__).parent / "prompts" / f"{name}.md").read_text("utf-8")


def route(llm: LLMClient, budget: RunBudget, text: str) -> Route:
    user = data_block(new_boundary(), "request", text)
    return llm.structured("main", Route, _prompt("route"), user, budget, max_tokens=150)


_VERDICT = {
    "ok": "passed",
    "warning": "passed with a small, significant shift",
    "fail": "clear shift found",
}


def describe(facts: Facts, labels: dict[int, dict]) -> str:
    """What the model gets to know about a result. Raises KeyError for an unknown feature."""
    if isinstance(facts, SplitFacts):
        return (
            f"Check: split. Result: {_VERDICT[facts.status]}. AUC {facts.auc}, p {facts.p}, "
            f"{facts.members} members and {facts.nonmembers} non-members compared."
        )
    if isinstance(facts, LabelFacts):
        record = labels[facts.feature]
        card = label_card(record)
        return "\n".join(
            [f"Check: label. Label: {record['l']}", card.verdict, card.detail, *card.warnings]
        )
    if isinstance(facts, PlanFacts):
        checks = "\n".join(f"{c.name}: {c.status}. {c.message}" for c in run_checks(facts.plan))
        return f"Check: plan. {facts.plan.model_dump_json()}\nAutomatic checks:\n{checks}"
    verdict = {"fail": "already done", "warning": "partly done", "ok": "nothing found",
               "unsure": "not sure"}[facts.status]  # fmt: skip
    papers = "\n".join(
        p.model_copy(
            update={"title": WITHHELD_TITLE} if addresses_a_model(p.title) else {}
        ).model_dump_json(exclude={"url", "authors", "title_withheld"})
        for p in facts.papers
    )
    return f"Check: novelty. Result: {verdict}.\nIdea: {facts.idea}\nClosest papers:\n{papers}"


def reply(
    llm: LLMClient,
    budget: RunBudget,
    facts: Facts,
    messages: list[Message],
    labels: dict[int, dict],
) -> Answer:
    boundary = new_boundary()
    talk = "\n".join(f"{m.role}: {m.text}" for m in messages[:-1])
    parts = [data_block(boundary, "result", describe(facts, labels))]
    if talk:
        parts.append(data_block(boundary, "conversation so far", talk))
    parts.append(data_block(boundary, "question", messages[-1].text))
    answer = llm.structured(
        "main", Answer, _prompt("chat"), "\n\n".join(parts), budget, max_tokens=600
    )
    answer.answer = re.sub(r"\s*\bnext:\s*\w+\.?\s*$", "", answer.answer, flags=re.I)
    if not answer.answer:
        raise LLMError("empty answer")
    if answer.next == facts.check:
        answer.next = "none"
    return answer
