"""Reads one paper in a process of its own: e-print on stdin, passages as JSON on stdout.

Sources are untrusted and TeX parsing can take very long or a lot of memory. This process can be
stopped, has limits, and gets no environment variables, so no keys.
"""

from __future__ import annotations

import contextlib
import json
import resource
import subprocess
import sys
from dataclasses import asdict

MAX_SECONDS = 20
MAX_MEMORY = 600_000_000


class Unreadable(Exception):
    """The paper has no usable LaTeX source, or reading it took too long."""


def read_in_process(eprint: bytes) -> tuple[list[dict[str, str]], int]:
    """The passages, and how many were left out because they address a model."""
    try:
        done = subprocess.run(
            [sys.executable, "-m", "reviewer_zero.checks.novelty.read_worker"],
            input=eprint,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,  # may quote the paper
            timeout=MAX_SECONDS,
            env={},
            check=True,
        )
        answer = json.loads(done.stdout)
        return answer["passages"], answer["withheld"]
    except subprocess.TimeoutExpired:
        raise Unreadable("timeout") from None
    except (subprocess.CalledProcessError, ValueError, KeyError) as exc:
        raise Unreadable(type(exc).__name__) from None


def main() -> None:
    with contextlib.suppress(ValueError, OSError):  # macOS does not support it
        resource.setrlimit(resource.RLIMIT_AS, (MAX_MEMORY, MAX_MEMORY))
    from reviewer_zero.checks.novelty.latex import NoLatex, read_paper

    try:
        passages, withheld = read_paper(sys.stdin.buffer.read())
    except NoLatex:
        passages, withheld = [], 0
    json.dump({"passages": [asdict(p) for p in passages], "withheld": withheld}, sys.stdout)


if __name__ == "__main__":
    main()
