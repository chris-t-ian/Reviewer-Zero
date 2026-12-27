import threading

import numpy as np
import pytest
from reviewer_zero.checks.split.card import split_card
from reviewer_zero.checks.split.classifier import (
    CheckCancelled,
    NoWordsError,
    ShufflePool,
    SplitResult,
    Word,
    check_split,
    telling_words,
)
from reviewer_zero.checks.split.parse import parse_split
from reviewer_zero.core.config import ROOT, get_config
from scipy.sparse import csr_matrix
from sklearn.linear_model import RidgeClassifier
from splits import texts, to_csv

CFG = get_config().split
WORDS = [Word("archive", 0.118, 0.512)]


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
    first = card.evidence[1].words[0]
    assert (first.word, first.members, first.nonmembers) == ("zzmember", 100, 0)


def test_telling_words_are_ranked_by_their_part_of_the_score_gap():
    """Takes each word out of the matrix and measures how much the gap between the groups shrinks.
    The matrix is built so that rankings by weight, by mean gap and by share gap all differ."""
    rng = np.random.default_rng(0)
    y = np.repeat([1.0, 0.0], 200)
    shares = [(0.9, 0.5), (0.75, 0.25), (0.2, 0.05), (0.5, 0.5), (0.3, 0.7), (0.1, 0.35)]
    sizes = [0.2, 0.4, 3.0, 1.0, 0.7, 2.0]
    x = np.column_stack(
        [
            (rng.random(400) < np.where(y == 1, a, b)) * size * rng.uniform(0.5, 1.5, 400)
            for (a, b), size in zip(shares, sizes, strict=True)
        ]
    )
    x[:, 1] = x[:, 0] * 0.5 + x[:, 1]  # correlated words, so weights and gaps disagree
    model = RidgeClassifier(alpha=1.0).fit(x, y)

    def gap(matrix):
        score = model.decision_function(matrix)
        return score[y == 1].mean() - score[y == 0].mean()

    without = [np.where(np.arange(6) == i, 0, x) for i in range(6)]
    part = np.array([gap(x) - gap(m) for m in without])
    share = np.array([(x[y == 1, i] > 0).mean() - (x[y == 0, i] > 0).mean() for i in range(6)])
    mean = np.array([x[y == 1, i].mean() - x[y == 0, i].mean() for i in range(6)])
    order = [i for i in np.argsort(-part) if part[i] > 0 and abs(share[i]) >= 0.05]
    for wrong in (np.abs(model.coef_.ravel()), np.abs(mean), np.abs(share)):
        assert [i for i in np.argsort(-wrong) if i in order] != order
    names = np.array(list("abcdef"))
    assert [w.text for w in telling_words(csr_matrix(x), y, names)] == [names[i] for i in order]


@pytest.mark.parametrize(
    ("auc", "p", "says", "not_says"),
    [(0.97, 0.005, "predicts membership better than chance", "no clear difference"),
     (0.55, 0.02, "slightly better than chance", "no clear difference"),
     (0.51, 0.4, "no clear difference", "better than chance")],
)  # fmt: skip
def test_methods_paragraph_draws_the_conclusion_of_its_status(auc, p, says, not_says):
    split = parse_split(to_csv(texts(150, 1), texts(150, 2)), CFG)
    text = split_card(SplitResult(auc, p, 0, [0.5] * 200, 150, 150, []), split, CFG).copy_text
    assert says in text and not_says not in text
    assert "5-fold" in text and "at most 20,000 words that occur in at least 2 texts" in text
    assert "leaving out" not in text


def test_identical_source_passes(pool):
    card, _ = card_for(to_csv(texts(150, 3), texts(150, 4)), pool)
    assert card.status == "ok"


def test_gutenberg_example_matches_the_benchmark_run(pool):
    raw = (ROOT / "data/examples/gutenberg.csv").read_bytes()
    card, result = card_for(raw, pool)
    assert card.status == "fail"
    assert result.auc == pytest.approx(0.970, abs=0.01)
    assert [n.label for n in card.numbers[:2]] == ["AUC", "p-value"]
    words = {w.word: w for w in card.evidence[1].words}
    assert "archive" in words
    assert (words["archive"].members, words["archive"].nonmembers) == (12, 51)


def test_words_are_shown_on_clear_failures_only():
    split = parse_split(to_csv(texts(150, 1), texts(150, 2)), CFG)
    for auc, p, shown in [(0.97, 0.005, True), (0.53, 0.025, False), (0.7, 0.2, False)]:
        card = split_card(SplitResult(auc, p, 0, [0.5] * 200, 150, 150, WORDS), split, CFG)
        assert ("words" in [e.kind for e in card.evidence]) is shown
        assert "archive" not in card.copy_text


def test_methods_paragraph_repeats_the_numbers_on_the_card():
    raw = to_csv([*texts(1200, 1), texts(1, 1)[0]], texts(150, 2))
    split = parse_split(raw, CFG)
    for auc, p, as_high in [(0.973, 1 / 201, 0), (0.55, 5 / 201, 4), (0.51, 0.4, 79)]:
        result = SplitResult(auc, p, as_high, [0.5] * 200, 1000, 150, [])
        card = split_card(result, split, CFG)
        text, value = card.copy_text, {n.label: n.value for n in card.numbers}
        assert f"AUC of {value['AUC']}." in text
        shown_p = value["p-value"]
        assert (f"(p {shown_p}, " if "≤" in shown_p else f"(p = {shown_p}, ") in text
        assert f"of which {as_high} reached" in text
        assert "1000 members (a random sample of 1200) and 150 non-members." in text
        assert "After leaving out 1 repeated text, we used" in text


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
    assert (
        split_card(SplitResult(auc, p, 0, [0.5] * 200, 150, 150, WORDS), split, CFG).status
        == status
    )
