"""False alarms of the split check on 400 splits that are random by construction.

Each split mixes the members and non-members of one benchmark set, assigns the groups at random and
goes through the same parser, classifier (200 own shuffles) and card as an upload. 2 to 8 % may be
flagged (target 5 %).

Usage: uv run python evals/random_splits.py <Blind-MIA checkout> [processes]
With "--repeated" it only re-runs the splits that contain a repeated text, and replaces them.
Slow (hours of CPU time). Each finished split is appended to docs/results/random_splits.jsonl, and
a restart continues there.
"""

import csv
import io
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np
from reviewer_zero.checks.split.card import split_card
from reviewer_zero.checks.split.classifier import check_split, shuffled_aucs
from reviewer_zero.checks.split.parse import parse_split
from reviewer_zero.core.config import ROOT, get_config

SETS = ("laion_mi", "multi_web", "gutenberg", "arxiv1m")
SIZES = (1000, 300, 150)  # texts per group; arxiv1m only has 141
OUT = ROOT / "docs/results/random_splits.jsonl"


class InlinePool:
    """Same work as ShufflePool, inside this process: here the splits run in parallel instead."""

    def run(self, x, labels, sink, cancelled):
        return np.array(shuffled_aucs(x, labels, list(range(len(labels)))))


def load(root: Path, name: str) -> list[str]:
    texts = []
    for group in ("member", "nonmember"):
        folder = root / "data" / name / group
        if folder.is_dir():
            texts += [p.read_text("utf-8", errors="ignore") for p in sorted(folder.glob("*.txt"))]
        else:
            lines = folder.with_suffix(".txt").read_text("utf-8", errors="ignore").split("\n")
            texts += [line for line in lines if line.strip()]
    return texts


def one(root: str, name: str, i: int, only_changed: bool = False) -> dict | None:
    texts = load(Path(root), name)
    size = min(SIZES[i % len(SIZES)], len(texts) // 2)
    pick = np.random.default_rng([i, SETS.index(name)]).permutation(len(texts))[: 2 * size]
    chosen = [texts[k][: get_config().split.max_chars] for k in pick]
    if only_changed and len(set(chosen)) == len(chosen):
        return None  # no repeated text: the parser change of 27 December cannot matter
    out = io.StringIO(newline="")
    writer = csv.writer(out)
    writer.writerow(["text", "member"])
    writer.writerows([[texts[k], "yes" if j < size else "no"] for j, k in enumerate(pick)])
    cfg = get_config().split
    split = parse_split(out.getvalue().encode(), cfg)
    result = check_split(split.members, split.nonmembers, InlinePool(), cfg.shuffles)
    card = split_card(result, split, cfg)
    return {"set": name, "i": i, "per_group": size, "auc": round(result.auc, 4),
            "p": round(result.p, 4), "flagged": card.status != "ok"}  # fmt: skip


def summary(rows: list[dict]) -> str:
    def rate(part):
        k = sum(r["flagged"] for r in part)
        return f"{k} of {len(part)} flagged ({100 * k / len(part):.1f} %)"

    lines = [f"all: {rate(rows)}"]
    for key in ("set", "per_group"):
        for value in dict.fromkeys(r[key] for r in rows):
            lines.append(f"  {key} {value}: {rate([r for r in rows if r[key] == value])}")
    return "\n".join(lines)


if __name__ == "__main__":
    os.environ["OPENBLAS_NUM_THREADS"] = os.environ["OMP_NUM_THREADS"] = "1"
    again = "--repeated" in sys.argv
    args = [a for a in sys.argv[1:] if a != "--repeated"]
    rows = [json.loads(line) for line in OUT.read_text().splitlines()] if OUT.exists() else []
    have = {(r["set"], r["i"]): r for r in rows}
    todo = [(s, i) for i in range(100) for s in SETS if again or (s, i) not in have]
    changed = 0
    with ProcessPoolExecutor(int(args[1]) if len(args) > 1 else 3) as pool:
        for job in as_completed([pool.submit(one, args[0], s, i, again) for s, i in todo]):
            if (row := job.result()) is None:
                continue
            changed += again
            have[row["set"], row["i"]] = row
            OUT.write_text("".join(json.dumps(r) + "\n" for r in have.values()))
    if again:
        print(f"{changed} splits with repeated texts were run again")
    print(summary(list(have.values())))
