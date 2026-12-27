"""Runs the planner on the sample ideas with real models and reports the "done when" conditions.

Usage: uv run --env-file .env python evals/run_plans.py [out.json] [id ...]
"""

import json
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml
from reviewer_zero.checks.plan.flow import PlanRequest, make_plan
from reviewer_zero.core.config import ROOT, get_config
from reviewer_zero.core.events import NullSink
from reviewer_zero.core.llm import LLMClient, RunBudget
from reviewer_zero.core.store import Store

out = Path(sys.argv[1]) if len(sys.argv) > 1 else None
ideas = yaml.safe_load((ROOT / "evals/plan_ideas.yaml").read_text())
ideas = [i for i in ideas if len(sys.argv) < 3 or i["id"] in sys.argv[2:]]
config = get_config()
llm = LLMClient(config.llm, Store(Path(tempfile.mkdtemp()) / "eval.sqlite3"))


def one(item: dict) -> dict:
    budget = RunBudget(config.plan.run_cap_usd)
    try:
        done = make_plan(PlanRequest(item["idea"]), llm, budget, NullSink(), threading.Event())
    except Exception as exc:
        return {"id": item["id"], "error": f"{type(exc).__name__}: {exc}", "usd": budget.usd}
    return {
        **item,
        "usd": round(budget.usd, 5),
        "calls": budget.calls,
        "plan": done.plan.model_dump(),
        "checks": [c.model_dump() for c in done.checks],
    }


with ThreadPoolExecutor(5) as pool:
    results = list(pool.map(one, ideas))
for r in results:
    if "error" in r:
        print(f"{r['id']:16s} ERROR {r['error']}")
        continue
    p = r["plan"]
    flags = [f"{c['name']}={c['status']}" for c in r["checks"] if c["status"] != "ok"]
    has = all((any(g["role"] == "baseline" for g in p["groups"]), p["metric"]["name"], p["seeds"],
               p["falsified_if"]))  # fmt: skip
    print(f"{r['id']:16s} complete={has} calls={r['calls']} ${r['usd']} {flags}")
print("total $", round(sum(r["usd"] for r in results), 4))
if out:
    out.write_text(json.dumps(results, indent=1, ensure_ascii=False))
