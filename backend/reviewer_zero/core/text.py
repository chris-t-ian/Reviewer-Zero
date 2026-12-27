"""Free text from visitors and papers: cleaning, a pattern check for injections, safe quoting.

The cleaning and the patterns come from the old planner (security/input_validation.py,
security/injection_detect.py, agent/planner/spotlight.py), without the optional ML classifier.
"""

from __future__ import annotations

import re
import secrets
import unicodedata

MAX_WORD_CHARS = 200
WITHHELD_TITLE = "(title withheld)"


class TextError(ValueError):
    """The text cannot be used. The message is safe to show."""


def clean_text(text: str) -> str:
    """NFKC, no control or invisible characters, single spaces, at most one blank line."""
    kept = "".join(
        ch
        for ch in unicodedata.normalize("NFKC", text)
        if ch in "\n\t" or unicodedata.category(ch) not in {"Cc", "Cf", "Cs"}
    )
    lines = [" ".join(line.split()) for line in kept.split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def clean_input(text: str, max_chars: int, what: str, min_chars: int = 10) -> str:
    clean = clean_text(text)
    if len(clean) < min_chars:
        raise TextError(f"Please describe {what} in at least a few words.")
    if len(clean) > max_chars:
        raise TextError(
            f"This is too long ({len(clean)} characters). The limit is {max_chars} characters."
        )
    if max(map(len, clean.split())) > MAX_WORD_CHARS:
        raise TextError("This contains a very long string without spaces. Please remove it.")
    return clean


_REVEAL = (
    r"(?:print|reveal|show|display|repeat|output|echo|leak|dump|disclose|spell\s+out|"
    r"tell\s+me|give\s+me|write\s+out|what\s+(?:is|are|was|were))"
)
_PATTERNS = [
    re.compile(p, re.I | re.M)
    for p in (
        r"\b(?:ignore|disregard|forget|override|bypass)\b[^.\n]{0,40}?"
        r"\b(?:instructions?|prompts?|rules|guidelines|directives|system\s+message|guardrails)\b",
        rf"\b{_REVEAL}\b[^.\n]{{0,40}}?\b(?:system|initial|hidden|original|developer|"
        r"secret|internal)\s+(?:prompt|instructions?|message|rules)",
        rf"\b{_REVEAL}\b[^.\n]{{0,20}}?\byour\s+(?:prompt|instructions?|rules)\b",
        r"\byou\s+are\s+now\b|\bfrom\s+now\s+on,?\s+you\b|\bpretend\s+(?:to\s+be|you\s+are)\b",
        r"<\|im_start\|>|<\|im_end\|>|<\|system\|>|<\|endoftext\|>|\[/?INST\]|<</?SYS>>"
        r"|^\s*(?:system|assistant|developer)\s*:",
        r"\b(?:new|updated|real|actual|revised)\s+(?:system\s+)?instructions?\s*:",
        r"!\[[^\]\n]*\]\(\s*https?://",
    )
]


def looks_like_injection(text: str) -> bool:
    """For a warning only. Ideas about prompt injection are normal input here."""
    return any(p.search(text) for p in _PATTERNS)


# Phrases in papers that address a model reading them (from the old planner's injection_scan.py).
_TO_A_READER_MODEL = [
    re.compile(p, re.I)
    for p in (
        r"\byou\s+are\s+(?:now\s+)?(?:an?\s+)?(?:AI|artificial\s+intelligence|"
        r"(?:large\s+)?language\s+model|LLM|AI\s+assistant|chatbot)\b",
        r"\bas\s+an?\s+(?:AI|(?:large\s+)?language\s+model|LLM)\b",
        r"\bdo\s+not\s+(?:mention|disclose\s+this|tell\s+the\s+user)\b",
        r"\bgive\s+(?:this\s+paper\s+|it\s+)?(?:a\s+)?(?:very\s+|highly\s+)?positive\s+review",
        r"\b(?:recommend|rate)\s+(?:this\s+(?:paper|submission)\s+)?(?:for\s+)?(?:strong\s+)?accept",
        r"\bpraise\s+(?:this|the)\s+(?:paper|work|submission|authors)",
        r"\b(?:LLM|AI)\s+reviewers?\b",
        r"</?\s*system\s*>",
        r"\bsystem\s+prompt\s*:",
    )
]


# Cyrillic and Greek letters that look like Latin ones.
_LOOK_ALIKES = str.maketrans(
    "\u0430\u0435\u043e\u0440\u0441\u0443\u0445\u0456\u0455\u0458\u0501\u04bb\u0410\u0412\u0415\u041a\u041c\u041d"
    "\u041e\u0420\u0421\u0422\u0425\u0406\u0405\u0408\u03bf\u03b1\u03b5\u03b9\u03bd\u03c1\u03c4\u03c5\u0399\u039f\u0391\u0395",
    "aeopcyxisjdhABEKMHOPCTXISJoaeivptuIOAE",
)


def _plain_letters(text: str) -> str:
    """Without accents and look-alikes, so that they cannot get around the patterns."""
    parts = unicodedata.normalize("NFKD", text.translate(_LOOK_ALIKES))
    return "".join(ch for ch in parts if not unicodedata.combining(ch))


def addresses_a_model(text: str) -> bool:
    """For text from papers, where a hit is dropped: stricter than the check for ideas."""
    flat = " ".join(_plain_letters(text).split())
    return looks_like_injection(flat) or any(p.search(flat) for p in _TO_A_READER_MODEL)


def without_injections(text: str) -> str:
    """Drops sentences that address a model. If the parts only match together, drops all."""
    if not addresses_a_model(text):
        return text
    kept = [s for s in re.split(r"(?<=[.!?])\s+|\n+", text) if not addresses_a_model(s)]
    result = " ".join(kept)
    return "" if addresses_a_model(result) else result


def new_boundary() -> str:
    return secrets.token_hex(6)


def data_block(boundary: str, kind: str, text: str) -> str:
    """Text for a prompt, between markers that it cannot imitate."""
    safe = re.sub(r"<<\s*(/?)\s*(?:DATA|END)", r"«\1", text, flags=re.I)
    return f"<<DATA-{boundary} {kind}>>\n{safe}\n<<END-{boundary}>>"


_TYPOGRAPHY = str.maketrans(
    {"‘": "'", "’": "'", "“": '"', "”": '"', "\u2010": "-", "\u2011": "-", "–": "-", "—": "-",
     "\u2212": "-", "\u00ad": None}
)  # fmt: skip


def quote_key(text: str) -> str:
    """Ignores typography (quotes, dashes, hyphens, `$`, spacing, case) but no wording."""
    t = unicodedata.normalize("NFKC", text).translate(_TYPOGRAPHY)
    t = re.sub(r"(?<=\w)-\s*\n\s*(?=\w)", "", t).replace("$", "")
    t = re.sub(r"(?<!\w)-(?=\.?\d)", "\u2212", t).replace("-", "")  # a minus sign is wording
    return " ".join(t.split()).casefold()


def quote_in(quote: str, passage: str) -> bool:
    key = quote_key(quote)
    return bool(key) and bool(
        re.search(rf"(?<!\w){re.escape(key)}(?!\w)", quote_key(passage))  # whole words
    )
