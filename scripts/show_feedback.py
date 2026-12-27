"""Prints the counts per check and the feedback. In the container: .venv/bin/python scripts/..."""

from reviewer_zero.core.config import data_dir
from reviewer_zero.core.store import Store

store = Store(data_dir() / "reviewer_zero.sqlite3")
print("runs:", store.totals())
for day, check, useful, comment in store.feedback():
    print(day, check, "useful" if useful else "not useful", "|", comment or "")
