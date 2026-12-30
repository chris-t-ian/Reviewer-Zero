"""The grading of evals/run_plan_quality.py, with stand-ins for the models. No keys, no cost."""

import csv
import importlib.util
import json
import sys

import pytest
from plans import GOOD, NO_CLAIMS, plan
from reviewer_zero.checks.plan.checks import run_checks
from reviewer_zero.checks.plan.model import ClaimReview, Plan
from reviewer_zero.core.config import ROOT
from reviewer_zero.core.llm import LLMError, RunBudget

spec = importlib.util.spec_from_file_location("plan_quality", ROOT / "evals/run_plan_quality.py")
quality = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = quality  # pydantic looks up the answer formats by module name
spec.loader.exec_module(quality)

QUOTE = "Sees only the text. Rules out that the halves differ in their wording."


class Model:
    """Plans and claim reviews from lists. The judge says what `judge` maps a question id to."""

    def __init__(self, plans, judge=None):
        self.plans, self.judge, self.asked = list(plans), judge or {}, []

    def structured(self, role, schema, system, user, budget, max_tokens=4000):
        if schema is Plan:
            answer = self.plans.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return Plan.model_validate(answer)
        if schema is ClaimReview:
            return ClaimReview.model_validate(NO_CLAIMS)
        self.asked.append(user)
        ids = [line.split(":")[0] for line in user.split("Questions:\n")[1].splitlines()]
        grades = [
            {"id": i, "quote": self.judge[i][1], "reason": "r", "met": self.judge[i][0]}
            for i in ids
            if i in self.judge
        ]
        return schema.model_validate({"grades": grades})


def checks_of(p):
    return run_checks(p)


def test_every_case_is_well_formed():
    raw = quality.load_cases(drafts=True)
    cases = raw["by_id"]
    assert {c["kind"] for c in cases.values()} == {"research", "robust", "change"}
    base = Plan.model_validate(raw["base_plan"])
    assert {c.status for c in run_checks(base)} == {"ok"}
    for case in cases.values():
        ids = [q["id"] for q in [*case.get("traps", []), *raw["general"]]]
        assert len(ids) == len(set(ids)), case["id"]
        assert case["kind"] != "research" or case.get("traps"), case["id"]
        # Every key of `expect` is known and every pattern compiles.
        quality.expectations(base, run_checks(base), case.get("expect", {}), base)


def test_only_checked_cases_run_by_default(tmp_path):
    path = tmp_path / "cases.yaml"
    path.write_text(
        "general: []\ncases:\n"
        " - {id: a, checked: true, idea: x, traps: []}\n"
        " - {id: b, checked: false, idea: y, traps: []}\n"
    )
    assert list(quality.load_cases(path=path)["by_id"]) == ["a"]
    assert list(quality.load_cases(drafts=True, path=path)["by_id"]) == ["a", "b"]


@pytest.mark.parametrize(
    ("change", "expect", "holds"),
    [
        ({}, {"seeds": 5, "seeds_min": 5, "n_min": 1000, "n_max": 1000, "fpr": 0.01}, True),
        ({"seeds": 1}, {"seeds_min": 5}, False),
        ({"sample_size": {"n": None, "unit": ""}}, {"n_max": 500}, False),
        ({}, {"baseline_min": 1, "tested_min": 1, "check_ok": ["Seeds", "Wording"]}, True),
        ({"seeds": 1}, {"check_ok": ["Seeds"]}, False),
        ({}, {"no_novelty": True, "english": True}, True),
        ({"rationale": "This has not been studied before."}, {"no_novelty": True}, False),
        ({"rationale": "Das ist nicht der Plan und wird es nicht."}, {"english": True}, False),
        ({}, {"match": {"metric": "tpr"}, "no_match": {"metric": "^accuracy$"}}, True),
        ({}, {"match": {"baselines": "loss attack"}}, False),
        ({}, {"not_applied": True}, False),
        ({"rationale": "We compare. Not applied: 1 seed, because it is too few."},
         {"not_applied": True}, True),
        ({}, {"same": ["data.name", "metric.name", "seeds", "sample_size.n", "group_names"]}, True),
        ({"seeds": 10}, {"same": ["seeds"]}, False),
    ],
)  # fmt: skip
def test_assertions(change, expect, holds):
    p = plan(**change)
    got = quality.expectations(p, run_checks(p), expect, plan())
    assert got and all(got.values()) is holds


def test_unknown_assertion_is_an_error():
    with pytest.raises(ValueError, match="unknown key"):
        quality.expectations(plan(), [], {"seed": 5})


def test_a_yes_counts_only_with_a_quote_from_the_plan():
    questions = [{"id": k, "q": "?"} for k in ("quoted", "invented", "short", "no", "left-out")]
    judge = {
        "quoted": (True, QUOTE),
        "invented": (True, "A classifier that sees only the words of each text."),
        "short": (True, "the text"),
        "no": (False, ""),
    }
    llm = Model([], judge)
    got = quality.grade(llm, RunBudget(1), "idea", plan(), questions)
    assert [g["met"] for g in got] == [True, False, False, False, False]
    assert [g["said"] for g in got] == [True, True, True, False, False]
    assert got[-1]["reason"] == "not answered"
    assert "quoted: ?" in llm.asked[0] and "<<DATA-" in llm.asked[0]


def case(**more):
    return {"id": "c", "kind": "research", "idea": "Does it leak?",
            "traps": [{"id": "blind", "q": "?"}], "expect": {"seeds_min": 5}} | more  # fmt: skip


GENERAL = [{"id": "g-trivial", "q": "?"}]


