"""Repeats only the comparison on the papers that an earlier evaluation picked. No new searches.

Usage: uv run --env-file .env python evals/replay_judge.py docs/results/novelty.json out.json
"""

import json
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml
from reviewer_zero.checks.novelty.flow import Library, verdict_of
from reviewer_zero.checks.novelty.judge import judge
from reviewer_zero.checks.novelty.search import get, parse_arxiv, parse_openalex
from reviewer_zero.core.config import ROOT, get_config
from reviewer_zero.core.llm import LLMClient, RunBudget
from reviewer_zero.core.store import Store
from run_novelty import IDEAS, score, version

old = json.loads(Path(sys.argv[1]).read_text())
config = get_config()
library = Library(config.novelty, ROOT / "var")
llm = LLMClient(config.llm, Store(Path(tempfile.mkdtemp()) / "eval.sqlite3"))
files = [yaml.safe_load((IDEAS / f"{f}.yaml").read_text()) for f in ("dev", "test")]
items = {i["id"]: i for f in files for i in f}
wanted = sorted({p["id"] for r in old for p in r["papers"]})
found = {}
ids = [w[6:] for w in wanted if w.startswith("arxiv:")]
for k in range(0, len(ids), 50):
    params = {"id_list": ",".join(ids[k : k + 50]), "max_results": 50}
    with library.arxiv.pace:
        for p in parse_arxiv(get(library._http, config.novelty.arxiv_api, params, 20_000_000)):
            found[f"arxiv:{p.arxiv_id}"] = p
for w in wanted:
    if not w.startswith("arxiv:"):  # looking up a single work does not count as a search
        key = w.removeprefix("openalex:")
        body = get(library._http, f"{config.novelty.openalex_api}/works/{key}", None, 20_000_000)
        found[w] = parse_openalex(b'{"results": [' + body + b"]}")[0]
reads = {w: library.reader.read(p) for w, p in found.items()}


def one(row: dict) -> dict:
    budget, idea = RunBudget(1), items[row["id"]]["idea"].strip()
    picked = [reads[p["id"]] for p in row["papers"]]
    reviewed = judge(llm, budget, idea, row["queries"], picked)
    expected = set(items[row["id"]]["expected_ids"])
    return row | {
        "version": version(),
        "verdict": verdict_of(reviewed),
        "quoted": any(expected & {*r.read.paper.ids} for r in reviewed if r.quotes),
        "papers": [
            {"id": r.read.paper.id, "title": r.read.paper.title, "full_text": r.read.full_text,
             "level": r.level, "comparison": r.comparison.model_dump(), "quotes": r.quotes}
            for r in reviewed
        ],
        "usd": budget.usd,
    }  # fmt: skip


with ThreadPoolExecutor(8) as pool:
    rows = list(pool.map(one, old))
Path(sys.argv[2]).write_text(json.dumps(rows, indent=1, ensure_ascii=False))
print(score(rows, items))
