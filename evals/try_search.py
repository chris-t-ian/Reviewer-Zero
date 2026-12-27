"""Development helper: how well do search variants find the expected papers? Dev and test ideas.

Usage: uv run --env-file .env python evals/try_search.py cache.json [id ...]
"""

import json
import os
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import yaml
from reviewer_zero.checks.novelty import search as S
from reviewer_zero.checks.novelty.steps import pick_papers, write_queries
from reviewer_zero.core.config import ROOT, get_config
from reviewer_zero.core.llm import LLMClient, RunBudget
from reviewer_zero.core.store import Store

cache = Path(sys.argv[1])
IDEAS = ROOT / "reference/planner/benchmarks/novelty"
known = json.loads(cache.read_text()) if cache.exists() else {}
items = [i for f in ("dev", "test")
         for i in yaml.safe_load((IDEAS / f"{f}.yaml").read_text())
         if i["expected_ids"] and (len(sys.argv) < 3 or i["id"] in sys.argv[2:])]  # fmt: skip
llm = LLMClient(get_config().llm, Store(Path(tempfile.mkdtemp()) / "e.sqlite3"))
http = httpx.Client(timeout=30, follow_redirects=True)
pace = S.ArxivPace()
arxiv = S.Arxiv(http, pace, "https://export.arxiv.org/api/query", 25)
alex = S.OpenAlex(http, os.environ.get("OPENALEX_API_KEY", ""), "https://api.openalex.org", 25)


def ask(kind, query):
    key = f"{kind}|{query}"
    if key not in known:
        try:
            if kind == "alex":
                found = alex.search(query)
            else:
                words = S.terms(query, common=kind == "and")
                found = arxiv._ask(words, "AND" if kind == "and" else "OR") if words else []
        except S.SearchError as exc:
            print("failed", kind, exc)
            return []
        known[key] = [
            [list(p.ids), p.title, p.abstract, p.year, list(p.authors), p.url] for p in found
        ]
    return [S.Paper(tuple(r[0]), r[1], r[2], r[3], tuple(r[4]), r[5]) for r in known[key]]


def queries(item):
    if (key := f"queries|{item['id']}") not in known:
        known[key] = write_queries(llm, RunBudget(1), item["idea"])
    return known[key]


with ThreadPoolExecutor(8) as pool:
    asked = list(pool.map(queries, items))
    jobs = [(k, q) for qs in asked for q in qs for k in ("alex", "and", "or")]
    list(pool.map(lambda j: ask(*j), jobs))
cache.write_text(json.dumps(known))


def rank(papers, wanted):
    return next((i for i, p in enumerate(papers, 1) if wanted & set(p.ids)), 0)


names = ("alex", "and", "or", "and>or", "alex+and", "alex+or", "alex+and>or", "size", "picked")
print(f"{'':9s}" + "".join(f"{n:>13s}" for n in names))


def row(pair):
    item, qs = pair
    wanted = set(item["expected_ids"])
    got = {k: [ask(k, q) for q in qs] for k in ("alex", "and", "or")}
    got["and>or"] = [a or o for a, o in zip(got["and"], got["or"], strict=True)]
    sets = [got[n] if n in got else got["alex"] + got[n.split("+")[1]] for n in names[:7]]
    ranks = [rank(S.merge(s), wanted) for s in sets]
    pool = S.merge(sets[-1])
    picked = pick_papers(llm, RunBudget(1), item["idea"], pool)
    return item["id"], ranks, len(pool), rank(picked, wanted), qs


with ThreadPoolExecutor(8) as pool:
    for id_, ranks, size, picked, qs in pool.map(row, zip(items, asked, strict=True)):
        print(
            f"{id_:9s}" + "".join(f"{r:13d}" for r in [*ranks, size, picked]), "" if picked else qs
        )
