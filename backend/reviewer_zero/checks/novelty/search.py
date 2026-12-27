"""arXiv and OpenAlex search. Queries come from ideas, so they are never logged or stored.

arXiv allows one request every 3 seconds on one connection, for the whole app
(https://info.arxiv.org/help/api/tou.html). Every arXiv request goes through `ArxivPace`.
"""

from __future__ import annotations

import logging
import re
import threading
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from typing import Any
from xml.etree import ElementTree as ET

import httpx

from reviewer_zero.core.text import (
    WITHHELD_TITLE,
    addresses_a_model,
    clean_text,
    without_injections,
)

logger = logging.getLogger(__name__)

ATOM, ARXIV = "{http://www.w3.org/2005/Atom}", "{http://arxiv.org/schemas/atom}"
_ARXIV_ID = re.compile(r"(\d{4}\.\d{4,5}|[a-z\-]+(?:\.[A-Z]{2})?/\d{7})(?:v\d+)?(?:\.pdf)?$")
_ARXIV_DOI = re.compile(r"10\.48550/arxiv\.(.+)$", re.I)
# Words with a meaning in arXiv's query syntax, and words that only narrow an AND query.
_DROP = {"and", "or", "andnot", "not", "to", "the", "a", "an", "of", "for", "in", "on", "with",
         "by", "from"}  # fmt: skip
MAX_TERMS = 8


class SearchError(Exception):
    """A source did not answer. The message never contains a query."""


@dataclass(frozen=True)
class Paper:
    ids: tuple[str, ...]  # "arxiv:2112.03570", "doi:...", "openalex:W..."
    title: str
    abstract: str
    year: int | None
    authors: tuple[str, ...]
    url: str
    withheld: int = 0  # parts that read like instructions to a model

    @property
    def model_title(self) -> str:
        """What a model gets to see. Papers about prompt injection quote it in their titles."""
        return WITHHELD_TITLE if addresses_a_model(self.title) else self.title

    @property
    def id(self) -> str:
        return self.ids[0]

    @property
    def arxiv_id(self) -> str | None:
        return next((i[6:] for i in self.ids if i.startswith("arxiv:")), None)

    @property
    def title_key(self) -> str:
        return re.sub(r"\W+", "", self.title).casefold()


