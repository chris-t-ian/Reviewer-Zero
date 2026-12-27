"""Reads an arXiv LaTeX source, in memory, into plain-text passages. Based on the old planner.

Order matters: hidden text is removed from the raw LaTeX first, then the rest is converted, then
passages that address a model are dropped. Sources are untrusted: nothing is written to disk,
sizes and include depth are limited.
"""

from __future__ import annotations

import io
import logging
import posixpath
import re
import tarfile
import zlib
from dataclasses import dataclass

from pylatexenc.latex2text import LatexNodes2Text

from reviewer_zero.checks.novelty.hidden import blank_hidden
from reviewer_zero.checks.novelty.latex_utils import mask_comments, read_group, read_optional
from reviewer_zero.core.text import addresses_a_model, clean_text

logger = logging.getLogger(__name__)
logging.getLogger("pylatexenc").disabled = True  # quotes the source it cannot parse

MAX_INCLUDE_DEPTH = 20
MAX_FILE_BYTES = 5_000_000
MAX_UNPACKED_BYTES = 150_000_000
MAX_MEMBERS = 10_000
MAX_LATEX_CHARS = 800_000
PASSAGE_CHARS = 1200
MIN_PASSAGE_CHARS = 80
TEX_SUFFIXES = (".tex", ".ltx")
SUFFIXES = (*TEX_SUFFIXES, ".sty", ".cls")

_DOCCLASS_RE = re.compile(r"\\document(?:class|style)(?![a-zA-Z])")
_BEGIN_DOC_RE = re.compile(r"\\begin\s*\{document\}")
_END_DOC_RE = re.compile(r"\\end\s*\{document\}")
_INPUT_RE = re.compile(
    r"\\(?:input|include|subfile)(?![a-zA-Z])\s*(?:\{\s*([^{}]*?)\s*\}|([^\s{}\\%]+))"
)
_HEADING_RE = re.compile(r"\\(section|subsection)(?![a-zA-Z])\s*\*?\s*")
# Template-specific heading commands, e.g. \def\iccvsection{\@startsection{section}...}
# or \newcommand{\mysec}[1]{\section{#1}}.
_HEADING_ALIAS_RE = re.compile(
    r"\\(?:[gex]?def\s*\\([a-zA-Z]+)|(?:re)?newcommand\*?\s*\{?\s*\\([a-zA-Z]+)\s*\}?\s*(?:\[\d\])?)"
    r"\s*\{\s*\\(?:@startsection\s*\{\s*(section|subsection)\s*\}|(section|subsection)\*?\s*\{\s*#1)"
)
_APPENDIX_RE = re.compile(r"\\appendix(?![a-zA-Z])|\\begin\s*\{appendi(?:x|ces)\}")
_ABSTRACT_ENV_RE = re.compile(r"\\begin\s*\{abstract\}(.*?)\\end\s*\{abstract\}", re.DOTALL)
_ABSTRACT_MACRO_RE = re.compile(r"\\abstract\s*(?=\{)")
_BIB_ENV_RE = re.compile(r"\\begin\s*\{thebibliography\}.*?(?:\\end\s*\{thebibliography\}|$)", re.S)
_BIB_CMD_RE = re.compile(
    r"\\(?:bibliography|bibliographystyle|nobibliography|addbibresource)\s*\{[^{}]*\}"
    r"|\\printbibliography(?![a-zA-Z])(?:\s*\[[^\]]*\])?"
)
_REFERENCES_TITLE_RE = re.compile(r"^\s*(references?|bibliography|literature cited)\s*$", re.I)
_SIMPLE_DEF_RE = re.compile(
    r"\\(?:re)?newcommand\*?\s*\{?\s*\\([a-zA-Z]+)\s*\}?\s*(?=\{)|\\def\s*\\([a-zA-Z]+)\s*(?=\{)"
)
_HREF_RE = re.compile(r"\\href(?![a-zA-Z])")
_CONTROL_WORD_RE = re.compile(r"\\([a-zA-Z]+)(?![a-zA-Z])")

# Front-matter macros whose arguments are metadata (title, authors, ...), not body text.
_FRONT_MATTER_MACROS = (
    "title",
    "author",
    "affiliation",
    "affil",
    "institute",
    "institution",
    "address",
    "email",
    "thanks",
    "date",
    "keywords",
    "icmltitle",
    "icmlauthor",
    "icmlaffiliation",
    "icmlcorrespondingauthor",
    "icmlkeywords",
    "ccsdesc",
    "orcid",
    "authornote",
    "IEEEauthorblockN",
    "IEEEauthorblockA",
)
_FRONT_MATTER_ENVS = ("CCSXML", "icmlauthorlist", "IEEEkeywords", "keywords")


