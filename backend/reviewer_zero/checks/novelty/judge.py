"""The model compares each paper with the idea and quotes it. Code checks the quotes and derives the
verdict with the rule behind the benchmark labels (benchmarks/novelty/test.yaml of the old planner):
4 of 4 points is "already done", 3 of 4 "partially done", fewer is no match. "Already done" also
needs that the model finds nothing missing."""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from reviewer_zero.checks.novelty.latex import Passage
from reviewer_zero.checks.novelty.search import Paper
from reviewer_zero.checks.novelty.steps import _Strict, prompt
from reviewer_zero.core.llm import LLMClient, RunBudget
from reviewer_zero.core.text import data_block, new_boundary, quote_in

PASSAGES_PER_PAPER = 10
MIN_QUOTE = 30
POINTS = ("method", "access", "target", "measured")


@dataclass(frozen=True)
class ReadPaper:
    paper: Paper
    passages: list[Passage]  # the abstract comes first
    full_text: bool
    withheld: int = 0  # parts kept from the model


class Idea(_Strict):
    method: str = Field(max_length=300)
    access: str = Field(max_length=300)
    target: str = Field(max_length=300)
    measured: str = Field(max_length=300)
    parts: list[Annotated[str, StringConstraints(max_length=200)]] = Field(
        max_length=6, description="Everything an experiment must have to answer the idea"
    )


class Point(_Strict):
    comparison: str = Field(max_length=400)
    same: bool


class Quote(_Strict):
    passage: str = Field(max_length=10, description='ID of the passage, such as "2.5"')
    text: str = Field(max_length=800)


class Comparison(_Strict):
    paper: int = Field(description="Number of the paper")
    change: str = Field(
        max_length=500,
        description="What would have to change in the paper so that it answers the idea",
    )
    missing: list[Annotated[str, StringConstraints(max_length=200)]] = Field(
        max_length=6, description="Parts of the idea that the paper does not have. Empty if none"
    )
    method: Point
    access: Point
    target: Point
    measured: Point
    relation: Literal["answers", "part", "topic"]
    open: str = Field(max_length=400)
    quotes: list[Quote] = Field(max_length=4)


class Judgement(_Strict):
    idea: Idea
    papers: list[Comparison] = Field(max_length=4)


@dataclass(frozen=True)
class Reviewed:
    """One paper with the parts of the comparison that survived the checks."""

    read: ReadPaper
    comparison: Comparison
    quotes: list[tuple[str, str]] = field(default_factory=list)  # (section, text), all verified

    @property
    def same(self) -> list[str]:
        return [p for p in POINTS if getattr(self.comparison, p).same]

    @property
    def level(self) -> int:
        """2: all four points and nothing missing. 1: at least three points. 0: fewer."""
        c = self.comparison
        if len(self.same) < 3:
            return 0
        return 2 if c.relation == "answers" and not c.missing and len(self.same) == 4 else 1


def _words(text: str) -> list[str]:
    # A crude stem, so that "attacks" and "attack", "poisoned" and "poisoning" match.
    return [re.sub(r"(?:ing|ed|es|s)$", "", w) for w in re.findall(r"[a-z0-9][a-z0-9\-]+", text)]


def choose_passages(read: ReadPaper, idea: str, queries: list[str]) -> list[tuple[str, Passage]]:
    """The abstract and the passages with the best BM25 score for idea and queries, in the order
    of the paper. Each comes with the number that is part of its ID."""
    numbered = [(str(i), p) for i, p in enumerate(read.passages, 1)]
    rest = numbered[1:]
    docs = [Counter(_words(f"{p.section} {p.text}".lower())) for _, p in rest]
    df = Counter(w for d in docs for w in d)
    mean = sum(map(Counter.total, docs)) / len(docs) if docs else 1
    # Words of the idea count once, words that several queries share count more.
    wanted = Counter(w for text in (idea, *queries) for w in set(_words(text.lower())))

    def score(doc: Counter[str]) -> float:
        return sum(
            min(weight, 3)
            * math.log(1 + (len(docs) - df[w] + 0.5) / (df[w] + 0.5))
            * (doc[w] * 2.5 / (doc[w] + 1.5 * (0.25 + 0.75 * doc.total() / mean)))
            for w, weight in wanted.items()
            if len(w) > 2 and w in doc
        )

    best = sorted(range(len(rest)), key=lambda i: -score(docs[i]))[: PASSAGES_PER_PAPER - 1]
    return [*numbered[:1], *(rest[i] for i in sorted(best))]


def order(r: Reviewed) -> tuple[int, bool, int]:
    return -r.level, not r.quotes, -len(r.same)


def judge(
    llm: LLMClient, budget: RunBudget, idea: str, queries: list[str], reads: list[ReadPaper]
) -> list[Reviewed]:
    """The comparison of every paper, best match first. Papers the model left out are asked for
    once more, so the answer can still be shorter than `reads`."""
    reviewed: dict[int, Reviewed] = {}
    for _ in range(2):
        missing = [n for n in range(len(reads)) if n not in reviewed]
        if not missing:
            break
        found = _ask(llm, budget, idea, queries, [reads[n] for n in missing])
        reviewed |= {missing[k]: r for k, r in found.items()}
    return sorted(reviewed.values(), key=order)


def _ask(
    llm: LLMClient, budget: RunBudget, idea: str, queries: list[str], reads: list[ReadPaper]
) -> dict[int, Reviewed]:
    shown: dict[str, Passage] = {}
    blocks = []
    for n, read in enumerate(reads, 1):
        parts = [f"PAPER {n}: {read.paper.model_title} ({read.paper.year or 'no year'})"]
        for i, passage in choose_passages(read, idea, queries):
            shown[f"{n}.{i}"] = passage
            parts.append(f"[passage {n}.{i}, section: {passage.section}]\n{passage.text}")
        blocks.append("\n\n".join(parts))
    boundary = new_boundary()
    user = "\n\n".join(
        [data_block(boundary, "idea", idea), *(data_block(boundary, "paper", b) for b in blocks)]
    )
    answer = llm.structured("judge", Judgement, prompt("judge"), user, budget, max_tokens=4000)
    found: dict[int, Reviewed] = {}
    for c in answer.papers:
        if not 1 <= c.paper <= len(reads) or c.paper - 1 in found:
            continue
        own = {k: p for k, p in shown.items() if k.startswith(f"{c.paper}.")}
        quotes = [q for quote in c.quotes if (q := _verified(quote, own))]
        found[c.paper - 1] = Reviewed(reads[c.paper - 1], c, list(dict.fromkeys(quotes)))
    return found


def _verified(quote: Quote, passages: dict[str, Passage]) -> tuple[str, str] | None:
    """Section and text if the quote is in this paper word for word. A wrong passage number is
    corrected, since the text itself proves where it is from."""
    if len(quote.text) < MIN_QUOTE:
        return None
    order = sorted(passages, key=lambda k: k != quote.passage)
    return next(
        (
            (passages[k].section, quote.text)
            for k in order
            if quote_in(quote.text, passages[k].text)
        ),
        None,
    )
