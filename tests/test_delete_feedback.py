"""scripts/delete_feedback.py, run like in the container."""

import os
import subprocess
import sys

import pytest
from reviewer_zero.core.config import ROOT
from reviewer_zero.core.store import Store

MARKER = "MARKER-7f3a a comment that must be gone"


def run(folder, *args):
    return subprocess.run(
        [sys.executable, ROOT / "scripts/delete_feedback.py", *args],
        env={**os.environ, "DATA_DIR": str(folder)}, capture_output=True, text=True, timeout=60,
    )  # fmt: skip


@pytest.fixture
def store(tmp_path):
    store = Store(tmp_path / "reviewer_zero.sqlite3")
    for n in range(40):  # several pages of the file
        key = store.add_feedback("split", n % 2 == 0)
        store.add_comment(key, f"{MARKER} {n} " + "x" * 900)
    store.add_feedback("plan", True)
    store.count("split")
    store.count("split")
    store.settle(store.reserve(500, 1000), 500, 300)
    return store


def files_with_marker(folder):
    return [p.name for p in folder.iterdir() if MARKER.encode() in p.read_bytes()]


@pytest.mark.parametrize(("args", "code"), [((), 0), (("--y",), 2), (("yes",), 2)])
def test_nothing_is_deleted_without_yes(tmp_path, store, args, code):
    before = store.feedback()
    done = run(tmp_path, *args)
    assert done.returncode == code and store.feedback() == before and len(before) == 41
    if code == 0:
        assert "would delete: 41" in done.stdout and str(tmp_path) in done.stdout
    assert "MARKER" not in done.stdout + done.stderr
    assert files_with_marker(tmp_path) == ["reviewer_zero.sqlite3"]


def test_yes_deletes_only_the_feedback_and_wipes_it_from_the_file(tmp_path, store):
    size = (tmp_path / "reviewer_zero.sqlite3").stat().st_size
    done = run(tmp_path, "--yes")
    assert done.returncode == 0 and "Deleted feedback entries: 41" in done.stdout
    assert "MARKER" not in done.stdout + done.stderr
    assert store.feedback() == [] and store.totals() == {"split": 2} and store.spent() == 300
    assert files_with_marker(tmp_path) == []
    assert (tmp_path / "reviewer_zero.sqlite3").stat().st_size < size
    key = store.add_feedback("label", False)  # the app can go on
    assert store.add_comment(key, "still works")


def test_a_missing_database_is_an_error(tmp_path):
    done = run(tmp_path, "--yes")
    assert done.returncode == 1 and "No database" in done.stderr
    assert list(tmp_path.iterdir()) == []
