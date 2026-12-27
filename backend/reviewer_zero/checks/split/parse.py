"""Reads an uploaded CSV or JSONL file into two groups of texts, in memory only.

Error messages name row numbers and column names, never cell contents.
"""

from __future__ import annotations

import csv
import io
import json
from collections.abc import Iterator
from dataclasses import dataclass, field

import numpy as np

from reviewer_zero.core.config import SplitConfig

TEXT_NAMES = ("text", "texts", "content", "snippet", "passage", "document", "input", "prompt")
MEMBER_NAMES = ("member", "is_member", "ismember", "membership", "members", "label")
YES = {"1", "1.0", "true", "yes", "y", "t", "member", "members", "in"}
NO = {
    "0",
    "0.0",
    "false",
    "no",
    "n",
    "f",
    "non-member",
    "nonmember",
    "non_member",
    "non member",
    "nonmembers",
    "non-members",
    "out",
}
MAX_LINE_CHARS = 2_000_000  # of JSON; crafted longer lines unpack to a multiple of their size
MAX_COLUMNS = 1000


class UploadError(ValueError):
    """The file cannot be used. The message is safe to show."""


@dataclass
class Split:
    members: list[str] = field(repr=False)
    nonmembers: list[str] = field(repr=False)
    n_members_total: int
    n_nonmembers_total: int
    n_empty: int
    n_repeated: int  # extra copies left out
    n_in_both: int  # distinct texts found among members and non-members
    n_cut: int  # texts longer than the character limit


def parse_split(
    raw: bytes, cfg: SplitConfig, text_column: str = "", member_column: str = ""
) -> Split:
    if not raw.strip():
        raise UploadError("The file is empty.")
    try:
        content = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise UploadError("The file is not UTF-8 text. Save it as UTF-8 and try again.") from None
    if content.lstrip()[:1] == "[":
        raise UploadError(
            "This looks like one JSON list. Save it as JSONL, with one JSON object per line."
        )
    rows = _jsonl_rows(content) if content.lstrip()[:1] == "{" else _csv_rows(content)

    groups: tuple[list[str], list[str]] = ([], [])
    order: list[bool] = []  # member flag of every kept row, in file order
    n_empty = 0
    text_key = member_key = None
    for number, row in rows:
        if text_key is None:
            text_key = _pick(row, text_column, TEXT_NAMES, "text")
            member_key = _pick(row, member_column, MEMBER_NAMES, "member")
            if text_key == member_key:
                raise UploadError("The text column and the member column must be different.")
        text, member = row.get(text_key), row.get(member_key)
        if text is None or (isinstance(text, str) and not text.strip()):
            n_empty += 1
            continue
        if not isinstance(text, str):
            raise UploadError(f"Row {number}: the text column does not contain text.")
        flag = _is_member(member, number)
        groups[flag].append(text)
        order.append(flag)

    n_in_both = len(set(groups[0]) & set(groups[1]))
    n_read = len(groups[0]) + len(groups[1])
    nonmembers, members = _without_copies(groups, order)
    low = min(len(members), len(nonmembers))
    if low < cfg.min_per_group:
        raise UploadError(
            f"Found {len(members)} different members and {len(nonmembers)} different non-members. "
            f"The check needs at least {cfg.min_per_group} texts in each group."
        )
    totals = len(members), len(nonmembers)
    rng = np.random.default_rng(0)
    members, nonmembers = (_sample(g, cfg.max_per_group, rng) for g in (members, nonmembers))
    n_cut = sum(len(t) > cfg.max_chars for g in (members, nonmembers) for t in g)
    return Split(
        members=[t[: cfg.max_chars] for t in members],
        nonmembers=[t[: cfg.max_chars] for t in nonmembers],
        n_members_total=totals[0],
        n_nonmembers_total=totals[1],
        n_empty=n_empty,
        n_repeated=n_read - sum(totals),
        n_in_both=n_in_both,
        n_cut=n_cut,
    )


def _without_copies(
    groups: tuple[list[str], list[str]], order: list[bool]
) -> tuple[list[str], list[str]]:
    """Keeps the first copy of every text, in whichever group it comes first.

    A copy in the training and the test part of a fold would be recognised, not classified. The
    rule ignores the labels apart from file order, so it cannot create a difference itself.
    """
    seen: set[str] = set()
    out: tuple[list[str], list[str]] = ([], [])
    rows = (iter(groups[0]), iter(groups[1]))
    for flag in order:
        text = next(rows[flag])
        if text not in seen:
            seen.add(text)
            out[flag].append(text)
    return out


def _sample(texts: list[str], cap: int, rng: np.random.Generator) -> list[str]:
    if len(texts) <= cap:
        return texts
    return [texts[i] for i in rng.choice(len(texts), cap, replace=False)]


def _jsonl_rows(content: str) -> Iterator[tuple[int, dict]]:
    # split on "\n" only: str.splitlines also breaks on characters that are legal inside JSON
    for number, line in enumerate(content.split("\n"), 1):
        if not line.strip():
            continue
        if len(line) > MAX_LINE_CHARS:
            raise UploadError(f"Line {number} is longer than {MAX_LINE_CHARS:,} characters.")
        try:
            row = json.loads(line)
        except (ValueError, RecursionError):
            raise UploadError(f"Line {number} is not valid JSON.") from None
        if not isinstance(row, dict):
            raise UploadError(f"Line {number} is not a JSON object with named fields.")
        yield number, row


def _csv_rows(content: str) -> Iterator[tuple[int, dict]]:
    csv.field_size_limit(10_000_000)
    head = content.split("\n", 1)[0]
    delimiter = max(",;\t", key=head.count)
    if head.count(delimiter) >= MAX_COLUMNS:
        raise UploadError(f"The file has more than {MAX_COLUMNS} columns.")
    reader = csv.reader(io.StringIO(content, newline=""), delimiter=delimiter, strict=True)
    try:
        header = [h.strip() for h in next(reader)]
        if len(set(header)) != len(header):
            raise UploadError("Two columns have the same name.")
        for number, cells in enumerate(reader, 2):
            if not cells:
                continue
            if len(cells) != len(header):
                raise UploadError(
                    f"Row {number} has {len(cells)} columns, but the header has {len(header)}. "
                    "Texts that contain the separator or line breaks need quotes around them."
                )
            yield number, dict(zip(header, cells, strict=True))
    except csv.Error:
        raise UploadError(
            f"The CSV file breaks near line {reader.line_num}. Check the quotes there."
        ) from None


def _pick(row: dict, wanted: str, names: tuple[str, ...], kind: str) -> str:
    """The column to use: the one named by the user, else a common name."""
    by_name = {str(k).strip().lower(): k for k in row}
    if wanted.strip():
        if (key := by_name.get(wanted.strip().lower())) is not None:
            return key
        raise UploadError(f"The file has no column with the name you gave for the {kind} column.")
    for name in names:
        if name in by_name:
            return by_name[name]
    raise UploadError(
        f'No {kind} column found. Name it "{names[0]}" in the file, or enter its name above.'
    )


def _is_member(value: object, number: int) -> bool:
    key = str(value).strip().lower()
    if key in YES:
        return True
    if key in NO:
        return False
    raise UploadError(
        f"Row {number}: the member column must be yes or no (also accepted: true/false, 1/0)."
    )
