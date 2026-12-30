"""The published evaluation works in a fresh clone, where reference/ is missing."""

import json
import runpy
import shutil
import sys

import pytest
from reviewer_zero.core.config import ROOT


@pytest.fixture
def run(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(ROOT / "evals"))
    import run_novelty

    monkeypatch.setattr(run_novelty, "IDEAS", tmp_path / "missing")
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)

    def start(*args: object) -> None:
        monkeypatch.setattr(sys, "argv", ["run_novelty.py", *map(str, args)])
        run_novelty.main()

    return start


def test_the_published_number_can_be_scored_again(run, tmp_path, capsys):
    out = tmp_path / "out.json"
    shutil.copy(ROOT / "docs/results/novelty_new.json", out)
    run(out, 3, 1, "new")
    text = capsys.readouterr().out
    assert "verdict exactly as expected, all: 23 of 30" in text  # as in README.md
    assert "verdict exactly as expected, done: 11 of 15" in text
    assert "runs 30" in text


@pytest.mark.parametrize("ids", [[], ["test-01"]])
def test_old_ideas_are_named_as_missing(run, tmp_path, ids):
    with pytest.raises(SystemExit, match="not part of the repository"):
        run(tmp_path / "out.json", 1, 1, *ids)


def test_without_a_key_nothing_is_saved_as_a_miss(run, tmp_path):
    out = tmp_path / "out.json"
    with pytest.raises(SystemExit, match="30 runs are missing"):
        run(out, 3, 1, "new")
    assert not out.exists()


@pytest.mark.parametrize("script", ["replay_search", "replay_judge"])
def test_replays_without_a_key_stop_before_saving(run, monkeypatch, tmp_path, capsys, script):
    saved, out = ROOT / "docs/results/novelty_new.json", tmp_path / "out.json"
    searches = tmp_path / "searches.json"
    searches.write_text("{}")
    files = [searches, saved, out] if script == "replay_search" else [saved, out]
    monkeypatch.setattr(sys, "argv", [script, *map(str, files)])
    with pytest.raises(SystemExit, match="28 runs are missing"):
        runpy.run_path(str(ROOT / f"evals/{script}.py"), run_name="__main__")
    assert "2 runs that had ended with an error are left out" in capsys.readouterr().out
    assert not out.exists()


@pytest.fixture
def judged(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "evals"))
    import second_judge

    results = ROOT / "docs/results"
    rows = json.loads((results / "plan_quality.json").read_text("utf-8"))
    second = json.loads((results / "plan_quality_second_judge.json").read_text("utf-8"))
    return second_judge, rows, second


def test_the_published_agreement_of_the_judges_can_be_computed_again(judged):
    module, rows, second = judged
    text = module.compare(rows, second, module.load_cases())
    assert "81 runs, 1213 answers, agreement 0.82, kappa 0.64" in text  # docs/development.md
    assert "+0.04 [-0.03, +0.11]" in text


def test_only_runs_that_the_second_judge_graded_completely_are_compared(judged):
    module, rows, second = judged
    gone = second[0]
    left = module.with_grades(rows, second[1:])
    assert len(left) == 80
    assert (gone["id"], gone["run"]) not in {(r["id"], r["run"]) for r in left}