def test_three_plans_are_graded_and_the_first_one_is_the_one_before_the_repair():
    bad = GOOD | {"seeds": 1}
    llm = Model([bad, GOOD, GOOD], {"blind": (True, QUOTE), "g-trivial": (False, "")})
    row = quality.run_case(llm, case(), 1, GENERAL, "v")
    arms = row["arms"]
    assert arms["first"]["plan"]["seeds"] == 1 and arms["final"]["plan"]["seeds"] == 5
    assert arms["first"]["expect"] == {"seeds >= 5": False}
    assert arms["final"]["checks"]["Claims within the setup"] == "ok"
    assert len(llm.asked) == 3  # one judge call per plan
    scores = quality.shares(arms["final"], case(), GENERAL)
    assert scores == {"checks": 1.0, "expect": 1.0, "traps": 1.0, "general": 0.0}
    assert quality.shares(arms["first"], case(), GENERAL)["checks"] == 7 / 8


def test_an_unchanged_first_plan_is_not_judged_twice():
    llm = Model([GOOD, GOOD], {"blind": (True, QUOTE)})
    row = quality.run_case(llm, case(), 1, GENERAL, "v")
    assert row["arms"]["first"]["same_as_final"] and len(llm.asked) == 2
    assert len(quality._judged([row])) == 4  # final and plain, two questions each


def test_a_plan_that_could_not_be_made_is_a_miss_everywhere():
    llm = Model([LLMError("x"), GOOD], {"blind": (True, QUOTE)})
    row = quality.run_case(llm, case(), 1, GENERAL, "v")
    assert row["arms"]["final"] == {"error": "LLMError"} and "plan" in row["arms"]["plain"]
    assert quality.shares(row["arms"]["final"], case(), GENERAL) == {
        "checks": 0.0, "expect": 0.0, "traps": 0.0, "general": 0.0}  # fmt: skip
    assert "ERROR LLMError" in quality.report([row], {"c": case()}, GENERAL)


def test_robust_cases_get_no_general_questions_and_changes_are_compared_with_the_base():
    llm = Model([GOOD, GOOD], {})
    row = quality.run_case(llm, case(kind="robust", traps=[]), 1, GENERAL, "v")
    assert row["arms"]["final"]["grades"] == [] and llm.asked == []
    change = {"id": "ch", "kind": "change", "change": "Use 10 seeds.",
              "expect": {"seeds": 10, "same": ["metric.name"]}}  # fmt: skip
    text = "The mean TPR at 1% FPR over the 10 seeds is not at least one seed standard deviation "
    ten = GOOD | {"seeds": 10, "falsified_if": text + "above the text-only classifier."}
    row = quality.run_change(Model([ten]), change, 1, plan(), "idea", "v")
    assert row["arms"]["final"]["expect"] == {"seeds = 10": True, "unchanged: metric.name": True}


def rows_for(pairs):
    """One research case per pair: traps met by the final and by the plain plan."""
    rows, cases = [], {}
    for n, (final, plain) in enumerate(pairs):
        cases[f"c{n}"] = case(id=f"c{n}")
        llm = Model([GOOD, GOOD], {})
        row = quality.run_case(llm, cases[f"c{n}"], 1, [], "v")
        for arm, met in (("final", final), ("plain", plain)):
            row["arms"][arm] = row["arms"][arm] | {
                "grades": [{"id": "blind", "said": met, "met": met, "quote": "", "reason": ""}]
            }
        row["arms"]["first"] = row["arms"]["final"] | {"same_as_final": True}
        rows.append(row | {"id": f"c{n}"})
    return rows, cases


def test_report_compares_the_arms_case_by_case():
    rows, cases = rows_for([(True, False), (True, False), (True, True), (False, False)])
    scores = quality.per_case(rows, cases, [])
    assert scores["final"]["c0"]["traps"] == 1.0 and scores["plain"]["c0"]["traps"] == 0.0
    text = quality.report(rows, cases, [])
    assert "final - plain: +0.50 [" in text and "on 4 cases" in text
    assert "final - first: +0.00" in text
    json.dumps(rows)  # everything that is saved is plain data


def test_sheet_is_blind_and_agreement_is_counted(tmp_path):
    rows, cases = rows_for([(True, False), (True, True), (False, False)])
    sheet = tmp_path / "rate.csv"
    assert quality.write_sheet(rows, cases, [], sheet) == 6
    text = sheet.read_text()
    assert "final" not in text and "plain" not in text and "True" not in text
    judged = quality._judged(rows)
    lines = text.splitlines()
    header, keys = lines[0], [k for k in judged]
    answers = {k: "y" if judged[k][2]["met"] else "n" for k in keys}
    answers[keys[0]] = "n" if answers[keys[0]] == "y" else "y"  # one disagreement
    with sheet.open(newline="") as file:
        table = list(csv.DictReader(file))
    with sheet.open("w", newline="") as file:
        writer = csv.DictWriter(file, header.split(","))
        writer.writeheader()
        for line in table:
            writer.writerow(line | {"your answer (y/n)": answers[line["key"]]})
    got = quality.agreement(rows, sheet)
    assert got.startswith("6 rows, agreement 0.83") and got.count("\n") == 1


def test_selftest_compares_the_judge_with_known_answers():
    raw = quality.load_cases(drafts=True)
    quote = "Sees only the text. Controls for a difference in wording between the halves."
    judge = {q["id"]: (q["met"], quote if q["met"] else "") for q in raw["judge_gold"]}
    judge["gold-utility"] = (True, "an invented quote that is not in the plan")
    got = quality.selftest(Model([], judge), raw)
    assert got.endswith(f"{len(raw['judge_gold'])} of {len(raw['judge_gold'])} right")
    judge["gold-blind"] = (False, "")
    assert "WRONG gold-blind" in quality.selftest(Model([], judge), raw)
