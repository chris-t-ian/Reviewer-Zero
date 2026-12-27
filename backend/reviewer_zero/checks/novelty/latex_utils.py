"""Small, dependency-free helpers for scanning raw LaTeX source. Copied from the old planner.

These work on character offsets so that callers (parser, injection scanner) can map
positions back to the original files. They are deliberately tolerant: arXiv sources
are frequently unbalanced or use odd constructs, so helpers return ``None`` instead of raising.
"""

from __future__ import annotations

import re
from functools import lru_cache

# A '%' starts a comment unless escaped by an odd number of backslashes (\% is a literal).
_COMMENT_RE = re.compile(r"(?<!\\)((?:\\\\)*)%[^\n]*")

# \begin{comment}...\end{comment} (comment/verbatim packages) is not typeset either.
COMMENT_ENV_RE = re.compile(r"\\begin\s*\{comment\}.*?(?:\\end\s*\{comment\}|\Z)", re.S)


def _percent_spans(text: str) -> list[tuple[int, int]]:
    return [(m.start() + len(m.group(1)), m.end()) for m in _COMMENT_RE.finditer(text)]


def blank(text: str, spans: list[tuple[int, int]]) -> str:
    """Replace ``spans`` with spaces, keeping newlines so offsets and lines stay valid."""
    if not spans:
        return text
    parts: list[str] = []
    last = 0
    for start, end in spans:
        if start < last:
            continue
        parts.append(text[last:start])
        parts.append(re.sub(r"[^\n]", " ", text[start:end]))
        last = end
    parts.append(text[last:])
    return "".join(parts)


def comment_spans(text: str) -> list[tuple[int, int]]:
    """Spans of ``%`` comments (start at the '%') and ``comment`` environments."""
    spans = _percent_spans(text)
    without_percent = blank(text, spans)
    spans += [(m.start(), m.end()) for m in COMMENT_ENV_RE.finditer(without_percent)]
    return sorted(spans)


def mask_comments(text: str) -> str:
    """Blank out comments with spaces, keeping all offsets and newlines intact."""
    return blank(text, comment_spans(text))


@lru_cache(maxsize=32)
def _pairs(text: str) -> dict[int, int]:
    """Every '{' that is closed, with its '}'. One pass, so unclosed groups cost nothing extra."""
    pairs, open_ = {}, []
    for m in re.finditer(r"\\.|[{}]", text, re.S):
        if m[0] == "{":
            open_.append(m.start())
        elif m[0] == "}" and open_:
            pairs[open_.pop()] = m.start()
    return pairs


def match_brace(text: str, open_idx: int) -> int | None:
    """Given ``text[open_idx] == '{'``, return the index of the matching '}' (or None)."""
    return _pairs(text).get(open_idx)


def skip_ws(text: str, i: int) -> int:
    while i < len(text) and text[i] in " \t\r\n":
        i += 1
    return i


def read_group(text: str, i: int) -> tuple[int, int, int] | None:
    """Read one mandatory argument starting at ``i`` (whitespace allowed before it).

    Returns ``(content_start, content_end, next_index)``. A braced group yields its inner
    content; an unbraced argument is a single control sequence or character.
    """
    i = skip_ws(text, i)
    if i >= len(text):
        return None
    if text[i] == "{":
        close = match_brace(text, i)
        if close is None:
            return None
        return i + 1, close, close + 1
    if text[i] == "\\":
        m = re.compile(r"\\(?:[a-zA-Z@]+|.)").match(text, i)
        if m:
            return m.start(), m.end(), m.end()
    if text[i] in "}%":
        return None
    return i, i + 1, i + 1


def read_optional(text: str, i: int) -> tuple[int, int, int] | None:
    """Read an optional ``[...]`` argument at ``i``; returns (start, end, next) or None."""
    j = skip_ws(text, i)
    if j >= len(text) or text[j] != "[":
        return None
    depth = 0
    k = j
    end = min(len(text), j + 2000)
    while k < end:
        c = text[k]
        if c == "\\":
            k += 2
            continue
        if c in "[{":
            depth += 1
        elif c in "]}":
            depth -= 1
            if depth == 0:
                return j + 1, k, k + 1
        k += 1
    return None


def enclosing_group_end(text: str, i: int) -> int:
    """Index where the group around position ``i`` closes: the first unmatched '}' or ``\\end{``,
    or the end of the text. The scope of declarations like ``\\color{white}``."""
    depth = 0
    for m in re.compile(r"\\(?:(begin|end)\s*\{|.)|[{}]", re.S).finditer(text, i):
        if m[1] or m[0] in "{}":
            depth += 1 if m[1] == "begin" or m[0] == "{" else -1
            if depth < 0:
                return m.start()
            if m[1]:  # the name in braces
                depth += 1
    return len(text)
