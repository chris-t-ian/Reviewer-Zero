"""Full texts of papers: download, read, and a cache by paper ID only.

The cache holds passages of public papers. It never says who asked or for which idea.
"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path

import httpx

from reviewer_zero.checks.novelty.judge import ReadPaper
from reviewer_zero.checks.novelty.latex import Passage
from reviewer_zero.checks.novelty.read_worker import Unreadable, read_in_process
from reviewer_zero.checks.novelty.search import ArxivPace, Paper, SearchError, get

logger = logging.getLogger(__name__)

VERSION = "v2"  # raise it when reading or scanning changes, or old passages stay in use
MAX_CACHED = 1500
MAX_DOWNLOAD = 60_000_000
MAX_DOWNLOAD_S = 60.0


class PaperReader:
    def __init__(self, http: httpx.Client, pace: ArxivPace, base_url: str, folder: Path) -> None:
        self._http, self._pace, self._url = http, pace, base_url
        self._folder = folder / f"papers-{VERSION}"
        self._folder.mkdir(parents=True, exist_ok=True)

    def read(self, paper: Paper) -> ReadPaper:
        """The abstract, then the full text if arXiv has its LaTeX source."""
        abstract = [Passage("Abstract", paper.abstract)] if paper.abstract else []
        body, withheld = self._body(paper.arxiv_id) if paper.arxiv_id else ([], 0)
        body = [p for p in body if p.section != "Abstract"] if abstract else body
        return ReadPaper(paper, abstract + body, bool(body), withheld + paper.withheld)

    def _body(self, arxiv_id: str) -> tuple[list[Passage], int]:
        path = self._folder / (re.sub(r"[^\w.\-]", "_", arxiv_id) + ".json")
        if path.exists():
            known = json.loads(path.read_text("utf-8"))
            return [Passage(**p) for p in known["passages"]], known["withheld"]
        try:
            with self._pace:
                url = f"{self._url}/{arxiv_id}"
                eprint = get(self._http, url, None, MAX_DOWNLOAD, MAX_DOWNLOAD_S)
            if not _is_eprint(eprint):  # an error page with status 200
                raise SearchError("not a paper source")
            passages, withheld = read_in_process(eprint)
        except (SearchError, Unreadable) as exc:  # maybe only for now, so this is not cached
            logger.warning("paper not read: %s", exc)
            return [], 0
        self._keep(path, {"passages": passages, "withheld": withheld})
        return [Passage(**p) for p in passages], withheld

    def _keep(self, path: Path, known: dict[str, object]) -> None:
        try:
            part = path.with_suffix(".part")
            part.write_text(json.dumps(known), "utf-8")
            part.replace(path)
            cached = sorted(self._folder.glob("*.json"), key=lambda p: p.stat().st_mtime)
            for old in cached[:-MAX_CACHED]:
                old.unlink(missing_ok=True)
        except OSError as exc:  # a full disk must not cost the visitor the result
            logger.warning("paper not cached: %s", type(exc).__name__)


def _is_eprint(data: bytes) -> bool:
    """arXiv sends a gzip file, a PDF, a tar archive or plain TeX."""
    head = data[:200_000]
    return (
        head[:2] == b"\x1f\x8b"
        or head[:4] == b"%PDF"
        or head[257:262] == b"ustar"
        or (b"\\document" in head and head.lstrip()[:1] != b"<")
    )
