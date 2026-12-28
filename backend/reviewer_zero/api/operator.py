"""Who runs the app, for the legal notice and the privacy notice.

The details come from environment variables, so they are not in the repository or the page build.
"""

from __future__ import annotations

import os

from fastapi import APIRouter

router = APIRouter()


def _value(name: str) -> str | None:
    return os.environ.get(name, "").strip() or None


@router.get("/api/operator")
def operator() -> dict[str, str | None]:
    """None means not set yet. The page shows a marked gap for it."""
    return {
        "name": _value("LEGAL_NAME"),
        "address": _value("LEGAL_ADDRESS"),
        "email": _value("LEGAL_EMAIL"),
    }
