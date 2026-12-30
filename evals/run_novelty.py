"""Runs the novelty check on the old planner's ideas and scores it like the old evaluation.

Usage: uv run --env-file .env python evals/run_novelty.py out.json [runs] [workers] [id ...]
The word "new" instead of ids runs the cases of evals/new_ideas.yaml that Chris has checked. Without
ids it runs the old planner's test ideas, which are in reference/ and not part of the repository.
Runs already in out.json are kept, so an interrupted evaluation can go on. If none is missing, it
only scores them again, without keys or cost.
"""

import json
import sys
import tempfile
import threading
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from hashlib import sha256
from pathlib import Path

import yaml
from reviewer_zero.checks.novelty.flow import Library, NoveltyRequest, check_novelty
from reviewer_zero.checks.novelty.steps import MAX_LISTED
from reviewer_zero.core.config import ROOT, get_config
from reviewer_zero.core.events import NullSink
from reviewer_zero.core.llm import LLMClient, RunBudget
from reviewer_zero.core.store import Store

IDEAS = ROOT / "reference/planner/benchmarks/novelty"
NEW = ROOT / "evals/new_ideas.yaml"
OLD = {"already_done": "done", "partially_done": "partial", "no_prior_work_found": "nothing"}
# Expected paper outside the old planner's library (header of test.yaml).
OUTSIDE = {f"test-{n:02d}" for n in (3, 4, 5, 9, 10, 12, 16)}


def score(rows: list[dict], items: dict[str, dict]) -> str:
    lines, by_id = [], defaultdict(list)
    for r in rows:
        by_id[r["id"]].append(r)
    good = defaultdict(lambda: [0, 0])

    def add(name: str, ok: bool) -> None:
        good[name][0] += ok
        good[name][1] += 1

    for id_, runs in sorted(by_id.items()):
        item = items[id_]
        accepted = {OLD[v] for v in item["acceptable_verdicts"]}
        expected = OLD[item["expected_verdict"]]
        for r in runs:
            if id_.startswith(("test", "new")):
                group = "done" if expected == "done" else "other"
                add(f"verdict accepted, expected {group}", r["verdict"] in accepted)
                add(f"verdict exactly as expected, {group}", r["verdict"] == expected)
                add("verdict exactly as expected, all", r["verdict"] == expected)
                if item["expected_ids"]:
                    # The old evaluation also asked for a verified quote of an expected paper.
                    cited = r["verdict"] in accepted and r["quoted"]
                    add(f"verdict accepted and expected paper quoted, expected {group}", cited)
                    where = "outside the old library" if id_ in OUTSIDE else "inside it"
                    where = "new cases" if id_.startswith("new") else where
                    seen = 0 < r["rank"] <= r.get("listed", 100)  # the picking model sees no more
                    add(f"expected paper found, {where}", seen)
                    add(f"expected paper compared, {where}", r["picked"])
                    add(f"expected paper quoted, {where}", r["quoted"])
        lines.append(
            f"{id_:8s} {expected:8s} got {[r['verdict'] for r in runs]} rank "
            f"{[r['rank'] for r in runs]} compared {[int(r['picked']) for r in runs]} quoted "
            f"{[int(r['quoted']) for r in runs]}"
        )
    lines += [f"{name}: {a} of {b}" for name, (a, b) in sorted(good.items())]
    usd, sec = [r["usd"] for r in rows], sorted(r["seconds"] for r in rows)
    if lost := sum("error" in r for r in rows):
        lines.append(f"{lost} runs ended with an error and count as misses")
    if len(versions := {r["version"] for r in rows}) > 1:
        lines.append(f"WARNING: rows from different versions: {sorted(versions)}")
    lines.append(f"cost ${sum(usd):.3f}, median time {sec[len(sec) // 2]:.0f} s, runs {len(rows)}")
    return "\n".join(lines)


def version() -> str:
    code = sorted((ROOT / "backend/reviewer_zero/checks/novelty").rglob("*"))
    parts = [p.read_bytes() for p in code if p.suffix in {".py", ".md"}]
    return sha256(b"".join(parts)).hexdigest()[:10]


