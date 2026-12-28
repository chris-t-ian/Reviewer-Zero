"""Runs the whole prior work check again with the queries and search results of earlier runs.

So two versions can be compared on the same search results. Only second searches are new.
Usage: uv run --env-file .env python evals/replay_search.py searches.json old.json out.json
searches.json: {"and|query" (arXiv) or "alex|query": [[ids, title, abstract, year, authors, url]]}
"""

import json
import sys
import tempfile
from pathlib import Path

import yaml
from reviewer_zero.checks.novelty.flow import Library, NoveltyRequest
from reviewer_zero.checks.novelty.search import Paper
from reviewer_zero.core.config import ROOT, get_config
from reviewer_zero.core.llm import LLMClient
from reviewer_zero.core.store import Store
from run_novelty import IDEAS, run_all, run_one, score, version


def saved(kind: str, service, known: dict):
    live = service.search

    def search(query: str) -> list[Paper]:
        if (rows := known.get(f"{kind}|{query}")) is None:
            return live(query)
        return [Paper(tuple(r[0]), r[1], r[2], r[3], tuple(r[4]), r[5]) for r in rows]

    return search


def main() -> None:
    known, old = (json.loads(Path(p).read_text()) for p in sys.argv[1:3])
    config = get_config()
    library = Library(config.novelty, ROOT / "var")
    library.arxiv.search = saved("and", library.arxiv, known)
    library.openalex.search = saved("alex", library.openalex, known)
    llm = LLMClient(config.llm, Store(Path(tempfile.mkdtemp()) / "eval.sqlite3"))
    files = [yaml.safe_load((IDEAS / f"{f}.yaml").read_text()) for f in ("dev", "test")]
    items = {i["id"]: i for f in files for i in f}
    now = version()

    out = Path(sys.argv[3])
    rows = json.loads(out.read_text()) if out.exists() else []
    have = {(r["id"], r["run"]) for r in rows}
    queries = {(r["id"], r["run"]): tuple(r["queries"]) for r in old}

    def one(id_: str, run: int) -> dict:
        request = NoveltyRequest(items[id_]["idea"].strip(), queries[id_, run])
        return run_one(request, items[id_], run, now, llm, library)

    run_all(one, [k for k in queries if k not in have], rows, out, now, 6)
    print(score(rows, items))


if __name__ == "__main__":
    main()
