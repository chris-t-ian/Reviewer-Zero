"""Removes text from LaTeX sources that a reader of the paper cannot see.

Once LaTeX is converted to text, colour, size and visibility are gone, so instructions in white
text become normal sentences. This started as the old planner's filter. It now also works out what
the paper's own macros and environments do with their arguments.

It is not complete, because TeX is a programming language. In doubt it removes text: a missing
passage costs little. The pattern check in core/text.py runs afterwards on everything that is left.
"""

from __future__ import annotations

import colorsys
import re
from dataclasses import dataclass, field
from itertools import pairwise

from reviewer_zero.checks.novelty.latex_utils import (
    blank,
    enclosing_group_end,
    mask_comments,
    read_group,
    read_optional,
)

Span = tuple[int, int]
RGB = tuple[float, float, float]

MIN_FONT_PT = 4.0
MIN_SCALE = 0.1
MIN_ABS_DIM_PT = 1.0
MIN_REL_DIM = 0.02
FAR_PT = 300.0  # moved this far, text leaves the page or its column
WHITE_TOLERANCE = 0.06  # per-channel distance in [0, 1] counted as "same colour"
MAX_PLAIN_BODY = 200

_NAME = r"(?:\{\s*\\([a-zA-Z@]+)\s*\}|\\([a-zA-Z@]+))"
_NEWCOMMAND_RE = re.compile(
    rf"\\(?:(?:re)?newcommand|providecommand|DeclareRobustCommand)\*?\s*{_NAME}\s*"
    r"(?:\[\s*(\d)\s*\])?"
)
_TEXDEF_RE = re.compile(r"\\[gex]?def\s*\\([a-zA-Z@]+)([^{}\\]{0,60}(?:\\[a-zA-Z@]+\s*)?)(?=\{)")
_XPARSE_RE = re.compile(
    rf"\\(?:New|Renew|Provide|Declare)(?:Expandable)?DocumentCommand\s*{_NAME}\s*"
)
_LET_RE = re.compile(r"\\(?:global\s*)?let\s*\\([a-zA-Z@]+)\s*=?\s*\\([a-zA-Z@]+)")
_NEWENV_RE = re.compile(
    r"\\(?:re)?newenvironment\*?\s*\{\s*([^{}]+?)\s*\}\s*(?:\[\s*(\d)\s*\])?"
    r"|\\(?:New|Renew|Provide|Declare)DocumentEnvironment\s*\{\s*([^{}]+?)\s*\}\s*"
    r"|\\(?:Re)?NewEnviron\s*\{\s*([^{}]+?)\s*\}\s*(?:\[\s*(\d)\s*\])?"
)
_EXCLUDE_RE = re.compile(r"\\(?:excludecomment|specialcomment)\s*\{\s*([^{}]+?)\s*\}")
_COLORDEF_RE = re.compile(r"\\(definecolor|providecolor|colorlet)(?![a-zA-Z])")
_WORD_RE = re.compile(r"\\(?:([a-zA-Z@]+)\*?|.)", re.S)
_BEGIN_RE = re.compile(r"\\begin\s*\{\s*([^{}]+?)\s*\}")
_CONDITIONAL_RE = re.compile(r"\\(newif\s*\\if[a-zA-Z@]+|if[a-zA-Z@]*|else|or|fi)(?![a-zA-Z@])")
_DIM_RE = re.compile(
    r"^\s*([-+]?\d*\.?\d+)\s*(pt|bp|mm|cm|in|ex|em|sp|pc|px|dd|cc)?\s*(\\[a-zA-Z]+)?\s*$"
)
_PT_PER_UNIT = {"pt": 1.0, "bp": 1.00375, "mm": 2.84528, "cm": 28.4528, "in": 72.27, "ex": 4.3,
                "em": 10.0, "sp": 1 / 65536, "pc": 12.0, "px": 1.0, "dd": 1.07,
                "cc": 12.84}  # fmt: skip