def run_one(
    request: NoveltyRequest, item: dict, run: int, now: str, llm: LLMClient, library: Library
) -> dict:
    budget, start = RunBudget(get_config().novelty.run_cap_usd), time.monotonic()
    r = check_novelty(request, llm, budget, library, NullSink(), threading.Event())
    wanted = set(item["expected_ids"])
    return {
        "id": item["id"],
        "run": run,
        "version": now,
        "listed": MAX_LISTED,
        "verdict": r.verdict,
        "rank": next((n for n, p in enumerate(r.found.values(), 1) if wanted & {*p.ids}), 0),
        "picked": any(wanted & {*x.read.paper.ids} for x in r.reviewed),
        "quoted": any(wanted & {*x.read.paper.ids} for x in r.reviewed if x.quotes),
        "found": len(r.found),
        "failed": sorted(r.failed),
        "queries": r.queries,
        "papers": [
            {
                "id": x.read.paper.id,
                "title": x.read.paper.title,
                "full_text": x.read.full_text,
                "comparison": x.comparison.model_dump(),
                "quotes": x.quotes,
            }
            for x in r.reviewed
        ],
        "usd": budget.usd,
        "seconds": round(time.monotonic() - start, 1),
    }


def run_all(one, todo: list[tuple], rows: list[dict], out: Path, now: str, workers: int) -> None:
    """Saves after every run. A run that ends with an error counts as a miss."""
    with ThreadPoolExecutor(workers) as pool:
        jobs = {pool.submit(one, *t): t for t in todo}
        for job in as_completed(jobs):
            try:
                rows.append(job.result())
            except Exception as exc:
                print("failed run:", type(exc).__name__, exc)
                id_, run = jobs[job][:2]
                rows.append({"id": id_, "run": run, "error": type(exc).__name__, "version": now,
                             "verdict": "error", "rank": 0, "picked": False, "quoted": False,
                             "usd": 0, "seconds": 0})  # fmt: skip
            out.write_text(json.dumps(rows, indent=1, ensure_ascii=False))


def new_cases() -> dict[str, dict]:
    """Drafts are left out: a result on a case must not influence its label."""
    return {i["id"]: i for i in yaml.safe_load(NEW.read_text("utf-8")) if i["checked"] is True}


def old_cases() -> dict[str, dict]:
    """The old planner's ideas. Empty in a fresh clone, because reference/ is not published."""
    files = [IDEAS / f"{f}.yaml" for f in ("dev", "test")]
    return {i["id"]: i for f in files if f.exists() for i in yaml.safe_load(f.read_text("utf-8"))}


def cases_for(ids: set[str] | None) -> dict[str, dict]:
    """All cases there are. Stops with a reason if one of the ids is missing, or all old ones."""
    old = old_cases()
    items = old | new_cases()
    if ids is None or ids - set(items):
        which = ", ".join(sorted(ids - set(items))) if ids else "the old ideas"
        sys.exit(
            f"Not available: {which}. Cases in evals/new_ideas.yaml must be checked by Chris. "
            + ("" if old else f"The old ideas are not part of the repository ({IDEAS}). ")
            + 'Use "new" to run the new cases.'
        )
    return items


def need_models(llm: LLMClient, runs: int) -> None:
    """Without a key, every run would be saved as a miss."""
    if runs and not llm.available("main", "judge"):
        sys.exit(f"{runs} runs are missing, and the models are not available. Is the key set?")


def finished(rows: list[dict]) -> list[dict]:
    """Runs that ended with an error have no queries or papers that could be used again."""
    done = [r for r in rows if "error" not in r]
    if len(done) < len(rows):
        print(f"{len(rows) - len(done)} runs that had ended with an error are left out")
    return done


def main() -> None:
    out = Path(sys.argv[1])
    n_runs = int(sys.argv[2]) if len(sys.argv) > 2 else 3
    workers = int(sys.argv[3]) if len(sys.argv) > 3 else 6
    chosen = sys.argv[4:] or [i for i in old_cases() if i.startswith("test")]
    if chosen == ["new"]:
        chosen = list(new_cases())
    rows = json.loads(out.read_text()) if out.exists() else []
    items = cases_for({*chosen, *(r["id"] for r in rows)} if chosen else None)
    have = {(r["id"], r["run"]) for r in rows}
    config = get_config()
    work = Path(tempfile.mkdtemp())
    llm = LLMClient(config.llm, Store(work / "eval.sqlite3"))
    library = Library(config.novelty, ROOT / "var")

    now = version()

    def one(id_: str, run: int) -> dict:
        request = NoveltyRequest(items[id_]["idea"].strip())
        return run_one(request, items[id_], run, now, llm, library)

    todo = [(i, k) for k in range(1, n_runs + 1) for i in chosen if (i, k) not in have]
    need_models(llm, len(todo))
    run_all(one, todo, rows, out, now, workers)
    print(score(rows, items))


if __name__ == "__main__":
    main()
