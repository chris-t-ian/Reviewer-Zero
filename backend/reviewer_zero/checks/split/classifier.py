"""Can text alone tell members from non-members?

Same method as label-check/code/null.py: TF-IDF and a ridge classifier, 5-fold cross-validated
AUC, judged against the AUCs of the same texts with shuffled labels. No LLM is involved.
"""

from __future__ import annotations

import os
import threading
from concurrent.futures import FIRST_COMPLETED, Future, ProcessPoolExecutor, wait
from concurrent.futures.process import BrokenProcessPool
from dataclasses import dataclass, field
from multiprocessing import get_context

import numpy as np
from scipy.sparse import csr_matrix
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import RidgeClassifier
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import StratifiedKFold, cross_val_predict

from reviewer_zero.core.events import EventSink, NullSink
from reviewer_zero.core.logs import no_core_dumps

CHUNK = 10
FOLDS = 5
MIN_TEXTS = 2  # a word must occur in this many texts
MAX_FEATURES = 20000
MAX_WORDS = 8
MIN_SHARE_GAP = 0.05  # a listed word is at least 5 points more common on one side


class CheckCancelled(Exception):
    """The visitor went away; the remaining shuffles are not run."""


class NoWordsError(ValueError):
    """The texts share no words, so there is nothing to compare."""


@dataclass(frozen=True)
class Word:
    text: str
    members: float  # share of member texts that contain it
    nonmembers: float


@dataclass(frozen=True)
class SplitResult:
    auc: float
    p: float
    as_high: int  # shuffled labellings with an AUC at least as high
    shuffled: list[float] = field(repr=False)
    n_members: int
    n_nonmembers: int
    words: list[Word] = field(repr=False)


def cv_auc(x: csr_matrix, y: np.ndarray, seed: int) -> float:
    folds = StratifiedKFold(FOLDS, shuffle=True, random_state=seed)
    scores = cross_val_predict(
        RidgeClassifier(alpha=1.0), x, y, cv=folds, method="decision_function"
    )
    return float(roc_auc_score(y, scores))


def telling_words(x: csr_matrix, y: np.ndarray, names: np.ndarray) -> list[Word]:
    """The words that add most to the gap between the mean scores of the two groups.

    The classifier's score is a weighted sum over words, so this gap splits exactly into one part
    per word: its weight times the difference of its mean TF-IDF value.
    """
    weights = RidgeClassifier(alpha=1.0).fit(x, y).coef_.ravel()
    member = y == 1
    groups = x[member], x[~member]
    means = [np.asarray(g.mean(axis=0)).ravel() for g in groups]
    shares = [np.asarray((g > 0).mean(axis=0)).ravel() for g in groups]
    part = weights * (means[0] - means[1])
    visible = np.abs(shares[0] - shares[1]) >= MIN_SHARE_GAP
    best = [i for i in np.argsort(-part) if visible[i] and part[i] > 0][:MAX_WORDS]
    return [Word(str(names[i]), float(shares[0][i]), float(shares[1][i])) for i in best]


def shuffled_aucs(x: csr_matrix, labels: list[np.ndarray], seeds: list[int]) -> list[float]:
    return [cv_auc(x, y, k) for y, k in zip(labels, seeds, strict=True)]


def _ready() -> bool:
    return True


class ShufflePool:
    """Long-lived worker processes. They receive the numeric matrix only, through pipes."""

    def __init__(self, workers: int) -> None:
        self.workers = workers
        self._lock = threading.Lock()
        self._pool = self._new()

    def _new(self) -> ProcessPoolExecutor:
        # One BLAS thread per worker, or the workers fight for the same cores.
        for name in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS"):
            os.environ[name] = "1"
        return ProcessPoolExecutor(
            self.workers, mp_context=get_context("spawn"), initializer=no_core_dumps
        )

    def warm_up(self) -> None:
        for f in [self._pool.submit(_ready) for _ in range(self.workers)]:
            f.result()

    def run(
        self,
        x: csr_matrix,
        labels: list[np.ndarray],
        sink: EventSink,
        cancelled: threading.Event,
    ) -> np.ndarray:
        pool = self._pool
        try:
            return self._run(pool, x, labels, sink, cancelled)
        except BrokenProcessPool:  # a worker died, perhaps long ago: start again once
            with self._lock:
                if self._pool is pool:
                    pool.shutdown(wait=False, cancel_futures=True)
                    self._pool = self._new()
            return self._run(self._pool, x, labels, sink, cancelled)

    @staticmethod
    def _run(
        pool: ProcessPoolExecutor,
        x: csr_matrix,
        labels: list[np.ndarray],
        sink: EventSink,
        cancelled: threading.Event,
    ) -> np.ndarray:
        out = np.empty(len(labels))
        jobs: dict[Future[list[float]], list[int]] = {}
        done = 0
        try:
            for start in range(0, len(labels), CHUNK):
                seeds = list(range(start, min(start + CHUNK, len(labels))))
                future = pool.submit(shuffled_aucs, x, [labels[k] for k in seeds], seeds)
                jobs[future] = seeds
            pending = set(jobs)
            while pending:
                finished, pending = wait(pending, timeout=0.5, return_when=FIRST_COMPLETED)
                for future in finished:
                    out[jobs[future]] = future.result()
                    done += len(jobs[future])
                if finished:
                    sink.step_progress("shuffles", done, len(labels))
                if cancelled.is_set():
                    raise CheckCancelled
        finally:
            for future in jobs:
                future.cancel()
        return out

    def close(self) -> None:
        # Waits for the shuffles in progress (seconds), or the workers outlive the server.
        self._pool.shutdown(wait=True, cancel_futures=True)


def check_split(
    members: list[str],
    nonmembers: list[str],
    pool: ShufflePool,
    shuffles: int = 200,
    sink: EventSink | None = None,
    cancelled: threading.Event | None = None,
) -> SplitResult:
    sink = sink or NullSink()
    cancelled = cancelled or threading.Event()
    sink.step_started("classifier", "Train a text classifier on your split")
    y = np.r_[np.ones(len(members)), np.zeros(len(nonmembers))]
    vectorizer = TfidfVectorizer(sublinear_tf=True, min_df=MIN_TEXTS, max_features=MAX_FEATURES)
    try:
        x = vectorizer.fit_transform(members + nonmembers)
    except ValueError:  # empty vocabulary; the original message is not needed
        raise NoWordsError from None
    real = cv_auc(x, y, 0)
    words = telling_words(x, y, vectorizer.get_feature_names_out())
    sink.step_finished("classifier")
    if cancelled.is_set():
        raise CheckCancelled

    sink.step_started("shuffles", f"Repeat it with {shuffles} shuffled labellings")
    rng = np.random.default_rng(0)
    shuffled = pool.run(x, [rng.permutation(y) for _ in range(shuffles)], sink, cancelled)
    sink.step_finished("shuffles")
    as_high = int((shuffled >= real).sum())
    return SplitResult(
        auc=real,
        p=(1 + as_high) / (shuffles + 1),
        as_high=as_high,
        shuffled=[float(v) for v in shuffled],
        n_members=len(members),
        n_nonmembers=len(nonmembers),
        words=words,
    )
