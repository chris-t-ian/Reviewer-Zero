"""Finds text in LaTeX sources that a reader of the paper cannot see. From the old planner.

Once LaTeX is converted to text, colour, size and visibility are gone, so instructions in white
text become normal sentences. `blank_hidden` removes such regions before the conversion.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from reviewer_zero.checks.novelty.latex_utils import (
    enclosing_group_end,
    mask_comments,
    read_group,
    read_optional,
)

MIN_LATEX_FONT_PT = 4.0
MIN_SCALE = 0.1
MIN_ABS_DIM_PT = 1.0
MIN_REL_DIM = 0.02
WHITE_TOLERANCE = 0.06  # per-channel distance in [0, 1] counted as "same colour"

_COLOR_NAMES_WHITE = {"white"}
_DEFINECOLOR_RE = re.compile(r"\\(?:definecolor|colorlet)\s*(?=\{)")
_TEXTCOLOR_RE = re.compile(r"\\textcolor(?![a-zA-Z])")
_COLORBOX_RE = re.compile(r"\\(f?)colorbox(?![a-zA-Z])")
_COLOR_RE = re.compile(r"\\color(?![a-zA-Z])")
_PHANTOM_RE = re.compile(r"\\[hv]?phantom(?![a-zA-Z])")
_FONTSIZE_RE = re.compile(r"\\fontsize(?![a-zA-Z])")
_SCALEBOX_RE = re.compile(r"\\scalebox(?![a-zA-Z])")
_RESIZEBOX_RE = re.compile(r"\\resizebox(?![a-zA-Z])\*?")
_DEF_RE = re.compile(
    r"\\(?:re|provide)?newcommand\*?\s*\{?\s*\\([a-zA-Z]+)\s*\}?\s*(?:\[(\d)\])?\s*(?:\[[^\]]*\])?\s*(?=\{)"
    r"|\\DeclareRobustCommand\*?\s*\{?\s*\\([a-zA-Z]+)\s*\}?\s*(?:\[(\d)\])?\s*(?=\{)"
    r"|\\[gex]?def\s*\\([a-zA-Z]+)\s*((?:#\d)*)\s*(?=\{)"
)
_DIM_RE = re.compile(
    r"^\s*([-+]?\d*\.?\d+)\s*(pt|bp|mm|cm|in|ex|em|sp|pc|px|dd|cc)?\s*(\\[a-zA-Z]+)?\s*$"
)
_PT_PER_UNIT = {
    "pt": 1.0,
    "bp": 1.00375,
    "mm": 2.84528,
    "cm": 28.4528,
    "in": 72.27,
    "ex": 4.3,
    "em": 10.0,
    "sp": 1 / 65536,
    "pc": 12.0,
    "px": 1.0,
    "dd": 1.07,
    "cc": 12.84,
}


def _channels(model: str, spec: str) -> tuple[float, ...] | None:
    # xcolor models are case-sensitive: "RGB" is 0-255, "rgb" is 0-1.
    model = model.strip()
    spec = spec.strip()
    try:
        if model == "RGB":
            return tuple(float(v) / 255 for v in re.split(r"[,\s]+", spec) if v)
        model = model.lower()
        if model in {"rgb", "cmy"}:
            vals = tuple(float(v) for v in re.split(r"[,\s]+", spec) if v)
            return tuple(1 - v for v in vals) if model == "cmy" else vals
        if model == "html":
            spec = spec.lstrip("#")
            return tuple(int(spec[i : i + 2], 16) / 255 for i in (0, 2, 4))
        if model in {"gray", "grey"}:
            return (float(spec),)
        if model == "cmyk":
            c, m, y, k = (float(v) for v in re.split(r"[,\s]+", spec) if v)
            return ((1 - c) * (1 - k), (1 - m) * (1 - k), (1 - y) * (1 - k))
    except (ValueError, IndexError):
        return None
    return None


def _is_white(model: str | None, spec: str, white_names: set[str]) -> bool:
    if model:
        ch = _channels(model, spec)
        return ch is not None and len(ch) > 0 and all(v >= 1 - WHITE_TOLERANCE for v in ch)
    # xcolor expressions such as "white!95!black" (95 % white).
    parts = [p.strip() for p in spec.split("!")]
    if parts[0].lower() not in white_names and parts[0] not in white_names:
        return False
    if len(parts) >= 2:
        try:
            pct = float(parts[1])
        except ValueError:
            return False
        other = parts[2].lower() if len(parts) >= 3 else "white"
        return pct >= 95 or other in white_names
    return True


def _white_color_names(masked: str) -> set[str]:
    names = set(_COLOR_NAMES_WHITE)
    for m in _DEFINECOLOR_RE.finditer(masked):
        is_colorlet = masked.startswith("\\colorlet", m.start())
        g1 = read_group(masked, m.end())
        if not g1:
            continue
        name = masked[g1[0] : g1[1]].strip()
        if is_colorlet:
            g2 = read_group(masked, g1[2])
            if g2 and _is_white(None, masked[g2[0] : g2[1]], names):
                names.add(name)
            continue
        g2 = read_group(masked, g1[2])
        g3 = read_group(masked, g2[2]) if g2 else None
        if g2 and g3 and _is_white(masked[g2[0] : g2[1]], masked[g3[0] : g3[1]], names):
            names.add(name)
    return names


def _read_color(masked: str, i: int, white: set[str]) -> tuple[bool, int] | None:
    """Parse ``[model]{spec}`` at ``i``; return (is_white, next_index)."""
    opt = read_optional(masked, i)
    model = masked[opt[0] : opt[1]] if opt else None
    grp = read_group(masked, opt[2] if opt else i)
    if grp is None:
        return None
    return _is_white(model, masked[grp[0] : grp[1]], white), grp[2]


def _near_zero_dim(spec: str) -> bool:
    spec = spec.strip()
    if spec == "!" or not spec:
        return False
    m = _DIM_RE.match(spec)
    if not m:
        return False
    value = abs(float(m.group(1)))
    unit, rel = m.group(2), m.group(3)
    if rel:  # e.g. 0.001\textwidth
        return value < MIN_REL_DIM
    if unit is None:
        return value == 0
    return value * _PT_PER_UNIT[unit] < MIN_ABS_DIM_PT


def _to_pt(spec: str) -> float | None:
    m = _DIM_RE.match(spec)
    if not m or m.group(3):
        return None
    return float(m.group(1)) * _PT_PER_UNIT.get(m.group(2) or "pt", 1.0)


@dataclass
class _Hit:
    type: str
    start: int  # command start
    end: int  # end of hidden region
    payload_start: int
    payload_end: int


def _colored_backgrounds(masked: str, white: set[str]) -> list[tuple[int, int]]:
    """Bodies of ``\\colorbox``/``\\fcolorbox`` with a non-white background.

    White text there is visible (e.g. white-on-black prompt boxes), so not hidden.
    """
    spans: list[tuple[int, int]] = []
    for m in _COLORBOX_RE.finditer(masked):
        i = m.end()
        if m.group(1):  # \fcolorbox[model]{frame}{background}{body}
            opt = read_optional(masked, i)
            frame = read_group(masked, opt[2] if opt else i)
            if not frame:
                continue
            bg_opt, bg = opt, read_group(masked, frame[2])
        else:  # \colorbox[model]{background}{body}
            bg_opt = read_optional(masked, i)
            bg = read_group(masked, bg_opt[2] if bg_opt else i)
        body = read_group(masked, bg[2]) if bg else None
        if not (bg and body):
            continue
        model = masked[bg_opt[0] : bg_opt[1]] if bg_opt else None
        if not _is_white(model, masked[bg[0] : bg[1]], white):
            spans.append((body[0], body[1]))
    return spans


def _hidden_hits(masked: str, white: set[str]) -> list[_Hit]:
    hits = _raw_hidden_hits(masked, white)
    backgrounds = _colored_backgrounds(masked, white)
    return [h for h in hits if not (h.type == "hidden_color" and _inside(h.start, backgrounds))]


def _raw_hidden_hits(masked: str, white: set[str]) -> list[_Hit]:
    hits: list[_Hit] = []

    for m in _TEXTCOLOR_RE.finditer(masked):
        color = _read_color(masked, m.end(), white)
        if not color or not color[0]:
            continue
        grp = read_group(masked, color[1])
        if grp:
            hits.append(_Hit("hidden_color", m.start(), grp[2], grp[0], grp[1]))

    for m in _COLOR_RE.finditer(masked):
        color = _read_color(masked, m.end(), white)
        if not color or not color[0]:
            continue
        end = enclosing_group_end(masked, color[1])
        hits.append(_Hit("hidden_color", m.start(), end, color[1], end))

    for m in _PHANTOM_RE.finditer(masked):
        grp = read_group(masked, m.end())
        if grp:
            hits.append(_Hit("phantom", m.start(), grp[2], grp[0], grp[1]))

    for m in _FONTSIZE_RE.finditer(masked):
        size = read_group(masked, m.end())
        skip = read_group(masked, size[2]) if size else None
        if not size or not skip:
            continue
        pt = _to_pt(masked[size[0] : size[1]])
        if pt is not None and pt < MIN_LATEX_FONT_PT:
            end = enclosing_group_end(masked, skip[2])
            hits.append(_Hit("tiny_font", m.start(), end, skip[2], end))

    for m in _SCALEBOX_RE.finditer(masked):
        h = read_group(masked, m.end())
        if not h:
            continue
        v = read_optional(masked, h[2])
        body = read_group(masked, v[2] if v else h[2])
        if not body:
            continue
        factors = [masked[h[0] : h[1]]] + ([masked[v[0] : v[1]]] if v else [])
        try:
            tiny = any(abs(float(f)) < MIN_SCALE for f in factors)
        except ValueError:
            tiny = False
        if tiny:
            hits.append(_Hit("zero_scale", m.start(), body[2], body[0], body[1]))

    for m in _RESIZEBOX_RE.finditer(masked):
        w = read_group(masked, m.end())
        h = read_group(masked, w[2]) if w else None
        body = read_group(masked, h[2]) if h else None
        if not (w and h and body):
            continue
        if _near_zero_dim(masked[w[0] : w[1]]) or _near_zero_dim(masked[h[0] : h[1]]):
            hits.append(_Hit("zero_scale", m.start(), body[2], body[0], body[1]))

    return hits


def _hiding_macros(masked: str, white: set[str]) -> tuple[dict[str, int], list[tuple[int, int]]]:
    """User macros whose body hides content -> number of args; plus definition spans."""
    hiding: dict[str, int] = {}
    def_spans: list[tuple[int, int]] = []
    for m in _DEF_RE.finditer(masked):
        name = m.group(1) or m.group(3) or m.group(5)
        nargs_s = m.group(2) or m.group(4)
        nargs = int(nargs_s) if nargs_s else len(re.findall(r"#\d", m.group(6) or ""))
        body = read_group(masked, m.end())
        if not name or not body:
            continue
        def_spans.append((m.start(), body[2]))
        if _hidden_hits(masked[body[0] : body[1]], white):
            hiding[name] = nargs
    return hiding, def_spans


def _inside(pos: int, spans: list[tuple[int, int]]) -> bool:
    return any(s <= pos < e for s, e in spans)


_IFFALSE_RE = re.compile(r"\\iffalse(?![a-zA-Z]).*?(?:\\fi(?![a-zA-Z])|\Z)", re.S)


def blank_hidden(latex: str) -> str:
    """The source with comments, \\iffalse blocks and hidden text replaced by spaces. Offsets and
    line breaks stay the same."""
    masked = mask_comments(latex)
    masked = _IFFALSE_RE.sub(lambda m: re.sub(r"[^\n]", " ", m[0]), masked)
    white = _white_color_names(masked)
    hiding, definitions = _hiding_macros(masked, white)
    spans = [(h.start, h.end) for h in _hidden_hits(masked, white)
             if not _inside(h.start, definitions)]  # fmt: skip
    if hiding:
        call = re.compile(r"\\(" + "|".join(map(re.escape, hiding)) + r")(?![a-zA-Z])")
        for m in call.finditer(masked):
            if _inside(m.start(), definitions):
                continue
            group = read_group(masked, m.end()) if hiding[m[1]] else None
            end = group[2] if group else enclosing_group_end(masked, m.end())
            spans.append((m.start(), end))
    out, last = [], 0
    for start, end in sorted(spans):
        if end <= last:
            continue
        start = max(start, last)
        out += [masked[last:start], re.sub(r"[^\n]", " ", masked[start:end])]
        last = end
    return "".join([*out, masked[last:]])