# Commands whose arguments are never part of the text, with the number of arguments.
_GOBBLE = {
    "@gobble": 1, "@gobbletwo": 2, "todo": 1, "missingfigure": 1, "censor": 1, "blackout": 1,
    "typeout": 1, "message": 1, "wlog": 1, "write": 1, "special": 1, "pdfliteral": 1, "index": 1,
    "pdfinfo": 1, "hypersetup": 1, "pdfbookmark": 2, "PackageWarning": 2, "PackageInfo": 2,
    "clipbox": 2, "phantom": 1, "hphantom": 1, "vphantom": 1, "sbox": 2, "savebox": 2,
    "AtEndDocument": 1, "AtBeginDocument": 1,
    # etoolbox and ifthen: which branch is shown is not worked out, so neither counts
    "ifthenelse": 3, "ifbool": 3, "iftoggle": 3, "ifdef": 3, "ifundef": 3, "ifblank": 3,
    "ifstrempty": 3, "ifdefempty": 3, "ifstrequal": 4, "ifdefstring": 4, "ifdefequal": 4,
    "ifcsdef": 3, "ifboolexpr": 3, "ifnumequal": 4, "ifnumcomp": 5, "IfFileExists": 3,
    "@ifundefined": 3,
}  # fmt: skip
_NOT_A_CONDITIONAL = {"iff", *_GOBBLE}
# Drawings hold labels, not sentences, and too many ways to hide text.
_HIDDEN_ENVS = {"comment", "lrbox", "tikzpicture", "pgfpicture", "picture", "filecontents",
                "filecontents*", "verbatimwrite"}  # fmt: skip
_BOX_START_RE = re.compile(
    r"\\(?:setbox|sbox|savebox|iffalse|comment|[hv]?phantom)(?![a-zA-Z])|\\begin\s*\{(?:"
    + "|".join(map(re.escape, _HIDDEN_ENVS))
    + r")\}"
)
_NAMED: dict[str, RGB] = {
    "white": (1, 1, 1), "black": (0, 0, 0), "red": (1, 0, 0), "green": (0, 1, 0),
    "blue": (0, 0, 1), "cyan": (0, 1, 1), "magenta": (1, 0, 1), "yellow": (1, 1, 0),
    "gray": (0.5, 0.5, 0.5), "grey": (0.5, 0.5, 0.5), "lightgray": (0.75, 0.75, 0.75),
    "darkgray": (0.25, 0.25, 0.25), "pink": (1, 0.75, 0.75), "orange": (1, 0.5, 0),
}  # fmt: skip
_UNKNOWN: RGB = (0.4, 0.4, 0.4)


@dataclass
class Macro:
    kinds: list[str]  # one per argument: "m" in braces, "o" in brackets, "s" a star
    body: str
    until: str = ""  # \def\x#1\end: the argument goes up to this
    unclear: bool = False  # an argument form that is not understood


@dataclass
class Effect:
    """What a macro hides: arguments that never show, and the text after it (\\color{white})."""

    drops: set[int] = field(default_factory=set)
    switch: bool = False


@dataclass
class Paper:
    """The definitions of one paper."""

    colors: dict[str, RGB] = field(default_factory=lambda: dict(_NAMED))
    macros: dict[str, list[Macro]] = field(default_factory=dict)
    effects: dict[str, Effect] = field(default_factory=dict)
    hidden_envs: set[str] = field(default_factory=lambda: set(_HIDDEN_ENVS))


# --- colours and sizes


def _numbers(spec: str) -> list[float]:
    return [float(v) for v in re.split(r"[,\s]+", spec.strip()) if v]


def _from_model(model: str, spec: str) -> RGB:
    """xcolor models are case-sensitive: "RGB" is 0-255, "rgb" is 0-1."""
    if model == "HTML":
        spec = spec.strip().lstrip("#")
        return tuple(int(spec[i : i + 2], 16) / 255 for i in (0, 2, 4))
    v = _numbers(spec)
    if model == "RGB":
        return (v[0] / 255, v[1] / 255, v[2] / 255)
    if model == "rgb":
        return (v[0], v[1], v[2])
    if model == "cmy":
        return (1 - v[0], 1 - v[1], 1 - v[2])
    if model == "cmyk":
        return tuple((1 - c) * (1 - v[3]) for c in v[:3])
    if model in {"gray", "Gray"}:
        return (v[0] / (15 if model == "Gray" else 1),) * 3
    if model in {"hsb", "Hsb", "tHsb", "HSB"}:
        scale = {"hsb": (1, 1), "HSB": (240, 240)}.get(model, (360, 1))
        return colorsys.hsv_to_rgb(v[0] / scale[0] % 1, v[1] / scale[1], v[2] / scale[1])
    raise ValueError(model)


