"""Automatic checks of a plan. Fixed code, no model; they read the structured fields.

Thresholds come from the old planner's critic (docs/critic-checks.md there): 5 seeds, and at least
10 expected false positives at the false positive rate a claim rests on.
"""

from __future__ import annotations

import math
import re

from reviewer_zero.checks.plan.model import Plan, PlanCheck

GOOD_SEEDS, MIN_SEEDS = 5, 3
GOOD_SAMPLE, MIN_SAMPLE = 100, 30
MIN_FALSE_POSITIVES = 10

# Statements about novelty, in any field. The plan has no literature search behind it.
_NOVELTY = re.compile(
    r"\b(?:novel(?:ty)?|first\s+to\b|(?:the|a|our)\s+first\s+(?:\w+\s+){0,3}?"
    r"(?:study|work|paper|attack|method|analysis|evaluation|demonstration|evidence|attempt)"
    r"|for\s+the\s+first\s+time|never\s+(?:been|before)|(?:un|under)(?:explored|studied)"
    r"|unprecedented|no\s*(?:-\s*)?(?:one|body)\s+has|not\s+(?:yet\s+)?been\s+(?:\w+\s+)?"
    r"(?:studied|tested|explored|examined|investigated|evaluated|measured|shown|done)"
    r"|no\s+(?:prior|previous|existing|published|earlier)\s+(?:\w+\s+){0,2}?"
    r"(?:work|works|study|studies|paper|papers|research|evaluation|literature)"
    r"|(?:remains|is|are)\s+(?:still\s+)?(?:an?\s+)?(?:open\s+(?:question|problem|gap)|unknown"
    r"|unclear|untested)|(?:research|literature)\s+gap|gap\s+in\s+(?:the\s+)?(?:literature|"
    r"research)|little\s+(?:is\s+known|work|research)|state[- ]of[- ]the[- ]art)\b",
    re.I,
)
_AS_FACT = re.compile(
    r"\b(?:shows?|demonstrates?|proves?|confirms?|establishes|guarantees?|reveals?)\b"
    r"|\bwill\s+(?:show|demonstrate|prove|confirm|reveal|outperform|beat|exceed|succeed|fail)\b",
    re.I,
)
_HEDGE = re.compile(r"\b(?:expect|if|may|might|could|should|likely|hypothes\w+|predict)\b", re.I)
_SEEDS_IN_TEXT = re.compile(
    r"\b(\d+|one|two|three|four|five|six|seven|eight|nine|ten)\s+(?:\w+\s+){0,2}?seeds?\b"
    r"(?!\s+(?:standard|std|SD|deviation))",  # "one seed standard deviation" is a margin
    re.I,
)
_WORDS = ["one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"]
_NUMBER = {word: i for i, word in enumerate(_WORDS, 1)}
_FPR = r"(?:FPR|false[- ]positive[- ]rate)"
_RATE = r"(\d+(?:\.\d+)?(?:e-?\d+|\s*[x×]\s*10\^?-\d+)?)\s*(%?)"
_FPR_VALUE = re.compile(rf"{_RATE}\s*{_FPR}|{_FPR}\s*(?:of|=|at|<=?|≤|:)?\s*{_RATE}", re.I)
_MARGIN = re.compile(
    r"\d|standard\s+(?:deviation|error)|confidence\s+interval|\bmargin\b|\bchance\b|\bequal\b", re.I
)
_STOP = {"the", "and", "for", "with", "from", "rate", "score", "mean", "attack", "model", "based",
         "baseline", "group", "without", "true", "false", "positive", "data", "test"}  # fmt: skip


def _check(name: str, status: str, message: str) -> PlanCheck:
    return PlanCheck(name=name, status=status, message=message)


def _key(text: str) -> str:
    return re.sub(r"\W+", " ", text).strip().casefold()


def _mentions(text: str, name: str) -> bool:
    """The text names this thing: all of it, or one telling word or number of its name."""
    words = set(_key(text).split())
    parts = [w for w in _key(name).split() if w not in _STOP and (len(w) > 2 or w.isdigit())]
    parts = parts or _key(name).split()
    return any(w in words or any(x.startswith(w[:6]) for x in words if len(w) > 6) for w in parts)


def check_baseline(plan: Plan) -> PlanCheck:
    name = "Baseline"
    tested = {_key(g.name) for g in plan.tested}
    real = [g for g in plan.baselines if g.name and g.what and _key(g.name) not in tested]
    if not tested:
        return _check(name, "fail", "The plan does not say which condition is being tested.")
    if not real:
        return _check(name, "fail", "There is no baseline to compare the result with.")
    names = ", ".join(g.name for g in real)
    return _check(name, "ok", f"The result is compared with: {names}.")


