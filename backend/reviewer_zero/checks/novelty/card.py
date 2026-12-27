"""The novelty check's result card. Verdict, sentences and numbers are written by code; the model
wrote the comparisons, and every quote was found word for word in the paper."""

from __future__ import annotations

import re

from reviewer_zero.checks.novelty.flow import NoveltyResult, Verdict, verdict_of
from reviewer_zero.checks.novelty.judge import POINTS, Reviewed
from reviewer_zero.core.cards import (
    ComparedPaper,
    ComparedPoint,
    NextStep,
    Number,
    PaperEvidence,
    PaperQuote,
    QueryEvidence,
    ResultCard,
    Status,
)

SHOWN = 3
_STATUS: dict[Verdict, Status] = {
    "done": "fail",
    "partial": "warning",
    "nothing": "ok",
    "unsure": "unsure",
}
_NAMES = {"method": "Method", "access": "Access", "target": "Target", "measured": "Measurement"}
_NEXT = {
    "done": NextStep(
        title="Read it, then replicate or vary it",
        text="A replication on your own setup is a fair project. It also shows you what the paper "
        "leaves open.",
    ),
    "partial": NextStep(
        title="Test the open part",
        text="Read the closest paper first. Then plan an experiment for the part it leaves open.",
    ),
    "nothing": NextStep(
        title="Read the closest papers, then plan",
        text="Check them and their references yourself before you claim that nobody has done this.",
    ),
    "unsure": NextStep(
        title="Look at these papers yourself",
        text="Or change the search queries below and search again.",
    ),
}


def _n(n: int, word: str) -> str:
    return f"{n:,} {word}{'' if n == 1 else 's'}"


def _texts(result: NoveltyResult) -> tuple[str, str]:
    n = _n(len(result.looked_at), "paper")
    best = result.reviewed[0] if result.reviewed else None
    title = f"“{best.read.paper.title}”" if best else ""
    if result.verdict == "done":
        return "This has been done before.", (
            f"{title} covers all four points of your idea: method, access, target and measurement."
        )
    if result.verdict == "partial":
        differs = [_NAMES[p].lower() for p in POINTS if p not in best.same]
        rest = (
            f"What differs: {' and '.join(differs)}."
            if differs
            else f"But it does not show this: {'; '.join(best.comparison.missing)}."
            if best.comparison.missing
            else "But the model that compared them sees a difference that matters. Read the paper "
            "to judge this yourself."
        )
        return "Part of this has been done.", (
            f"{title} covers {len(best.same)} of the four points of your idea. {rest}"
        )
    if result.verdict == "nothing":
        return f"We found nothing like this among {n}.", (
            f"A model read their abstracts. We compared the "
            f"{_n(len(result.reviewed), 'closest paper')} with your idea on "
            "method, access, target and measurement. None covers more than two of these four "
            "points. This does not prove that the idea is new."
        )
    if verdict_of(result.reviewed) == "nothing":
        why = (
            f"{' and '.join(sorted(result.silent))} did not answer most of the searches"
            if result.silent
            else f"{_n(result.skipped, 'close paper')} could not be compared"
        )
        return "We are not sure whether this has been done.", (
            f"The papers we compared do not cover your idea, but {why}. That is too little to say "
            "that we found nothing."
        )
    if best:
        return "We are not sure whether this has been done.", (
            f"{title} may cover your idea, but we could not verify a quote from it that shows this."
        )
    return "We are not sure whether this has been done.", (
        "The searches found no paper that we could compare with your idea."
    )


def _paper(r: Reviewed) -> ComparedPaper:
    paper, names = r.read.paper, r.read.paper.authors
    return ComparedPaper(
        title=paper.title,
        year=paper.year,
        authors=f"{names[0]} et al." if len(names) > 2 else " and ".join(names),
        title_withheld=paper.model_title != paper.title,
        url=paper.url,
        full_text=r.read.full_text,
        points=[
            ComparedPoint(name=_NAMES[p], same=point.same, text=point.comparison)
            for p in POINTS
            if (point := getattr(r.comparison, p))
        ]
        if r.quotes
        else [],
        open=r.comparison.open if r.quotes else "",
        quotes=[
            PaperQuote(section=s, text=re.sub(r"\$([\d.,\s]+)\$", r"\1", t)) for s, t in r.quotes
        ],
    )


def novelty_card(result: NoveltyResult, warnings: list[str] | None = None) -> ResultCard:
    verdict, detail = _texts(result)
    shown = result.reviewed[:SHOWN]
    full = sum(r.read.full_text for r in result.reviewed)
    compared = len(result.reviewed)
    warnings = list(warnings or [])
    if result.failed:
        warnings.append(
            f"{' and '.join(sorted(result.failed))} did not answer every search, so papers may be "
            "missing."
        )
    if full < compared:
        warnings.append(
            f"For {_n(compared - full, 'paper')} we could only read the abstract, because we "
            "could not get or read its LaTeX source from arXiv."
        )
    if withheld := sum(r.read.withheld > 0 for r in result.reviewed):
        warnings.append(
            f"Parts of {_n(withheld, 'paper')} read like instructions to a language model, so the "
            "model did not see them."
        )
    return ResultCard(
        check="novelty",
        status=_STATUS[result.verdict],
        verdict=verdict,
        detail=detail,
        numbers=[
            Number(
                label="Papers found",
                value=f"{len(result.found):,}",
                note=f"with {_n(len(result.queries), 'query')}".replace("querys", "queries"),
            ),
            Number(label="Papers compared", value=str(compared), note=f"{full} in full text"),
            Number(
                label="Best match",
                value=f"{max((len(r.same) for r in result.reviewed), default=0)} of 4",
                note="points of your idea",
            ),
        ],
        evidence=[
            *([PaperEvidence(papers=[_paper(r) for r in shown])] if shown else []),
            QueryEvidence(queries=result.last_queries),
        ],
        warnings=warnings,
        next_step=_NEXT[result.verdict],
    )
