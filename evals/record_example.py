"""Records an example of the start page: a real run, saved as a result card.

Usage: uv run --env-file .env python evals/record_example.py plan|novelty
"""

import re
import sys
import tempfile
import threading
from pathlib import Path

from reviewer_zero.checks.novelty.card import novelty_card
from reviewer_zero.checks.novelty.flow import Library, NoveltyRequest, check_novelty
from reviewer_zero.checks.plan.card import plan_card
from reviewer_zero.checks.plan.flow import PlanRequest, make_plan
from reviewer_zero.core.config import ROOT, get_config
from reviewer_zero.core.events import NullSink
from reviewer_zero.core.llm import LLMClient, RunBudget
from reviewer_zero.core.store import Store

PLAN_IDEA = (
    "Can a loss-based membership inference attack tell which texts were used to fine-tune "
    "Pythia-160M?"
)
which = sys.argv[1]
config, sink, never = get_config(), NullSink(), threading.Event()
llm = LLMClient(config.llm, Store(Path(tempfile.mkdtemp()) / "eval.sqlite3"))
if which == "plan":
    budget = RunBudget(config.plan.run_cap_usd)
    card = plan_card(make_plan(PlanRequest(PLAN_IDEA), llm, budget, sink, never))
else:
    page = (ROOT / "frontend/src/pages/NoveltyPage.tsx").read_text("utf-8")
    idea = re.search(r"EXAMPLE_IDEA =\s*'([^']+)'", page)[1]  # the page shows it with the card
    budget = RunBudget(config.novelty.run_cap_usd)
    library = Library(config.novelty, ROOT / "var")
    card = novelty_card(check_novelty(NoveltyRequest(idea), llm, budget, library, sink, never))
out = ROOT / f"data/examples/{which}.json"
out.write_text(card.model_dump_json(indent=1) + "\n", "utf-8")
print(card.status, f"${budget.usd:.4f}")
print(card.copy_text or card.model_dump_json(indent=1))