def _rgb(model: str | None, spec: str, colors: dict[str, RGB]) -> RGB | None:
    """The colour of "[rgb]{1,1,1}" or "red!20!white". None if this cannot be told."""
    try:
        if model:
            return _from_model(model.strip(), spec)
        spec = spec.strip()
        parts = [p.strip() for p in spec.lstrip("-").split("!")]
        names = parts[0::2]
        if not all(re.fullmatch(r"[A-Za-z][\w\- ]*|\.", n) for n in names if n):
            return None
        color = colors.get(names[0], _UNKNOWN)
        for share, other in zip(parts[1::2], [*names[1:], "white"], strict=False):
            p, second = float(share) / 100, colors.get(other or "white", _UNKNOWN)
            color = tuple(a * p + b * (1 - p) for a, b in zip(color, second, strict=True))
        if (len(spec) - len(spec.lstrip("-"))) % 2:
            color = tuple(1 - c for c in color)
        return color
    except (ValueError, IndexError, ZeroDivisionError):
        return None


def _is_white(color: RGB | None) -> bool:
    return color is None or min(color) >= 1 - WHITE_TOLERANCE


def _read_color(text: str, i: int, paper: Paper) -> tuple[RGB | None, int] | None:
    """Reads ``[model]{spec}`` at ``i``. Returns the colour and the next index."""
    option = read_optional(text, i)
    model = text[option[0] : option[1]] if option else None
    group = read_group(text, option[2] if option else i)
    if group is None:
        return None
    return _rgb(model, text[group[0] : group[1]], paper.colors), group[2]


def _collect_colors(text: str, paper: Paper) -> None:
    for m in _COLORDEF_RE.finditer(text):
        i = m.end()
        if option := read_optional(text, i):
            i = option[2]
        if not (name := read_group(text, i)):
            continue
        i, model = name[2], None
        if m[1] != "colorlet":
            if not (kind := read_group(text, i)):
                continue
            model, i = text[kind[0] : kind[1]], kind[2]
        if not (spec := read_group(text, i)):
            continue
        key, color = (
            text[name[0] : name[1]].strip(),
            _rgb(model, text[spec[0] : spec[1]], paper.colors),
        )
        # A name that was white once stays white: which definition holds where is not worked out.
        if key not in paper.colors or key in _NAMED or not _is_white(paper.colors[key]):
            paper.colors[key] = color or (1, 1, 1)


def _dim(spec: str) -> tuple[float, bool] | None:
    """Size in pt, or the factor if it is relative like 0.5\\textwidth."""
    if not (m := _DIM_RE.match(spec)):
        return None
    if m[3]:
        return float(m[1]), True
    return float(m[1]) * _PT_PER_UNIT.get(m[2] or "pt", 1.0), False


def _near_zero(spec: str) -> bool:
    if (d := _dim(spec)) is None:
        return False
    return abs(d[0]) < (MIN_REL_DIM if d[1] else MIN_ABS_DIM_PT)


def _tiny(factor: str) -> bool:
    try:
        return abs(float(factor)) < MIN_SCALE
    except ValueError:
        return True


def _far(spec: str) -> bool:
    return (d := _dim(spec)) is not None and abs(d[0]) >= (1.0 if d[1] else FAR_PT)


def _shrinks(options: str) -> bool:
    """Whether the options of an adjustbox make its text unreadable."""
    pairs = re.findall(r"(\w+)\s*=\s*\{?\s*([^\s,{}]+)", options)
    return any(
        (k == "scale" and _tiny(v)) or (k in {"width", "height", "totalheight"} and _near_zero(v))
        for k, v in pairs
    ) or bool(re.search(r"\bclip\b", options))