class NoLatex(Exception):
    """The paper has no readable LaTeX source, for example because only a PDF was submitted."""


@dataclass(frozen=True)
class Passage:
    section: str
    text: str


def unpack(data: bytes) -> dict[str, str]:
    """The TeX files of an e-print by path. Handles a gzipped tarball and a single gzipped file."""
    if data[:2] == b"\x1f\x8b":
        stream = zlib.decompressobj(wbits=16 + zlib.MAX_WBITS)
        try:
            data = stream.decompress(data, MAX_UNPACKED_BYTES)
        except zlib.error:
            raise NoLatex("corrupt archive") from None
        if stream.unconsumed_tail:
            raise NoLatex("archive too large")
    if data.startswith(b"%PDF"):
        raise NoLatex("PDF only")
    files: dict[str, str] = {}
    try:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as tar:
            for i, member in enumerate(tar):
                if i >= MAX_MEMBERS:
                    raise NoLatex("too many files")
                name = posixpath.normpath(member.name)
                if member.isfile() and name.lower().endswith(SUFFIXES):
                    files[name] = _decode(tar.extractfile(member).read(MAX_FILE_BYTES))
    except tarfile.TarError:
        if not files and b"\\document" in data[:200_000]:
            files["main.tex"] = _decode(data[:MAX_FILE_BYTES])
    return files


def _decode(data: bytes) -> str:
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("latin-1")


def find_main(files: dict[str, str]) -> str:
    scored = []
    for name, text in files.items():
        masked = mask_comments(text)
        if name.lower().endswith(TEX_SUFFIXES) and _DOCCLASS_RE.search(masked):
            stem = posixpath.basename(name).rsplit(".", 1)[0].lower()
            usual = stem in {"main", "ms", "paper", "article"}
            has_body = bool(_BEGIN_DOC_RE.search(masked))
            scored.append(((has_body, usual, -name.count("/"), len(text)), name))
    if not scored:
        raise NoLatex("no main file")
    return max(scored)[1]


def flatten(files: dict[str, str], main: str) -> str:
    """The main file with its includes. Only names inside the archive can be found."""

    def resolve(name: str, current: str) -> str | None:
        name = name.strip().strip('"')
        for base in ("", posixpath.dirname(current)):
            path = posixpath.normpath(posixpath.join(base, name))
            for candidate in (path, f"{path}.tex"):
                if candidate in files and candidate.lower().endswith(TEX_SUFFIXES):
                    return candidate
        return None

    size = 0

    def visit(path: str, stack: tuple[str, ...]) -> str:
        nonlocal size
        text = files[path]
        masked = mask_comments(text)
        last, stop = 0, len(text)
        if stack and (begin := _BEGIN_DOC_RE.search(masked)):
            last = begin.end()  # an included standalone document adds only its body
            stop = end.start() if (end := _END_DOC_RE.search(masked, last)) else stop
        parts = []
        for m in _INPUT_RE.finditer(masked, last, stop):
            parts.append(text[last : m.start()])
            size += len(parts[-1])
            last = m.end()
            target = resolve(m[1] or m[2] or "", path)
            deep = len(stack) >= MAX_INCLUDE_DEPTH or size > MAX_LATEX_CHARS
            if target and target not in stack and target != path and not deep:
                parts.append(visit(target, (*stack, path)))
        parts.append(text[last:stop])
        size += len(parts[-1])
        return "".join(parts)

    return visit(main, ())[:MAX_LATEX_CHARS]


_CONVERTER = LatexNodes2Text(math_mode="verbatim")
_POST_SUBS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"<\s*g\s*r\s*a\s*p\s*h\s*i\s*c\s*s\s*>"), ""),
    (re.compile(r"<cit\.>"), "[cite]"),
    (re.compile(r"<ref>"), "[ref]"),
    (re.compile(r"^[ \t]*§(?:\.§)*[ \t]*", re.M), ""),
    # Unwrap source line breaks inside paragraphs (keep list items on their own line).
    (re.compile(r"(?<!\n)[ \t]*\n(?![ \t]*(?:\n|\* ))"), " "),
    (re.compile(r"[ \t\u00a0]+"), " "),
    (re.compile(r" *\n *"), "\n"),
    (re.compile(r"\n{3,}"), "\n\n"),
)


