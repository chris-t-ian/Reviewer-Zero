"""SQLite on the persistent volume. Holds counts per check and "Was this useful?" answers.

Never store ideas, queries, uploaded texts, telling words or IP addresses here.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from secrets import token_hex

_SCHEMA = """
CREATE TABLE IF NOT EXISTS counts (
    day TEXT NOT NULL, check_name TEXT NOT NULL, n INTEGER NOT NULL,
    PRIMARY KEY (day, check_name)
);
CREATE TABLE IF NOT EXISTS spend (day TEXT PRIMARY KEY, micro_usd INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS feedback (
    id TEXT PRIMARY KEY, day TEXT NOT NULL, check_name TEXT NOT NULL,
    useful INTEGER NOT NULL, comment TEXT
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

    def reserve(self, micro_usd: int, cap_micro_usd: int) -> str | None:
        """Books an amount on today's spending if it still fits under the cap. Returns the day.

        Written before the call, so a crash or restart can only overstate the spending.
        """
        day = today()
        with self._connect() as db:
            db.execute("INSERT OR IGNORE INTO spend VALUES (?, 0)", (day,))
            done = db.execute(
                "UPDATE spend SET micro_usd = micro_usd + ? WHERE day = ? AND micro_usd + ? <= ?",
                (micro_usd, day, micro_usd, cap_micro_usd),
            )
            return day if done.rowcount == 1 else None

    def settle(self, day: str, reserved: int, actual: int) -> None:
        """Replaces a reservation by the real cost."""
        with self._connect() as db:
            db.execute(
                "UPDATE spend SET micro_usd = micro_usd + ? WHERE day = ?", (actual - reserved, day)
            )

    def spent(self, day: str | None = None) -> int:
        with self._connect() as db:
            row = db.execute(
                "SELECT micro_usd FROM spend WHERE day = ?", (day or today(),)
            ).fetchone()
            return row[0] if row else 0

    def add_feedback(self, check: str, useful: bool) -> str:
        key = token_hex(16)
        with self._connect() as db:
            db.execute(
                "INSERT INTO feedback VALUES (?, ?, ?, ?, NULL)", (key, today(), check, useful)
            )
        return key

    def add_comment(self, key: str, comment: str) -> bool:
        """Adds the one optional comment. False if the key is unknown or already has one."""
        with self._connect() as db:
            done = db.execute(
                "UPDATE feedback SET comment = ? WHERE id = ? AND comment IS NULL", (comment, key)
            )
            return done.rowcount == 1

    def feedback(self) -> list[tuple[str, str, bool, str | None]]:
        with self._connect() as db:
            rows = db.execute("SELECT day, check_name, useful, comment FROM feedback ORDER BY day")
            return [(day, check, bool(useful), comment) for day, check, useful, comment in rows]

    def delete_feedback(self) -> int:
        """Deletes every answer and comment, and overwrites their space in the file."""
        with self._connect() as db:
            db.execute("PRAGMA secure_delete = ON")
            n = db.execute("DELETE FROM feedback").rowcount
        with self._connect() as db:
            db.execute("VACUUM")
        return n