def check_metric(plan: Plan) -> PlanCheck:
    if not _key(plan.metric.name):
        return _check("Metric", "fail", "No primary metric is named.")
    return _check("Metric", "ok", f"Primary metric: {plan.metric.name}.")


def check_seeds(plan: Plan) -> PlanCheck:
    n = plan.seeds
    if not n:
        return _check("Seeds", "fail", "The plan does not say how many random seeds are run.")
    said = {
        int(_NUMBER.get(m.lower(), m if m.isdigit() else 0))
        for text in plan.texts().values()
        for m in _SEEDS_IN_TEXT.findall(text)
    }
    if said - {n}:
        other = ", ".join(map(str, sorted(said - {n})))
        return _check("Seeds", "warning", f"The plan says {n} seeds, but its text says {other}.")
    if n < MIN_SEEDS:
        plural = "seed" if n == 1 else "seeds"
        return _check("Seeds", "fail", f"{n} {plural} cannot show how much the result varies.")
    if n < GOOD_SEEDS:
        return _check("Seeds", "warning", f"{n} seeds are few. Use at least {GOOD_SEEDS}.")
    return _check("Seeds", "ok", f"{n} seeds.")


def lowest_fpr(plan: Plan) -> float | None:
    """The lowest false positive rate that the metric or a criterion rests on."""
    found = []
    for text in (plan.metric.name, plan.falsified_if, plan.expected_outcome):
        for a, a_pct, b, b_pct in _FPR_VALUE.findall(text):
            value = re.sub(r"\s*[x×]\s*10\^?", "e", a or b)
            found.append(float(value) / (100 if (a_pct or b_pct) else 1))
    return min(found) if found else None


def check_sample_size(plan: Plan) -> PlanCheck:
    name, n = "Sample size", plan.sample_size.n
    if not n:
        return _check(name, "fail", "The plan does not say how many samples each group has.")
    fpr = lowest_fpr(plan)
    if fpr is not None and fpr <= 0:
        return _check(name, "fail", "A true positive rate at 0 false positives rests on one score.")
    if fpr is not None and fpr < 1:
        need = math.ceil(round(MIN_FALSE_POSITIVES / fpr, 6))
        if n < need:
            return _check(
                name,
                "fail",
                f"A false positive rate of {fpr:g} needs at least {need:,} samples per group "
                f"({MIN_FALSE_POSITIVES} expected false positives). The plan has {n:,}.",
            )
    if n < MIN_SAMPLE:
        return _check(name, "fail", f"{n} samples per group are too few for a stable result.")
    if n < GOOD_SAMPLE:
        return _check(name, "warning", f"{n:,} samples per group only show large differences.")
    return _check(name, "ok", f"{n:,} {plan.sample_size.unit or 'per group'}.")


def check_falsifiable(plan: Plan) -> PlanCheck:
    name, text = "What would prove you wrong", plan.falsified_if
    if len(_key(text).split()) < 5:
        return _check(name, "fail", "The plan does not say which result would prove it wrong.")
    missing = []
    if plan.metric.name and not _mentions(text, plan.metric.name):
        missing.append("the metric")
    if not any(_mentions(text, g.name) for g in plan.baselines) and "baseline" not in text.lower():
        missing.append("a baseline")
    if not _MARGIN.search(text):
        missing.append("a margin")
    if len(missing) == 3:
        return _check(name, "fail", "The criterion names no metric, baseline or margin.")
    if missing:
        return _check(name, "warning", f"The criterion does not name {' or '.join(missing)}.")
    return _check(name, "ok", "The criterion names a metric, a baseline and a margin.")


def check_threats(plan: Plan) -> PlanCheck:
    n = len([t for t in plan.threats_to_validity if len(_key(t).split()) >= 4])
    if n == 0:
        return _check("Limits", "fail", "The plan does not name anything that could mislead you.")
    if n < 3:
        return _check("Limits", "warning", f"Only {n} possible problem named. Look for more.")
    return _check("Limits", "ok", f"{n} possible problems are named.")


def check_wording(plan: Plan) -> PlanCheck:
    name = "Wording"
    for field, text in plan.texts().items():
        if hit := _NOVELTY.search(text):
            return _check(
                name,
                "fail",
                f"“{hit[0]}” in {field} is a claim about novelty that nothing here backs.",
            )
    outcome = plan.expected_outcome
    if (hit := _AS_FACT.search(outcome)) and not _HEDGE.search(outcome):
        return _check(name, "warning", f"“{hit[0]}” states the expected result as a fact.")
    return _check(name, "ok", "No novelty claims, and no result is stated as a fact.")


ALL = (
    check_baseline,
    check_metric,
    check_seeds,
    check_sample_size,
    check_falsifiable,
    check_threats,
    check_wording,
)


def run_checks(plan: Plan) -> list[PlanCheck]:
    return [check(plan) for check in ALL]