def collect_simple_macros(flat_masked: str) -> dict[str, str]:
    """Zero-argument ``\\newcommand``/``\\def`` macros with short, plain bodies."""
    macros: dict[str, str] = {}
    for m in _SIMPLE_DEF_RE.finditer(flat_masked):
        name = m.group(1) or m.group(2)
        group = read_group(flat_masked, m.end())
        if not name or group is None:
            continue
        body = flat_masked[group[0] : group[1]]
        if "#" in body or len(body) > 200 or "\n\n" in body:
            continue
        macros[name] = re.sub(r"\\xspace(?![a-zA-Z])", "", body).strip()
    return macros


def expand_macros(latex: str, macros: dict[str, str], passes: int = 2) -> str:
    if not macros:
        return latex
    for _ in range(passes):
        changed = False

        def repl(m: re.Match[str]) -> str:
            nonlocal changed
            body = macros.get(m.group(1))
            if body is None:
                return m.group(0)
            changed = True
            return body

        latex = _CONTROL_WORD_RE.sub(repl, latex)
        if not changed:
            break
    return latex


def _remove_bibliography(latex: str) -> str:
    return _BIB_CMD_RE.sub("", _BIB_ENV_RE.sub("", latex))


def _remove_macro_with_args(latex: str, names: tuple[str, ...]) -> str:
    pattern = re.compile(r"\\(" + "|".join(names) + r")(?![a-zA-Z])\*?")
    out: list[str] = []
    last = 0
    for m in pattern.finditer(latex):
        if m.start() < last:
            continue
        i = m.end()
        opt = read_optional(latex, i)
        if opt:
            i = opt[2]
        grp = read_group(latex, i)
        if grp is None or latex[grp[0] - 1 : grp[0]] != "{":
            continue
        out.append(latex[last : m.start()])
        last = grp[2]
    out.append(latex[last:])
    return "".join(out)


def _remove_envs(latex: str, envs: tuple[str, ...]) -> str:
    for env in envs:
        latex = re.sub(
            r"\\begin\s*\{" + re.escape(env) + r"\}.*?\\end\s*\{" + re.escape(env) + r"\}",
            "",
            latex,
            flags=re.S,
        )
    return latex


def _crude_strip(latex: str) -> str:
    text = re.sub(r"(?<!\\)%[^\n]*", "", latex)
    text = re.sub(r"\\[a-zA-Z@]+\*?", " ", text)
    return re.sub(r"[{}]", "", text)


def _rewrite_href(latex: str) -> str:
    """``\\href{url}{text}`` -> ``text`` (pylatexenc 2.11 crashes on \\href)."""
    out: list[str] = []
    last = 0
    for m in _HREF_RE.finditer(latex):
        if m.start() < last:
            continue
        url = read_group(latex, m.end())
        label = read_group(latex, url[2]) if url else None
        if not (url and label):
            continue
        out.append(latex[last : m.start()])
        out.append("{" + latex[label[0] : label[1]] + "}")
        last = label[2]
    out.append(latex[last:])
    return "".join(out)


def _convert(latex: str) -> str:
    try:
        return _CONVERTER.latex_to_text(latex)
    except Exception as exc:  # pylatexenc can fail on exotic input (incl. RecursionError)
        logger.debug("pylatexenc failed (%s)", type(exc).__name__)
    # Retry paragraph by paragraph so one bad construct only degrades its own paragraph.
    parts: list[str] = []
    for para in re.split(r"\n\s*\n", latex):
        try:
            parts.append(_CONVERTER.latex_to_text(para))
        except Exception as exc:
            logger.warning("pylatexenc failed (%s); crude stripping", type(exc).__name__)
            parts.append(_crude_strip(para))
    return "\n\n".join(parts)


def latex_to_text(latex: str, macros: dict[str, str]) -> str:
    """Plain text; math stays as inline LaTeX."""
    text = _convert(_rewrite_href(_remove_bibliography(expand_macros(latex, macros))))
    for pattern, repl in _POST_SUBS:
        text = pattern.sub(repl, text)
    return clean_text(text)