# --- definitions


def _collect_macros(text: str, paper: Paper) -> list[Span]:
    """Reads the definitions of commands and environments. Returns where they are."""
    spans: list[Span] = []

    def add(name: str, macro: Macro, start: int, end: int) -> None:
        paper.macros.setdefault(name, []).append(macro)
        spans.append((start, end))

    for m in _NEWCOMMAND_RE.finditer(text):
        n, i = int(m[3] or 0), m.end()
        default = read_optional(text, i) if n else None
        if body := read_group(text, default[2] if default else i):
            kinds = ["o" if default and k == 0 else "m" for k in range(n)]
            add(m[1] or m[2], Macro(kinds, text[body[0] : body[1]]), m.start(), body[2])
    for m in _TEXDEF_RE.finditer(text):
        if body := read_group(text, m.end()):
            n = len(re.findall(r"#\d", m[2]))
            macro = Macro(["m"] * n, text[body[0] : body[1]], re.split(r"#\d", m[2])[-1].strip())
            add(m[1], macro, m.start(), body[2])
    for m in _XPARSE_RE.finditer(text):
        spec = read_group(text, m.end())
        body = read_group(text, spec[2]) if spec else None
        if not body:
            continue
        letters = re.sub(r"\{[^{}]*\}|[\s+!>]", "", text[spec[0] : spec[1]])
        kinds = [{"O": "o"}.get(c, c) for c in letters]
        unclear = bool(set(kinds) - {"m", "o", "s"})
        add(m[1] or m[2], Macro(kinds, text[body[0] : body[1]], "", unclear), m.start(), body[2])
    for m in _LET_RE.finditer(text):  # the same as a macro without arguments
        add(m[1], Macro([], f"\\{m[2]}"), m.start(), m.end())
    paper.hidden_envs |= {m[1] for m in _EXCLUDE_RE.finditer(text)}
    return spans


def _collect_environments(text: str, paper: Paper) -> list[Span]:
    """Reads environments whose text does not show. Needs the effects of the macros."""
    spans = []
    for m in _NEWENV_RE.finditer(text):
        i = m.end()
        if m[3]:
            if not (spec := read_group(text, i)):
                continue
            i = spec[2]
        elif default := read_optional(text, i):
            i = default[2]
        if not (begin := read_group(text, i)):
            continue
        code, end = text[begin[0] : begin[1]], begin[2]
        if m[4]:  # \NewEnviron: the text shows where \BODY is
            hidden, _ = _hidden_spans(code, paper)
            shown = [b for b in re.finditer(r"\\BODY(?![a-zA-Z])", code)]
            hides = all(_inside(b.start(), hidden) for b in shown)
        else:
            if closing := read_group(text, end):
                end = closing[2]
            hides = bool(_BOX_START_RE.search(code)) or _hidden_spans(code, paper)[1]
        spans.append((m.start(), end))
        if hides:
            paper.hidden_envs.add(m[1] or m[3] or m[4])
    return spans


def _work_out_effects(paper: Paper) -> None:
    """Which arguments of each macro reach the page. Macros call each other, so repeat."""
    for _ in range(6):
        before = {k: (set(e.drops), e.switch) for k, e in paper.effects.items()}
        for name, variants in paper.macros.items():
            effect = Effect()
            for macro in variants:
                hidden, switch = _hidden_spans(macro.body, paper)
                effect.switch |= switch or bool(macro.kinds and not _balanced(macro.body))
                for k in range(len(macro.kinds)):
                    places = [m.start() for m in re.finditer(rf"#{k + 1}", macro.body)]
                    if macro.unclear or all(_inside(p, hidden) for p in places):
                        effect.drops.add(k)
            paper.effects[name] = effect
        if before == {k: (e.drops, e.switch) for k, e in paper.effects.items()}:
            return


# --- conditionals


