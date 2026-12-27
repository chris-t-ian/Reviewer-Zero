"""Idea in, checked plan out: design, check, repair once, check again."""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path

from reviewer_zero.checks.plan.checks import run_checks
from reviewer_zero.checks.plan.model import ClaimItem, ClaimReview, Plan, PlanCheck
from reviewer_zero.core.events import EventSink
from reviewer_zero.core.llm import DailyCapReached, LLMClient, LLMError, RunBudget
from reviewer_zero.core.text import data_block, new_boundary, quote_in

logger = logging.getLogger(__name__)
CLAIMS = "Claims within the setup"


class PlanCancelled(Exception):
    """The visitor went away before the next paid call."""


@dataclass(frozen=True)
class PlanRequest:
    idea: str = field(repr=False)
    change: str = field(default="", repr=False)
    previous: Plan | None = field(default=None, repr=False)


@dataclass(frozen=True)
class CheckedPlan:
    plan: Plan
    checks: list[PlanCheck]


@cache
def _prompt(name: str) -> str:
    return (Path(__file__).parent / "prompts" / f"{name}.md").read_text("utf-8")


def design(
    llm: LLMClient, budget: RunBudget, request: PlanRequest, findings: list[str] | None = None
) -> Plan:
    boundary = new_boundary()
    parts = [data_block(boundary, "idea", request.idea)]
    if request.previous:
        parts.append(data_block(boundary, "previous plan", request.previous.model_dump_json()))
    if findings:
        parts.append(data_block(boundary, "findings to fix", "\n".join(findings)))
    if request.change:
        parts.append(data_block(boundary, "change request", request.change))
    task = "Return the changed plan." if request.previous else "Return the experiment plan."
    user = "\n\n".join([*parts, task])
    return llm.structured("main", Plan, _prompt("designer"), user, budget, max_tokens=3500)


def review_claims(llm: LLMClient, budget: RunBudget, plan: Plan) -> list[PlanCheck]:
    """The one check a model does. Items that do not quote the plan word for word are dropped."""
    user = data_block(new_boundary(), "plan", plan.model_dump_json(indent=1))
    review = llm.structured("critic", ClaimReview, _prompt("critic"), user, budget, max_tokens=1500)
    texts = plan.texts()
    # The question, the criterion and the limits make no claims, except possibly about novelty.
    claiming = [texts[k] for k in ("rationale", "data", "groups", "expected outcome")]
    claiming += [plan.data.what, *(g.what for g in plan.groups)]

    def counts(item: ClaimItem) -> bool:
        where = list(texts.values()) if item.kind == "novelty" else claiming
        return (
            item.decision == "flag"
            and len(item.claim) >= 15
            and any(quote_in(item.claim, text) for text in where)
        )

    real = [i for i in review.items if counts(i)]
    if not real:
        return [PlanCheck(name=CLAIMS, status="ok", message="No claim goes beyond the setup.")]
    return [
        PlanCheck(name=CLAIMS, status="warning", message=f"“{i.claim}”: {i.problem}") for i in real
    ]


def _all_checks(llm: LLMClient, budget: RunBudget, plan: Plan) -> list[PlanCheck]:
    checks = run_checks(plan)
    try:
        return checks + review_claims(llm, budget, plan)
    except DailyCapReached:
        raise
    except LLMError as exc:  # the plan and the fixed checks are still worth showing
        logger.warning("claim review failed: %s", type(exc).__name__)
        return [*checks, PlanCheck(name=CLAIMS, status="warning", message="Could not be checked.")]


def make_plan(
    request: PlanRequest,
    llm: LLMClient,
    budget: RunBudget,
    sink: EventSink,
    cancelled: threading.Event,
) -> CheckedPlan:
    def step(step_id: str, name: str) -> None:
        if cancelled.is_set():
            raise PlanCancelled
        sink.step_started(step_id, name)

    step("design", "Design the experiment")
    plan = design(llm, budget, request)
    step("checks", "Check the plan")
    checks = _all_checks(llm, budget, plan)
    findings = [f"{c.name}: {c.message}" for c in checks if c.status != "ok"]
    if findings:
        step("repair", "Repair what the checks found")
        repair = PlanRequest(idea=request.idea, change=request.change, previous=plan)
        try:
            better = design(llm, budget, repair, findings)
            better_checks = _all_checks(llm, budget, better)
        except DailyCapReached:
            raise
        except LLMError as exc:
            logger.warning("repair failed: %s", type(exc).__name__)
        else:
            if _badness(better_checks) <= _badness(checks):
                plan, checks = better, better_checks
    sink.step_finished("checks")
    return CheckedPlan(plan, checks)


def _badness(checks: list[PlanCheck]) -> tuple[int, int]:
    return (sum(c.status == "fail" for c in checks), sum(c.status == "warning" for c in checks))
