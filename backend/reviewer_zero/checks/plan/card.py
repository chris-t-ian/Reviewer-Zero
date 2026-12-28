"""The plan's result card and its Markdown version. Fixed code; only the plan texts come from a
model."""

from __future__ import annotations

from reviewer_zero.checks.plan.flow import CheckedPlan
from reviewer_zero.checks.plan.model import Plan, PlanCheck
from reviewer_zero.core.cards import NextStep, PlanEvidence, ResultCard, Status

NOT_ABOUT_NOVELTY = "This plan does not say whether the idea is new."
INJECTION = (
    "Your text contains wording that looks like instructions to a model. We treated it as part of "
    "the idea. Check that the result still fits."
)
_NEXT = NextStep(
    title="Check your test data before you run this",
    text="If your experiment compares members with non-members, first test whether text alone can "
    "tell them apart.",
)


def _status(checks: list[PlanCheck]) -> Status:
    found = {c.status for c in checks}
    return next((s for s in ("fail", "warning", "unsure") if s in found), "ok")


def _detail(checks: list[PlanCheck]) -> str:
    """The page shows how many checks passed above this text."""
    found = {
        "ok": "",
        "warning": "At least one automatic check has a remark, which is marked below. ",
        "fail": "At least one automatic check found a gap, which is marked below. ",
        "unsure": "One automatic check could not run, which is marked below. ",
    }[_status(checks)]
    return (
        f"{found}The checks look at the structure of the plan, so read it critically. "
        f"{NOT_ABOUT_NOVELTY}"
    )


def _line(text: str) -> str:
    return " ".join(text.split())


def sample_text(plan: Plan) -> str:
    if not plan.sample_size.n:
        return "not given"
    return f"{plan.sample_size.n:,} {_line(plan.sample_size.unit)}".strip()


def plan_markdown(plan: Plan, checks: list[PlanCheck]) -> str:
    groups = [
        f"- **{_line(g.name)}** ({'tested' if g.role == 'tested' else 'baseline'}): {_line(g.what)}"
        for g in plan.groups
    ]
    marks = {"ok": "OK", "warning": "Worth a look", "fail": "Gap", "unsure": "Not checked"}
    parts = [
        f"# {_line(plan.question)}",
        _line(plan.rationale),
        "## Setup",
        f"- **Data:** {_line(plan.data.name)}. {_line(plan.data.what)}\n"
        f"- **Metric:** {_line(plan.metric.name) or 'not given'} ({plan.metric.better} is better)\n"
        f"- **Seeds:** {plan.seeds or 'not given'}\n"
        f"- **Sample size:** {sample_text(plan)}",
        "## Groups",
        "\n".join(groups) or "None.",
        "## Expected outcome",
        _line(plan.expected_outcome),
        "## What would prove this wrong",
        _line(plan.falsified_if),
        "## What could mislead",
        "\n".join(f"- {_line(t)}" for t in plan.threats_to_validity) or "None named.",
        "## Automatic checks",
        "\n".join(f"- {marks[c.status]}: {c.name}. {_line(c.message)}" for c in checks),
        NOT_ABOUT_NOVELTY,
    ]
    return "\n\n".join(p for p in parts if p) + "\n"


def plan_card(done: CheckedPlan, warnings: list[str] | None = None) -> ResultCard:
    return ResultCard(
        check="plan",
        status=_status(done.checks),
        verdict=done.plan.question,
        detail=_detail(done.checks),
        numbers=[],
        evidence=[PlanEvidence(plan=done.plan, checks=done.checks)],
        warnings=warnings or [],
        next_step=_NEXT,
        copy_text=plan_markdown(done.plan, done.checks),
    )