class ArxivPace:
    """One arXiv request at a time, and at least `interval_s` between them."""

    def __init__(
        self,
        interval_s: float = 3.0,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._interval, self._clock, self._sleep = interval_s, clock, sleep
        self._next = 0.0
        self._lock = threading.Lock()

    def __enter__(self) -> None:
        self._lock.acquire()
        if (wait := self._next - self._clock()) > 0:
            self._sleep(wait)

    def __exit__(self, *exc: object) -> None:
        self._next = self._clock() + self._interval
        self._lock.release()


def get(
    http: httpx.Client,
    url: str,
    params: dict[str, Any] | None,
    max_bytes: int,
    max_seconds: float = 25.0,
) -> bytes:
    """One GET with a limit on size and total time. Errors carry no URL: it contains the query."""
    end = time.monotonic() + max_seconds
    try:
        with http.stream("GET", url, params=params) as reply:
            if reply.status_code != 200:
                raise SearchError(f"HTTP {reply.status_code}")
            body = bytearray()
            for part in reply.iter_bytes():
                body += part
                if len(body) > max_bytes:
                    raise SearchError("reply too large")
                if time.monotonic() > end:
                    raise SearchError("reply too slow")
            return bytes(body)
    except httpx.HTTPError as exc:
        raise SearchError(type(exc).__name__) from None


def terms(query: str) -> list[str]:
    words = (w.lower() for w in re.findall(r"[A-Za-z0-9][A-Za-z0-9\-]*", query))
    return list(dict.fromkeys(w for w in words if w not in _DROP))[:MAX_TERMS]


class Arxiv:
    def __init__(self, http: httpx.Client, pace: ArxivPace, base_url: str, n: int) -> None:
        self._http, self.pace, self._url, self._n = http, pace, base_url, n

    def search(self, query: str) -> list[Paper]:
        """Papers with all words. Asking for any word ranked the right papers lower in all
        measurements (evals/try_search.py), and OpenAlex already matches loosely."""
        if not (words := terms(query)):
            return []
        params = {
            "search_query": " AND ".join(f"all:{w}" for w in words),
            "max_results": self._n,
            "sortBy": "relevance",
            "sortOrder": "descending",
        }
        for last in (False, True):
            try:
                with self.pace:
                    body = get(self._http, self._url, params, 20_000_000)
                return parse_arxiv(body)
            except SearchError:
                if last:
                    raise
        raise AssertionError


class OpenAlex:
    def __init__(self, http: httpx.Client, key: str, base_url: str, n: int) -> None:
        self._http, self._key, self._url, self._n = http, key, base_url, n

    def search(self, query: str) -> list[Paper]:
        words = " ".join(re.findall(r"[\w\-]+", query))
        if not words:
            return []
        params = {"search": words, "per_page": self._n}
        if self._key:
            params["api_key"] = self._key
        return parse_openalex(get(self._http, f"{self._url}/works", params, 20_000_000))


def _text(element: ET.Element | None) -> str:
    return " ".join(element.text.split()) if element is not None and element.text else ""


def _paper(ids: list[str], title: str, abstract: str, **rest: Any) -> Paper | None:
    """Titles and abstracts are untrusted. Sentences of the abstract that address a model are
    dropped here; the title stays, because the visitor has to recognise the paper."""
    title, whole = clean_text(title)[:300], clean_text(abstract)
    if not title or not ids:
        return None
    abstract = without_injections(whole)
    withheld = int(abstract != whole) + int(addresses_a_model(title))
    return Paper(tuple(dict.fromkeys(ids)), title, abstract[:4000], withheld=withheld, **rest)


def parse_arxiv(body: bytes) -> list[Paper]:
    if b"<!DOCTYPE" in body or b"<!ENTITY" in body:  # never expand entities from the network
        raise SearchError("DTD in reply")
    try:
        root = ET.fromstring(body)
    except ET.ParseError:
        raise SearchError("reply is not XML") from None
    papers = []
    for entry in root.findall(f"{ATOM}entry"):
        raw = _text(entry.find(f"{ATOM}id"))
        if "/api/errors" in raw or not (m := _ARXIV_ID.search(raw)):
            continue
        ids = [f"arxiv:{m[1]}"]
        if doi := _text(entry.find(f"{ARXIV}doi")):
            ids.append(f"doi:{doi.lower()}")
        year = _text(entry.find(f"{ATOM}published"))[:4]
        authors = (_text(a.find(f"{ATOM}name")) for a in entry.findall(f"{ATOM}author"))
        papers.append(
            _paper(
                ids,
                _text(entry.find(f"{ATOM}title")),
                _text(entry.find(f"{ATOM}summary")),
                year=int(year) if year.isdigit() else None,
                authors=tuple(a for a in authors if a),
                url=f"https://arxiv.org/abs/{m[1]}",
            )
        )
    return [p for p in papers if p]


def _abstract(index: Any) -> str:
    """OpenAlex ships abstracts as {word: [positions]}."""
    if not isinstance(index, dict):
        return ""
    at = {i: str(w) for w, places in index.items() if isinstance(places, list) for i in places}
    return " ".join(at[i] for i in sorted(at))


def parse_openalex(body: bytes) -> list[Paper]:
    import json

    try:
        works = json.loads(body)["results"]
    except (ValueError, KeyError, TypeError):
        raise SearchError("unexpected reply") from None
    papers = []
    for work in works:
        ids = []
        doi = (work.get("doi") or "").removeprefix("https://doi.org/").lower()
        places = [work.get("primary_location"), *(work.get("locations") or [])]
        links = [p.get(k) or "" for p in places if p for k in ("landing_page_url", "pdf_url")]
        if m := _ARXIV_DOI.search(doi):
            ids.append(f"arxiv:{m[1]}")
        for link in links:
            if "arxiv.org/" in link and (m := _ARXIV_ID.search(link)):
                ids.append(f"arxiv:{m[1]}")
        if doi:
            ids.append(f"doi:{doi}")
        own = (work.get("id") or "").rsplit("/", 1)[-1]
        ids.append(f"openalex:{own}")
        arxiv = next((i[6:] for i in ids if i.startswith("arxiv:")), None)
        url = f"https://arxiv.org/abs/{arxiv}" if arxiv else f"https://openalex.org/{own}"
        if doi and not arxiv:
            url = f"https://doi.org/{doi}"
        names = ((a.get("author") or {}).get("display_name") for a in work.get("authorships") or [])
        papers.append(
            _paper(
                ids,
                work.get("title") or "",
                _abstract(work.get("abstract_inverted_index")),
                year=work.get("publication_year"),
                authors=tuple(n for n in names if n),
                url=url,
            )
        )
    return [p for p in papers if p]


def merge(lists: Iterable[list[Paper]]) -> list[Paper]:
    """One entry per paper, matched by any ID or the title. Ranked by reciprocal rank fusion:
    papers near the top of several result lists come first."""
    groups: list[list[Paper]] = []
    scores: list[float] = []
    where: dict[str, int] = {}
    for found in lists:
        for rank, paper in enumerate(found):
            keys = [
                *paper.ids,
                *([f"title:{paper.title_key}"] if len(paper.title_key) > 20 else []),
            ]
            hits = sorted({where[k] for k in keys if k in where})
            if hits:
                g = hits[0]
                for other in hits[1:]:  # this record connects groups that looked different
                    groups[g] += groups[other]
                    scores[g] += scores[other]
                    groups[other], scores[other] = [], 0.0
                    where.update({k: g for k, v in where.items() if v == other})
            else:
                g = len(groups)
                groups.append([])
                scores.append(0.0)
            groups[g].append(paper)
            scores[g] += 1 / (60 + rank)
            where.update(dict.fromkeys(keys, g))
    order = sorted((i for i, g in enumerate(groups) if g), key=lambda i: -scores[i])
    return [_joined(groups[i]) for i in order]


def _joined(records: list[Paper]) -> Paper:
    """The best record, with the IDs of all. Its own IDs come first, so link and text match."""
    best = min(records, key=lambda r: (r.arxiv_id is None, not r.abstract))
    ids = dict.fromkeys([*best.ids, *(i for r in records for i in r.ids)])
    order = ("arxiv", "doi", "openalex")
    ranked = tuple(sorted(ids, key=lambda i: order.index(i.split(":")[0])))
    if best.abstract:
        return replace(best, ids=ranked)
    fuller = max(records, key=lambda r: len(r.abstract))
    withheld = max(best.withheld, fuller.withheld)
    return replace(best, ids=ranked, abstract=fuller.abstract, withheld=withheld)