def _flags(text: str) -> dict[str, bool | None]:
    """The value of every \\newif switch. None if it is set both ways."""
    flags: dict[str, bool | None] = {}
    for m in re.finditer(r"\\newif\s*\\if([a-zA-Z@]+)", text):
        found = {v == "true" for v in re.findall(rf"\\{re.escape(m[1])}(true|false)\b", text)}
        flags[f"if{m[1]}"] = found.pop() if len(found) == 1 else None if found else False
    return flags


def _balanced(text: str) -> bool:
    """Whether every \\if in a macro ends inside it."""
    words = [m[1] for m in _CONDITIONAL_RE.finditer(text)]
    words = [w for w in words if not w.startswith("newif") and w not in _NOT_A_CONDITIONAL]
    return sum(w.startswith("if") for w in words) == words.count("fi")


def _truth(name: str, text: str, i: int, flags: dict[str, bool | None]) -> bool | None:
    if name in {"iftrue", "iffalse"}:
        return name == "iftrue"
    if name == "if":  # \if0 ... \fi compares two characters
        pair = " ".join(text[i : i + 4].splitlines())[:2]
        return None if "\\" in pair or len(pair) < 2 else pair[0] == pair[1]
    return flags.get(name)


def _drop_branches(text: str, flags: dict[str, bool | None]) -> str:
    """Without the branches that are not shown, and without both if this cannot be told."""
    hidden: list[Span] = []
    stack: list[tuple[int, bool | None, list[int]]] = []  # start, value, borders of the branches
    for m in _CONDITIONAL_RE.finditer(text):
        word = m[1]
        if word.startswith("newif") or word in _NOT_A_CONDITIONAL:
            continue
        if word.startswith("if"):
            stack.append((m.start(), _truth(word, text, m.end(), flags), [m.end()]))
        elif stack and word != "fi":
            stack[-1][2].append(m.start())
        elif stack:
            start, value, borders = stack.pop()
            borders.append(m.start())
            if value is None:
                hidden.append((start, m.end()))
            else:
                shown = 0 if value else 1
                hidden += [b for k, b in enumerate(pairwise(borders)) if k != shown]
                if value is False and text[start : start + 4] == "\\if0":
                    hidden.append((start, start + 4))
    hidden += [(start, len(text)) for start, value, _ in stack if value is False]
    return blank(text, _merged(hidden))


# --- what is hidden


def _inside(pos: int, spans: list[Span]) -> bool:
    return any(s <= pos < e for s, e in spans)


def _merged(spans: list[Span]) -> list[Span]:
    out: list[Span] = []
    for start, end in sorted(spans):
        if out and start <= out[-1][1]:
            out[-1] = (out[-1][0], max(end, out[-1][1]))
        elif end > start:
            out.append((start, end))
    return out


def _groups(text: str, i: int, n: int) -> list[Span] | None:
    """The next n arguments in braces."""
    found = []
    for _ in range(n):
        if option := read_optional(text, i):
            i = option[2]
        if not (group := read_group(text, i)):
            return found or None
        found.append((group[0], group[1]))
        i = group[2]
    return found


def _call(text: str, i: int, effect: Effect, variants: list[Macro]) -> list[Span]:
    """The hidden arguments of a call of one of the paper's own macros."""
    macro = next((v for v in variants if v.kinds), None)
    if macro is None:
        return []
    if macro.unclear:
        return _groups(text, i, 9) or []
    if macro.until:
        stop = text.find(macro.until, i)
        return [(i, stop if stop >= 0 else enclosing_group_end(text, i))]
    spans = []
    for k, kind in enumerate(macro.kinds):
        if kind == "s":
            continue
        found = read_optional(text, i) if kind == "o" else read_group(text, i)
        if found is None:
            if kind == "o":
                continue
            break
        i = found[2]
        if k in effect.drops:
            spans.append((found[0], found[1]))
    return spans


def _color_end(text: str, i: int, paper: Paper) -> int:
    """Where a \\color ends: with its group, or at the next visible colour in the same group."""
    end = enclosing_group_end(text, i)
    for n, m in enumerate(re.finditer(r"\\(?:color|(normalcolor))(?![a-zA-Z])", text[:end])):
        if m.start() < i:
            continue
        if n > 200:
            break
        read = None if m[1] else _read_color(text, m.end(), paper)
        if (m[1] or (read and not _is_white(read[0]))) and enclosing_group_end(
            text, m.end()
        ) == end:
            return m.start()
    return end


