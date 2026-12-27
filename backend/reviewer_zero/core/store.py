"""SQLite on the persistent volume. Holds anonymous counts only (feedback follows in milestone 2).

Never store ideas, queries, uploaded texts, telling words or IP addresses here.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS counts (
    day TEXT NOT NULL, check_name TEXT NOT NULL, n INTEGER NOT NULL,
    PRIMARY KEY (day, check_name)
);
"""


def today() -> str:
    return datetime.now(UTC).date().isoformat()


class Store:
    def __init__(self, path: Path) -> None:
        self._path = path
        with self._connect() as db:
            db.executescript(_SCHEMA)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self._path, timeout=10)
        try:
            with db:
                yield db
        finally:
            db.close()

    def count(self, check: str) -> None:
        with self._connect() as db:
            db.execute(
                "INSERT INTO counts VALUES (?, ?, 1) "
                "ON CONFLICT (day, check_name) DO UPDATE SET n = n + 1",
                (today(), check),
            )

    def totals(self) -> dict[str, int]:
        with self._connect() as db:
            rows = db.execute("SELECT check_name, SUM(n) FROM counts GROUP BY check_name")
            return dict(rows.fetchall())
