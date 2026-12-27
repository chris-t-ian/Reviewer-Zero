"""Has this been done? Queries, search, pick 3 papers, read them, compare, verdict by code."""

from __future__ import annotations

import logging
import os
import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import httpx

from reviewer_zero.checks.novelty.judge import ReadPaper, Reviewed, judge, order
from reviewer_zero.checks.novelty.papers import PaperReader
from reviewer_zero.checks.novelty.search import (
    Arxiv,
    ArxivPace,
    OpenAlex,
    Paper,
    SearchError,
    merge,
)
from reviewer_zero.checks.novelty.steps import MAX_LISTED, pick_papers, write_queries
from reviewer_zero.core.config import NoveltyConfig
from reviewer_zero.core.events import EventSink
from reviewer_zero.core.llm import LLMClient, RunBudget

logger = logging.getLogger(__name__)

GIVE_UP_AFTER = 2  # failed searches of one source

Verdict = Literal["done", "partial", "nothing", "unsure"]


class NoveltyCancelled(Exception):
    """The visitor went away."""


class SearchDown(Exception):
    """Neither arXiv nor OpenAlex answered."""


@dataclass(frozen=True)
class NoveltyRequest:
    idea: str = field(repr=False)
    queries: tuple[str, ...] = field(default=(), repr=False)  # edited by the visitor


@dataclass
class NoveltyResult:
    verdict: Verdict = "unsure"
    reviewed: list[Reviewed] = field(default_factory=list)  # best match first
    queries: list[str] = field(default_factory=list)
    found: dict[str, Paper] = field(default_factory=dict)
    looked_at: set[str] = field(default_factory=set)  # papers shown to the model that picks
    failed: set[str] = field(default_factory=set)  # sources with a failed search
    silent: set[str] = field(default_factory=set)  # sources that missed most searches
    last_queries: list[str] = field(default_factory=list)  # of the last round
    skipped: int = 0  # picked papers that the model did not compare


class Library:
    """The two search services and the paper reader. One per app, because of arXiv's rate rule."""

    def __init__(
        self,
        config: NoveltyConfig,
        folder: Path,
        *,
        transport: httpx.BaseTransport | None = None,
        pace: ArxivPace | None = None,
    ) -> None:
        self._http = httpx.Client(timeout=15, follow_redirects=True, transport=transport)
        self._slow = httpx.Client(timeout=60, follow_redirects=True, transport=transport)
        pace, n = pace or ArxivPace(), config.results_per_query
        self.arxiv = Arxiv(self._http, pace, config.arxiv_api, n)
        key = os.environ.get("OPENALEX_API_KEY", "")
        self.openalex = OpenAlex(self._http, key, config.openalex_api, n)
        self.reader = PaperReader(self._slow, pace, config.arxiv_source, folder)

    def close(self) -> None:
        self._http.close()
        self._slow.close()


def verdict_of(reviewed: list[Reviewed]) -> Verdict:
    """The best level of any paper. "Done" and "partial" need a verified quote from that paper."""
    best = max((r.level for r in reviewed), default=0)
    quoted = max((r.level for r in reviewed if r.quotes), default=0)
    if best > quoted or not reviewed:  # a match without proof: nothing else would be honest
        return "unsure"
    return ("nothing", "partial", "done")[quoted]


def _search(
    library: Library,
    queries: list[str],
    result: NoveltyResult,
    sink: EventSink,
    cancelled: threading.Event,
) -> list[Paper]:
    lists: list[list[Paper]] = []
    failures: Counter[str] = Counter()

    def ask(source: str, search, query: str) -> list[Paper]:
        if cancelled.is_set():  # searches that still wait must not use up the daily quota
            return []
        if failures[source] < GIVE_UP_AFTER:  # or a dead source holds the only place for minutes
            try:
                return search(query)
            except SearchError as exc:
                logger.warning("%s search failed: %s", source, exc)
        failures[source] += 1
        return []

    with ThreadPoolExecutor(4) as pool:
        others = [pool.submit(ask, "OpenAlex", library.openalex.search, q) for q in queries]
        for i, query in enumerate(queries):
            if cancelled.is_set():
                raise NoveltyCancelled
            sink.step_progress("search", i, len(queries))
            lists.append(ask("arXiv", library.arxiv.search, query))
        lists += [o.result() for o in others]
    result.failed |= set(failures)
    result.silent |= {s for s, n in failures.items() if n > len(queries) / 2}
    sink.step_progress("search", len(queries), len(queries))
    return merge(lists)


def check_novelty(
    request: NoveltyRequest,
    llm: LLMClient,
    budget: RunBudget,
    library: Library,
    sink: EventSink,
    cancelled: threading.Event,
) -> NoveltyResult:
    def step(step_id: str, name: str) -> None:
        if cancelled.is_set():
            raise NoveltyCancelled
        sink.step_started(step_id, name)

    result, idea = NoveltyResult(), request.idea
    for round_ in (1, 2):
        step("queries", "Write search queries")
        if round_ == 1 and request.queries:
            queries = list(request.queries)
        else:
            queries = write_queries(llm, budget, idea, result.queries)
        result.last_queries = queries
        result.queries = list(dict.fromkeys([*result.queries, *queries]))
        sink.queries(result.queries)

        step("search", "Search arXiv and OpenAlex")
        papers = _search(library, queries, result, sink, cancelled)
        known = {r.read.paper.id for r in result.reviewed}
        result.found |= {p.id: p for p in papers}
        if not result.found and len(result.failed) == 2:
            raise SearchDown
        papers = [p for p in papers if p.abstract and p.id not in known][:MAX_LISTED]
        result.looked_at |= {p.id for p in papers}

        step("pick", "Pick the closest papers")
        picked = pick_papers(llm, budget, idea, papers)
        reads: list[ReadPaper] = []
        step("read", "Read the closest papers")
        for i, paper in enumerate(picked):
            if cancelled.is_set():
                raise NoveltyCancelled
            sink.step_progress("read", i, len(picked))
            reads.append(library.reader.read(paper))

        step("judge", "Compare them with your idea")
        if reads:
            new = judge(llm, budget, idea, result.queries, reads)
            result.skipped += len(reads) - len(new)
            result.reviewed = sorted([*result.reviewed, *new], key=order)
        result.verdict = verdict_of(result.reviewed)
        if result.verdict == "nothing" and (result.silent or result.skipped):
            result.verdict = "unsure"  # "nothing" needs a complete search
            break
        if result.verdict != "unsure":
            break
    sink.step_finished("judge")
    return result
