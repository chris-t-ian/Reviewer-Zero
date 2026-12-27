import threading

import numpy as np
import pytest
from reviewer_zero.checks.split.card import split_card
from reviewer_zero.checks.split.classifier import (
    CheckCancelled,
    NoWordsError,
    ShufflePool,
    SplitResult,
    check_split,
)
from reviewer_zero.checks.split.parse import parse_split
from reviewer_zero.core.config import ROOT, get_config
from splits import texts, to_csv

CFG = get_config().split


@pytest.fixture(scope="module")
def pool():
    p = ShufflePool(2)
    yield p
    p.close()


def card_for(raw, pool):
    split = parse_split(raw, CFG)
    result = check_split(split.members, split.nonmembers, pool, CFG.shuffles)
    return split_card(result, split, CFG), result


def test_planted_leak_fails(pool):
    card, result = card_for(to_csv(texts(150, 1, " zzmember"), texts(150, 2)), pool)
    assert card.status == "fail" and result.auc > 0.99
    assert card.numbers[1].value == "≤ 0.005"


def test_identical_source_passes(pool):
    card, _ = card_for(to_csv(texts(150, 3), texts(150, 4)), pool)
    assert card.status == "ok"


def test_gutenberg_example_matches_the_benchmark_run(pool):
    raw = (ROOT / "data/examples/gutenberg.csv").read_bytes()
    card, result = card_for(raw, pool)
    assert card.status == "fail"
    assert result.auc == pytest.approx(0.970, abs=0.01)
    assert [n.label for n in card.numbers[:2]] == ["AUC", "p-value"]


def test_p_value_and_count_match_a_hand_count():
    """Hand count on fixed AUCs: 3 of 19 shuffles reach the real AUC, so p = (3 + 1) / (19 + 1)."""

    class Fixed:
        def run(self, x, labels, sink, cancelled):
            assert [sorted(y) for y in labels] == [[0.0] * 100 + [1.0] * 100] * 19
            return np.array([2.0, 2.0, 1.5] + [-1.0] * 16)

    result = check_split(texts(100, 1), texts(100, 2), Fixed(), 19)
    assert (result.as_high, result.p) == (3, 0.2)


def test_dead_worker_is_replaced_without_an_error():
    pool = ShufflePool(2)
    try:
        pool.warm_up()
        for process in list(pool._pool._processes.values()):
            process.kill()
        assert len(check_split(texts(100, 1), texts(100, 2), pool, 20).shuffled) == 20
    finally:
        pool.close()


def test_texts_without_common_words(pool):
    with pytest.raises(NoWordsError):
        check_split([f"a{i}x" for i in range(100)], [f"b{i}y" for i in range(100)], pool, 10)


def test_cancel_stops_the_shuffles(pool):
    gone = threading.Event()
    gone.set()
    with pytest.raises(CheckCancelled):
        check_split(texts(100, 1), texts(100, 2), pool, 200, cancelled=gone)


@pytest.mark.parametrize(
    ("auc", "p", "status"),
    [
        (0.97, 0.005, "fail"),
        (0.53, 0.025, "warning"),
        (0.62, 0.0547, "ok"),
        (0.596, 0.01, "fail"),
        (0.594, 0.01, "warning"),
        (0.60, 10 / 201, "fail"),
    ],
)
def test_verdict_rules(auc, p, status):
    split = parse_split(to_csv(texts(150, 1), texts(150, 2)), CFG)
    assert split_card(SplitResult(auc, p, 0, [0.5] * 200, 150, 150), split, CFG).status == status
