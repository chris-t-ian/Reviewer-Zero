"""Turns split numbers into the result card. Every sentence here is fixed text."""

from __future__ import annotations

from reviewer_zero.checks.split.classifier import SplitResult
from reviewer_zero.checks.split.parse import Split
from reviewer_zero.core.cards import NextStep, Number, ResultCard, ShuffleEvidence, Status
from reviewer_zero.core.config import SplitConfig


def split_status(result: SplitResult, cfg: SplitConfig) -> Status:
    if result.p > cfg.alpha:
        return "ok"
    # Rounded as on the card, so the shown AUC and the verdict never disagree.
    return "fail" if round(result.auc, 2) >= cfg.strong_auc else "warning"


def format_p(p: float, shuffles: int) -> str:
    smallest = 1 / (shuffles + 1)
    return f"≤ {smallest:.3f}" if p <= smallest * 1.0001 else f"{p:.3f}"


_ONE_ROW_PER_DOCUMENT = (
    "If several rows come from the same document, that alone can cause this result: use one row "
    "per document."
)

_TEXT = {
    "fail": (
        "Text alone separates your members from your non-members.",
        "A simple word classifier that never sees a model tells the two groups apart better than "
        "chance. An attack can score above chance on this split without detecting membership.",
        NextStep(
            title="Rebuild the split before you test an attack",
            text=f"{_ONE_ROW_PER_DOCUMENT} Draw members and non-members from the same source, "
            "time period and length range, ideally by random assignment, and run this check again. "
            "If you cannot rebuild the split, report this AUC as the baseline your attack has to "
            "beat.",
        ),
    ),
    "warning": (
        "Your split has a small but detectable shift.",
        "A simple word classifier tells the groups apart slightly better than chance. The "
        "difference is small, but it can still explain a weak attack result.",
        NextStep(
            title="Report this number next to your attack",
            text=f"{_ONE_ROW_PER_DOCUMENT} Otherwise give this AUC as the baseline, and only claim "
            "what your attack adds on top of it.",
        ),
    ),
    "ok": (
        "No clear text shift found between members and non-members.",
        "A simple word classifier does not do clearly better on your split than on randomly "
        "shuffled labels. This does not prove that the split is fair: very small differences, or "
        "differences other than word use, can still be there.",
        NextStep(
            title="Use the split, and report the check",
            text="State the AUC, the p-value and the sample size in your paper, so readers can "
            "judge the split themselves.",
        ),
    ),
}


def split_card(result: SplitResult, split: Split, cfg: SplitConfig) -> ResultCard:
    status = split_status(result, cfg)
    verdict, detail, next_step = _TEXT[status]
    warnings = []
    if min(result.n_members, result.n_nonmembers) < cfg.small_per_group:
        warnings.append(
            f"Small sample: with fewer than {cfg.small_per_group} texts per group, the AUC is "
            "imprecise and the check can miss a real shift."
        )
    if (split.n_members_total, split.n_nonmembers_total) != (result.n_members, result.n_nonmembers):
        warnings.append(
            f"Your file has {split.n_members_total} different members and "
            f"{split.n_nonmembers_total} different non-members. "
            f"The check used a random sample of at most {cfg.max_per_group} per group."
        )
    if split.n_repeated:
        text = (
            f"Only the first copy of each text was used; {split.n_repeated} copies were left out."
        )
        if split.n_in_both:
            text += f" {split.n_in_both} texts are both a member and a non-member in your file."
        warnings.append(text)
    if split.n_cut:
        warnings.append(
            f"{split.n_cut} long texts were cut to their first {cfg.max_chars} characters."
        )
    if split.n_empty:
        warnings.append(f"{split.n_empty} rows without text were skipped.")
    return ResultCard(
        check="split",
        status=status,
        verdict=verdict,
        detail=detail,
        numbers=[
            Number(label="AUC", value=f"{result.auc:.2f}", note="0.50 is chance, 1.00 is perfect"),
            Number(
                label="p-value",
                value=format_p(result.p, len(result.shuffled)),
                note=f"against {len(result.shuffled)} shuffled labellings",
            ),
            Number(
                label="Texts checked",
                value=f"{result.n_members} + {result.n_nonmembers}",
                note="members + non-members",
            ),
        ],
        evidence=[
            ShuffleEvidence(
                real=round(result.auc, 3),
                as_high=result.as_high,
                shuffled=[round(v, 3) for v in result.shuffled],
            )
        ],
        warnings=warnings,
        next_step=next_step,
    )