def _hides(text: str, begin: re.Match[str], paper: Paper) -> bool:
    """Whether the environment that begins here does not show its text. \\begin{x} calls \\x, so
    colours and the paper's own macros work as environments too."""
    name = begin[1]
    if name == "color":
        read = _read_color(text, begin.end(), paper)
        return bool(read and _is_white(read[0]))
    if name == "adjustbox":
        options = read_group(text, begin.end())
        return bool(options and _shrinks(text[options[0] : options[1]]))
    effect = paper.effects.get(name)
    return name in paper.hidden_envs or bool(effect and effect.switch)


def _hidden_spans(text: str, paper: Paper) -> tuple[list[Span], bool]:
    """Hidden regions, and whether hiding goes on after the end of this text."""
    hidden: list[Span] = []
    colored: list[Span] = []  # white text, which shows on a dark box
    boxes: list[Span] = []
    switch = False

    def rest(start: int, after: int, target: list[Span]) -> None:
        """Hides everything from here to the end of the group."""
        nonlocal switch
        end = enclosing_group_end(text, after)
        switch |= end >= len(text)
        target.append((start, end))

    for m in _WORD_RE.finditer(text):
        if not (name := m[1]):
            continue
        i = m.end()
        if "@" in name[1:] and name not in paper.macros and name not in _GOBBLE:
            name = name[: name.index("@", 1)]  # in the text itself, @ ends a command name
            i = m.start() + 1 + len(name)
        if name in paper.effects and name not in {"color", "textcolor"}:
            effect = paper.effects[name]
            if effect.drops:
                hidden += _call(text, i, effect, paper.macros[name])
            if effect.switch:
                rest(m.start(), i, hidden)
        elif name in _GOBBLE:
            hidden += [(m.start(), i), *(_groups(text, i, _GOBBLE[name]) or [])]
            if name in {"special", "pdfliteral"} and re.match(r"[^}]*\b3\s+Tr\b", text[i : i + 80]):
                rest(m.start(), i, hidden)
        elif name in {"textcolor", "color"}:
            if not (read := _read_color(text, i, paper)) or not _is_white(read[0]):
                continue
            if name == "color":
                end = _color_end(text, read[1], paper)
                switch |= end >= len(text)
                colored.append((m.start(), end))
            elif group := read_group(text, read[1]):
                colored.append((group[0], group[1]))
        elif name in {"colorbox", "fcolorbox"}:
            read = _read_color(text, i, paper)
            if read and name == "fcolorbox":
                read = _read_color(text, read[1], paper)
            if read and (body := read_group(text, read[1])) and not _is_white(read[0]):
                boxes.append((body[0], body[1]))
                inner = text[body[0] : body[1]]
                if max(read[0]) <= WHITE_TOLERANCE and "color" not in inner:
                    hidden.append((body[0], body[1]))  # black on black
        elif name == "fontsize":
            size = _groups(text, i, 2)
            if size and len(size) == 2:
                pt = _dim(text[size[0][0] : size[0][1]])
                if pt and pt[0] < MIN_FONT_PT:
                    rest(m.start(), size[1][1] + 1, hidden)
        elif name == "scalebox":
            factor = read_group(text, i)
            option = read_optional(text, factor[2]) if factor else None
            body = read_group(text, (option or factor)[2]) if factor else None
            if body and any(_tiny(text[a:b]) for a, b, _ in filter(None, (factor, option))):
                hidden.append((body[0], body[1]))
        elif name == "resizebox":
            args = _groups(text, i, 3)
            if args and len(args) == 3 and any(_near_zero(text[a:b]) for a, b in args[:2]):
                hidden.append(args[2])
        elif name == "raisebox":
            by = read_group(text, i)
            args = _groups(text, by[2], 1) if by else None
            if args and _far(text[by[0] : by[1]].replace("\\height", "")):
                hidden += args
        elif name in {"caption", "captionof"}:  # the short form is for the list of figures
            j = kind[2] if name == "captionof" and (kind := read_group(text, i)) else i
            if option := read_optional(text, j):
                hidden.append((option[0], option[1]))
        elif name == "pdftooltip":
            args = _groups(text, i, 2)
            hidden += args[1:] if args else []
        elif name == "adjustbox":
            args = _groups(text, i, 2)
            if args and len(args) == 2 and _shrinks(text[args[0][0] : args[0][1]]):
                hidden.append(args[1])
        elif name in {"hspace", "vspace"}:
            by = read_group(text, i)
            if by and _far(text[by[0] : by[1]]):
                rest(m.start(), by[2], hidden)
        elif name in {"texttransparent", "transparent"}:
            value = read_group(text, i)
            if not value or not _tiny(text[value[0] : value[1]]):
                continue
            if name == "transparent":
                rest(m.start(), value[2], hidden)
            elif body := read_group(text, value[2]):
                hidden.append((body[0], body[1]))
        elif name == "textpdfrender":
            args = _groups(text, i, 2)
            if args and "nvisible" in text[args[0][0] : args[0][1]]:
                hidden += args
        elif name == "setbox":
            start = text.find("{", i, i + 60)
            if start >= 0 and (body := read_group(text, start)):
                hidden.append((body[0], body[1]))
        elif name == "tikz":
            option = read_optional(text, i)
            j = option[2] if option else i
            if text[j : j + 20].lstrip().startswith("{"):
                hidden += _groups(text, j, 1) or []
            else:
                stop = text.find(";", j)
                hidden.append((m.start(), stop if stop >= 0 else enclosing_group_end(text, j)))
    past = 0
    for m in _BEGIN_RE.finditer(text):
        if m.start() >= past and _hides(text, m, paper):
            stop = re.compile(rf"\\end\s*\{{\s*{re.escape(m[1])}\s*\}}").search(text, m.end())
            past = stop.end() if stop else len(text)
            hidden.append((m.start(), past))
    hidden += [c for c in colored if not _inside(c[0], boxes)]
    return _merged(hidden), switch


