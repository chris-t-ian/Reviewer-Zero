"""How many of the 20 test requests reach the right check?

Usage: uv run --env-file .env python evals/run_routes.py
"""

import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml
from reviewer_zero.agent.chat import route
from reviewer_zero.core.config import ROOT, get_config
from reviewer_zero.core.llm import LLMClient, RunBudget
from reviewer_zero.core.store import Store

requests = yaml.safe_load((ROOT / "evals/route_requests.yaml").read_text())
pairs = [(check, text) for check, texts in requests.items() for text in texts]
llm = LLMClient(get_config().llm, Store(Path(tempfile.mkdtemp()) / "eval.sqlite3"))
budget = RunBudget(0.05)
with ThreadPoolExecutor(8) as pool:
    got = list(pool.map(lambda p: route(llm, budget, p[1]), pairs))
right = sum(r.check == check for r, (check, _) in zip(got, pairs, strict=True))
for r, (check, text) in zip(got, pairs, strict=True):
    print("ok   " if r.check == check else "WRONG", f"{check} -> {r.check} {r.word!r}: {text}")
print(f"{right} of {len(pairs)} right, ${budget.usd:.4f}")
