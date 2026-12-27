"""Full texts of papers: download, read, and a cache by paper ID only.

The cache holds passages of public papers. It never says who asked or for which idea.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import asdict
from pathlib import Path

import httpx

from reviewer_zero.checks.novelty.judge import ReadPaper
from reviewer_zero.checks.novelty.latex import NoLatex, Passage, read_paper
from reviewer_zero.checks.novelty.search import ArxivPace, Paper, SearchError, get

logger = logging.getLogger(__name__)

VERSION = "v1"  # raise it when reading or scanning changes, or old passages stay in use
MAX_CACHED = 1500
MAX_DOWNLOAD = 60_000_000


class PaperReader:
    def __init__(self, http: httpx.Client, pace: ArxivPace, base_url: str, folder: Path) -> None:
        self._http, self._pace, self._url = http, pace, base_url
        self._folder = folder / f"papers-{VERSION}"
        self._folder.mkdir(parents=True, exist_ok=True)

    def read(self, paper: Paper) -> ReadPaper:
        """The abstract, then the full text if arXiv has its LaTeX source."""
        abstract = [Passage("Abstract", paper.abstract)] if paper.abstract else []
        body = self._body(paper.arxiv_id) if paper.arxiv_id else []
        body = [p for p in body if p.section != "Abstract"] if abstract else body
        return ReadPaper(paper, abstract + body, bool(body))

    def _body(self, arxiv_id: str) -> list[Passage]:
        path = self._folder / (re.sub(r"[^\w.\-]", "_", arxiv_id) + ".json")
        if path.exists():
            return [Passage(**p) for p in json.loads(path.read_text("utf-8"))]
        try:
            with self._pace:
                eprint = get(self._http, f"{self._url}/{arxiv_id}", None, MAX_DOWNLOAD)
            passages = read_paper(eprint)
        except SearchError as exc:  # maybe only for now, so this is not cached
            logger.warning("paper not downloaded: %s", exc)
            return []
        except NoLatex:
            passages = []
        except Exception as exc:  # broken sources fail in many ways
            logger.warning("paper not readable", exc_info=exc)
            passages = []
        self._keep(path, passages)
        return passages

    def _keep(self, path: Path, passages: list[Passage]) -> None:
        try:
            part = path.with_suffix(".part")
            part.write_text(json.dumps([asdict(p) for p in passages]), "utf-8")
            part.replace(path)
            cached = sorted(self._folder.glob("*.json"), key=lambda p: p.stat().st_mtime)
            for old in cached[:-MAX_CACHED]:
                old.unlink(missing_ok=True)
        except OSError as exc:  # a full disk must not cost the visitor the result
            logger.warning("paper not cached: %s", type(exc).__name__)