# --- the whole source


def _plain_macros(paper: Paper, keep: set[str]) -> dict[str, str]:
    """Macros without arguments and with a short body, which can be written out in the text."""
    plain = {}
    for name, variants in paper.macros.items():
        macro = variants[-1]
        body = macro.body
        if macro.kinds or macro.until or "#" in body or "\n\n" in body or name in keep:
            continue
        if len(body) <= MAX_PLAIN_BODY and f"\\{name}" not in body:
            plain[name] = re.sub(r"\\xspace(?![a-zA-Z])", "", body).strip()
    return plain


def _expand(text: str, plain: dict[str, str], passes: int = 3) -> str:
    for _ in range(passes):
        new = re.sub(
            r"\\(?:([a-zA-Z]+)|.)", lambda m: plain.get(m[1], m[0]) if m[1] else m[0], text
        )
        if new == text or len(new) > 2 * len(text) + 100_000:
            break
        text = new
    return text


def visible(latex: str, keep: set[str] = frozenset()) -> str:
    """The source with spaces instead of comments, definitions and hidden text, and with short
    macros written out, except those in `keep`."""
    text, paper = mask_comments(latex), Paper()
    text = re.sub(r"\\csname\s*([a-zA-Z@]+)\s*\\endcsname", r"\\\1 ", text)
    flags = _flags(text)
    spans = _collect_macros(text, paper)
    for variants in paper.macros.values():
        for macro in variants:
            if _balanced(macro.body):  # else the condition ends in the text, see below
                macro.body = _drop_branches(macro.body, flags)
    plain = _plain_macros(paper, keep)
    for variants in paper.macros.values():
        for macro in variants:
            macro.body = _expand(macro.body, plain)
    _collect_colors(_expand(blank(text, _merged(spans)), plain), paper)
    _work_out_effects(paper)
    spans += _collect_environments(text, paper)
    text = _drop_branches(blank(text, _merged(spans)), flags)
    text = _drop_branches(_expand(text, plain), flags)  # macros can start a condition
    return blank(text, _hidden_spans(text, paper)[0])
