"""Lookup of 926 finished label checks (data/labels.json, built by label-check/code). No live test.

A record: i feature, l label, w word the label names, v verdict, n recorded snippets, hit snippets
with the word anywhere, s and k [hits, firings] among strong (at least half of the maximum
activation) and weak firings (under a quarter), ex [strength, before, token, after, hit].
"""

from __future__ import annotations

import json
from pathlib import Path

from reviewer_zero.core.cards import (
    NextStep,
    Number,
    ResultCard,
    Snippet,
    SnippetEvidence,
    Status,
)

STATUS: dict[str, Status] = {"holds": "ok", "top": "warning", "mixed": "unsure", "wrong": "fail"}
MIN_WEAK = 3  # fewer weak firings cannot show whether the label holds there

_NEXT = {
    "holds": NextStep(
        title="Use the label, with its limits",
        text="It describes this feature on the recorded text. Before you build on it, check that "
        "it also holds on text from your own domain.",
    ),
    "top": NextStep(
        title="Use a threshold",
        text="Read this feature as the word only when it fires strongly, and say so when you "
        "report it. Its weak firings mean something else.",
    ),
    "mixed": NextStep(
        title="Read the snippets before you use this label",
        text="Look for what the text below has in common, write your own label, and test it on "
        "text the feature has not been labelled with.",
    ),
    "wrong": NextStep(
        title="Do not use this label",
        text="Relabel the feature from the text it really fires on. If you filter or steer with "
        "this label, repeat that step with a different feature.",
    ),
}


def load_labels(path: Path) -> dict[int, dict]:
    return {r["i"]: r for r in json.loads(path.read_text("utf-8"))}


def label_index(labels: dict[int, dict]) -> list[dict]:
    """What the page needs for its search, which runs in the browser."""
    return [
        {"id": i, "label": r["l"], "word": r["w"], "status": STATUS[r["v"]]}
        for i, r in labels.items()
    ]


def _of(pair: list[int]) -> str:
    return f"{pair[0]} of {pair[1]}"


def _texts(r: dict) -> tuple[str, str]:
    word, strong, weak = f"“{r['w']}”", _of(r["s"]), _of(r["k"])
    if r["v"] == "wrong":
        return "This label is wrong.", (
            f"The label names {word}, but the word is there in only {strong} strong firings."
        )
    if r["v"] == "top":
        return "This label holds only when the feature fires strongly.", (
            f"{word} is there in {strong} strong firings, but in only {weak} weak ones."
        )
    if r["v"] == "holds":
        return "This label holds.", (
            f"{word} is there in {strong} strong firings and {weak} weak ones."
        )
    if r["s"][0] / r["s"][1] >= 0.9:  # clear when strong, but nearly no weak firings on record
        return "It is unclear whether this label holds.", (
            f"{word} is there in {strong} strong firings, but only {r['k'][1]} weak firings were "
            "recorded, too few to judge those."
        )
    return "It is unclear whether this label holds.", (
        f"{word} is there in {strong} strong firings, too many to call the label wrong and too few "
        "to call it right."
    )


def label_card(r: dict) -> ResultCard:
    verdict, detail = _texts(r)
    return ResultCard(
        check="label",
        status=STATUS[r["v"]],
        verdict=verdict,
        detail=detail,
        numbers=[
            Number(
                label="Strong firings with the word",
                value=_of(r["s"]),
                note="at least half of the maximum activation",
            ),
            Number(
                label="Weak firings with the word",
                value=_of(r["k"]) if r["k"][1] else "none recorded",
                note="under a quarter of the maximum",
            ),
            Number(
                label="Snippets with the word anywhere",
                value=f"{r['hit']} of {r['n']}",
                note="all recorded snippets",
            ),
        ],
        evidence=[
            SnippetEvidence(
                word=r["w"],
                snippets=[
                    Snippet(
                        strength=round(100 * strength),
                        before=before,
                        token=token,
                        after=after,
                        hit=bool(hit),
                    )
                    for strength, before, token, after, hit in r["ex"]
                ],
            )
        ],
        next_step=_NEXT[r["v"]],
    )
