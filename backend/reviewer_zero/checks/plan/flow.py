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
from reviewer_zero.core.llm import LLMClient, LLMError, RunBudget
from reviewer_zero.core.text import data_block, new_boundary, quote_in

logger = logging.getLogger(__name__)
CLAIMS = "Claims within the setup"
NOT_CHECKED = "Could not be checked."
REFUSED = "Not applied:"
CHANGE_TASK = (
    "Return the changed plan. Do not apply a part of the request that a rule forbids. Name every "
    "part that you did not apply in the rationale with "
    '"Not applied: <what>, because <rule or limit>."'
)
REPAIR_TASK = (
    "Repair the draft and return the complete plan. The rules and the findings come first, then "
    "the change request. Drop a requested change only if a rule forbids it or it is itself the "
    "cause of a finding. A finding about something else is no reason to drop it. Restore only the "
    "dropped part from the plan before the request and name it in the rationale with "
    '"Not applied: <what>, because <rule or limit>."'
)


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
    llm: LLMClient,
    budget: RunBudget,
    request: PlanRequest,
    draft: Plan | None = None,
    findings: list[str] | None = None,
) -> Plan:
    """With a draft and its findings this is the repair round."""
    boundary = new_boundary()
    parts = [data_block(boundary, "idea", request.idea)]
    if request.previous:
        label = "plan before the change request" if draft else "previous plan"
        parts.append(data_block(boundary, label, request.previous.model_dump_json()))
    if draft:
        label = "draft after the change request" if request.previous else "previous plan"
        parts.append(data_block(boundary, label, draft.model_dump_json()))
    if findings:
        parts.append(data_block(boundary, "findings to fix", "\n".join(findings)))
    if request.change:
        parts.append(data_block(boundary, "change request", request.change))
    task = (
        "Return the changed plan." if request.previous or draft else "Return the experiment plan."
    )
    if request.change:
        task = REPAIR_TASK if draft else CHANGE_TASK
    elif draft and REFUSED in draft.rationale:
        task += f' Keep every "{REFUSED}" sentence at the end of the rationale word for word.'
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
    if real:
        message = " ".join(f"“{i.claim}”: {i.problem}" for i in real)
        return [PlanCheck(name=CLAIMS, status="warning", message=message)]
    if any(i.kind == "novelty" and i.decision == "flag" for i in review.items):
        message = "There may be a claim about novelty, but its wording could not be located."
        return [PlanCheck(name=CLAIMS, status="warning", message=message)]
    message = "A language model found no claim that goes beyond the setup."
    return [PlanCheck(name=CLAIMS, status="ok", message=message)]


def _all_checks(llm: LLMClient, budget: RunBudget, plan: Plan) -> list[PlanCheck]:
    checks = run_checks(plan)
    try:
        return checks + review_claims(llm, budget, plan)
    except LLMError as exc:  # the plan and the fixed checks are still worth showing
        logger.warning("claim review failed: %s", type(exc).__name__)
        return [*checks, PlanCheck(name=CLAIMS, status="unsure", message=NOT_CHECKED)]


def _repair_request(request: PlanRequest, findings: list[str]) -> PlanRequest:
    """Findings that the plan already had are not caused by the request. The draft has dealt with
    the request, so the model only fixes them and has no reason to take the change back."""
    if request.previous and set(findings) <= set(_findings(run_checks(request.previous))):
        return PlanRequest(idea=request.idea)
    return request


def _findings(checks: list[PlanCheck]) -> list[str]:
    return [f"{c.name}: {c.message}" for c in checks if c.status in ("warning", "fail")]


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
    if findings := _findings(checks):
        step("repair", "Repair what the checks found")
        try:
            better = design(llm, budget, _repair_request(request, findings), plan, findings)
            step("checks", "Check the plan again")
            better_checks = _all_checks(llm, budget, better)
        except LLMError as exc:  # also at the daily cap: the first plan is paid for
            logger.warning("repair failed: %s", type(exc).__name__)
        else:
            # A repair that loses what was refused would skip that request silently.
            silent = REFUSED in plan.rationale and REFUSED not in better.rationale
            if not silent and _badness(better_checks) < _badness(checks):
                plan, checks = better, better_checks
    sink.step_finished("checks")
    return CheckedPlan(plan, checks)


def _badness(checks: list[PlanCheck]) -> tuple[int, int]:
    """A check that could not run counts like a remark, so that skipping it never looks better."""
    fails = sum(c.status == "fail" for c in checks)
    return (fails, sum(c.status in ("warning", "unsure") for c in checks))
