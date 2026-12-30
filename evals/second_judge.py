"""A second judge from another company grades the stored plans of run_plan_quality.py.

It shows whether the scores depend on the first judge. It does not show that either of them is
right: two models can make the same mistake.

Usage:
  uv run --env-file .env python evals/second_judge.py --selftest
  uv run --env-file .env python evals/second_judge.py plan_quality.json second.json [--runs 1]
  uv run python evals/second_judge.py plan_quality.json second.json --report

Google may keep requests to this model for safety checks, so the app must never use it. Here it only
sees the published test cases and the plans made from them. This exception is for this file alone.
"""

import argparse
import json
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import httpx
from reviewer_zero.checks.plan.model import Plan
from reviewer_zero.core.config import ModelConfig, get_config
from reviewer_zero.core.llm import LLMClient, RunBudget
from reviewer_zero.core.store import Store
from run_plan_quality import ARMS, _asked, changed_cases, grade, load_cases, paired, per_case
from run_plan_quality import selftest as known_answers

MODEL = ModelConfig(
    id="google/gemini-3.8-flash-20260902",
    providers=["google-vertex"],
    usd_per_1m_in=0.825,
    usd_per_1m_out=4.125,
    temperature=None,
)
CAP_USD = 0.80  # for one start of this script
MAX_TOKENS = 6000  # thinking counts too and cannot be switched off


class Thinking(httpx.HTTPTransport):
    """The app's client switches thinking off, which this model does not allow."""

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            body = json.loads(request.content)
            body |= {"reasoning": {"effort": "low"}, "max_tokens": MAX_TOKENS}
            headers = {k: v for k, v in request.headers.items() if k.lower() != "content-length"}
            request = httpx.Request(
                "POST", request.url, headers=headers, json=body, extensions=request.extensions
            )
        return super().handle_request(request)


def second_judge() -> LLMClient:
    config = get_config().llm
    models = config.models | {"judge": MODEL}
    config = config.model_copy(update={"models": models, "daily_cap_usd": CAP_USD})
    store = Store(Path(tempfile.mkdtemp()) / "eval.sqlite3")
    llm = LLMClient(config, store, transport=Thinking())
    llm.guard.providers = lambda model: list(model.providers)  # the exception named above
    return llm


def with_grades(rows: list[dict], second: list[dict]) -> list[dict]:
    """The rows that the second judge has graded completely, with its answers in place."""
    found = {(s["id"], s["run"], s["arm"]): s["grades"] for s in second}
    new = []
    for row in rows:
        arms = {}
        for name, arm in row["arms"].items():
            source = "final" if arm.get("same_as_final") else name
            if arm["grades"] and (row["id"], row["run"], source) in found:
                arms[name] = arm | {"grades": found[row["id"], row["run"], source]}
        if len(arms) == len(ARMS):
            new.append(row | {"arms": arms})
    return new


def compare(rows: list[dict], second: list[dict], raw: dict) -> str:
    cases, general = raw["by_id"], raw["general"]
    theirs = with_grades(rows, second)
    keys = {(r["id"], r["run"]) for r in theirs}
    ours = [r for r in rows if (r["id"], r["run"]) in keys]
    pairs = []
    for a, b in zip(ours, theirs, strict=True):
        for name, arm in a["arms"].items():
            if not arm.get("same_as_final"):
                pairs += [
                    (x["met"], y["met"])
                    for x, y in zip(arm["grades"], b["arms"][name]["grades"], strict=True)
                ]
    if not pairs:
        return "Nothing graded yet."
    n = len(pairs)
    same = sum(x == y for x, y in pairs) / n
    yes = [sum(p[k] for p in pairs) / n for k in (0, 1)]
    chance = yes[0] * yes[1] + (1 - yes[0]) * (1 - yes[1])
    lines = [
        f"{len(ours)} runs, {n} answers, agreement {same:.2f}, kappa "
        f"{(same - chance) / (1 - chance):.2f}, yes: first {yes[0]:.2f}, second {yes[1]:.2f}",
        f"only the first says yes: {sum(x and not y for x, y in pairs)}, "
        f"only the second: {sum(y and not x for x, y in pairs)}",
        "\nresearch cases, traps   " + " ".join(f"{a:>6s}" for a in ARMS) + "  final - plain",
    ]
    for who, some in (("first judge", ours), ("second judge", theirs)):
        scores = per_case([r for r in some if r["kind"] == "research"], cases, general)
        means = []
        for arm in ARMS:
            values = [s["traps"] for s in scores[arm].values() if s["traps"] is not None]
            means.append(f"{sum(values) / len(values):6.2f}")
        diff = paired(scores["final"], scores["plain"], "traps")
        lines.append(f"{who:23s} {' '.join(means)}  {diff}")
    lines.append(f"\ncost ${sum(s['usd'] for s in second):.3f}")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("plans", type=Path, nargs="?")
    parser.add_argument("out", type=Path, nargs="?")
    parser.add_argument("--runs", type=int, default=1, help="grade the first runs of every case")
    parser.add_argument("--report", action="store_true")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    raw = load_cases()
    if args.selftest:
        print(known_answers(second_judge(), raw))
        return
    if not args.plans or not args.out:
        parser.error("two files are needed, the stored plans and the answers of the second judge")
    rows = json.loads(args.plans.read_text("utf-8"))
    if changed := changed_cases(rows, raw):
        sys.exit(f"Changed since the plans were made: {sorted(changed)}")
    second = json.loads(args.out.read_text("utf-8")) if args.out.exists() else []
    if any(s["model"] != MODEL.id for s in second):
        sys.exit(f"{args.out} has answers of another model. Use a new file.")
    if not args.report:
        have = {(s["id"], s["run"], s["arm"]) for s in second}
        todo = [
            (row, name)
            for row in sorted(rows, key=lambda r: r["run"])
            for name, arm in row["arms"].items()
            if row["run"] <= args.runs and arm.get("grades") and not arm.get("same_as_final")
            if (row["id"], row["run"], name) not in have
        ]
        llm = second_judge()
        if todo and not llm.available("judge"):
            sys.exit("The model is not available. Is the key set?")

        def one(row: dict, name: str) -> dict:
            case, budget = raw["by_id"][row["id"]], RunBudget(0.10)
            plan = Plan.model_validate(row["arms"][name]["plan"])
            grades = grade(llm, budget, case["idea"], plan, _asked(case, raw["general"]))
            key = {"id": row["id"], "run": row["run"], "arm": name, "model": MODEL.id}
            return key | {"grades": grades, "usd": budget.usd}

        with ThreadPoolExecutor(6) as pool:
            jobs = {pool.submit(one, *t): t for t in todo}
            for job in as_completed(jobs):
                row, name = jobs[job]
                try:
                    second.append(job.result())
                except Exception as exc:  # not saved, so the next start asks again
                    print(f"not graded: {row['id']} run {row['run']} {name}: {type(exc).__name__}")
                    continue
                args.out.write_text(json.dumps(second, indent=1, ensure_ascii=False), "utf-8")
    print(compare(rows, second, raw))


if __name__ == "__main__":
    main()