def _heading_aliases(files: dict[str, str]) -> dict[str, str]:
    """Heading commands defined by templates, mapped to section or subsection."""
    aliases: dict[str, str] = {}
    for text in files.values():
        for m in _HEADING_ALIAS_RE.finditer(mask_comments(text)):
            name = m[1] or m[2]
            if name not in {"section", "subsection", "subsubsection"}:
                aliases.setdefault(name, m[3] or m[4])
    return aliases


def sections(files: dict[str, str]) -> list[tuple[str, str]]:
    """(title, text) of every section, without hidden text, front matter and references."""
    raw = blank_hidden(flatten(files, find_main(files)))
    macros = collect_simple_macros(raw)
    begin = _BEGIN_DOC_RE.search(raw)
    start = begin.end() if begin else 0
    end_match = _END_DOC_RE.search(raw, start)
    end = end_match.start() if end_match else len(raw)
    found: list[tuple[str, str]] = []
    if (m := _ABSTRACT_ENV_RE.search(raw)) is not None:
        found.append(("Abstract", latex_to_text(m[1], macros)))
        raw = raw[: m.start()] + " " * (m.end() - m.start()) + raw[m.end() :]
    aliases = _heading_aliases(files)
    names = "|".join(sorted(map(re.escape, {"section", "subsection", *aliases}), key=len)[::-1])
    headings = []  # (kind, title, start, start of the body)
    for m in re.finditer(r"\\(" + names + r")(?![a-zA-Z])\s*\*?\s*", raw[:end]):
        if m.start() < start:
            continue
        optional = read_optional(raw, m.end())
        group = read_group(raw, optional[2] if optional else m.end())
        if group and raw[group[0] - 1] == "{":
            title = " ".join(latex_to_text(raw[group[0] : group[1]], macros).split())
            headings.append((aliases.get(m[1], m[1]), title, m.start(), group[2]))
    if not headings:
        front = _remove_macro_with_args(raw[start:end], _FRONT_MATTER_MACROS)
        found.append(("Text", latex_to_text(_remove_envs(front, _FRONT_MATTER_ENVS), macros)))
    elif start < headings[0][2]:  # some papers have their introduction before the first heading
        front = _remove_macro_with_args(raw[start : headings[0][2]], _FRONT_MATTER_MACROS)
        text = latex_to_text(_remove_envs(front, _FRONT_MATTER_ENVS), macros)
        if len(text) >= 400:
            found.append(("Introduction", text))
    parent = ""
    for i, (kind, title, _, body) in enumerate(headings):
        stop = headings[i + 1][2] if i + 1 < len(headings) else end
        if kind == "section":
            parent = title
        name = title if kind == "section" or not parent else f"{parent} > {title}"
        if not _REFERENCES_TITLE_RE.match(title):
            found.append((name, latex_to_text(raw[body:stop], macros)))
    return [(title, text) for title, text in found if text]


def split_passages(title: str, text: str) -> list[Passage]:
    """Whole paragraphs together up to the size limit; long paragraphs are cut between sentences."""
    pieces: list[str] = []
    for paragraph in re.split(r"\n{1,}", text):
        if len(paragraph) <= PASSAGE_CHARS:
            pieces.append(paragraph)
        else:
            pieces += re.split(r"(?<=[.!?])\s+(?=[A-Z\\$(\[])", paragraph)
    passages, current = [], ""
    for piece in pieces:
        piece = piece[: 2 * PASSAGE_CHARS]
        if current and len(current) + len(piece) > PASSAGE_CHARS:
            passages.append(current)
            current = ""
        current = f"{current} {piece}".strip()
    passages.append(current)
    return [Passage(title[:200], p) for p in passages if len(p) >= MIN_PASSAGE_CHARS]


def read_paper(eprint: bytes) -> list[Passage]:
    """All passages of a paper that are safe to show to a model."""
    files = unpack(eprint)
    if not files:
        raise NoLatex("no TeX files")
    passages = [p for title, text in sections(files) for p in split_passages(title, text)]
    if not passages:
        raise NoLatex("no text")
    # Neighbours are checked together too: an instruction may be cut in two.
    bad = {i for i, p in enumerate(passages) if addresses_a_model(f"{p.section}. {p.text}")}
    for i in range(len(passages) - 1):
        if not {i, i + 1} & bad:
            seam = f"{passages[i].text[-300:]} {passages[i + 1].text[:300]}"
            if addresses_a_model(seam):
                bad |= {i, i + 1}
    return [p for i, p in enumerate(passages) if i not in bad]
