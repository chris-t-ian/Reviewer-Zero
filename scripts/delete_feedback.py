"""Deletes all feedback. Counts and spending stay. Comments are never printed.

In the container: .venv/bin/python scripts/delete_feedback.py [--yes]
Without --yes it only says how many entries it would delete.
"""

import argparse
import sys

from reviewer_zero.core.config import data_dir
from reviewer_zero.core.store import Store

parser = argparse.ArgumentParser(description="Deletes all feedback.", allow_abbrev=False)
parser.add_argument("--yes", action="store_true", help="really delete it")
yes = parser.parse_args().yes

path = data_dir() / "reviewer_zero.sqlite3"
if not path.exists():  # or a wrong DATA_DIR would look like "nothing to delete"
    sys.exit(f"No database at {path}")
store = Store(path)
print("Database:", path)  # the live one is on the volume, a laptop has its own
if yes:
    print("Deleted feedback entries:", store.delete_feedback())
else:
    print("Feedback entries that --yes would delete:", len(store.feedback()))
