"""Records the plan that the start page shows as an example: a real run, saved as a result card.

Usage: uv run --env-file .env python evals/record_example.py
"""

import tempfile
import threading
from pathlib import Path

from reviewer_zero.checks.plan.card import plan_card
from reviewer_zero.checks.plan.flow import PlanRequest, make_plan
from reviewer_zero.core.config import ROOT, get_config
from reviewer_zero.core.events import NullSink
from reviewer_zero.core.llm import LLMClient, RunBudget
from reviewer_zero.core.store import Store

IDEA = (
    "Can a loss-based membership inference attack tell which texts were used to fine-tune "
    "Pythia-160M?"
)

config = get_config()
llm = LLMClient(config.llm, Store(Path(tempfile.mkdtemp()) / "eval.sqlite3"))
budget = RunBudget(config.plan.run_cap_usd)
card = plan_card(make_plan(PlanRequest(IDEA), llm, budget, NullSink(), threading.Event()))
(ROOT / "data/examples/plan.json").write_text(card.model_dump_json(indent=1) + "\n", "utf-8")
print(card.status, f"${budget.usd:.4f}")
print(card.copy_text)
