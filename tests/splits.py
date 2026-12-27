"""Synthetic splits for tests."""

import csv
import io

import numpy as np

WORDS = [
    f"{a}{b}"
    for a in ("ba", "ke", "lo", "mi", "nu", "ra", "so", "ti")
    for b in ("dan", "fel", "gor", "hus", "jin", "kap", "lem", "mos", "nit", "pel", "qua", "rov")
]


def texts(n: int, seed: int, extra: str = "") -> list[str]:
    rng = np.random.default_rng(seed)
    return [" ".join(rng.choice(WORDS, 25)) + extra for _ in range(n)]


def to_csv(members: list[str], nonmembers: list[str]) -> bytes:
    out = io.StringIO(newline="")
    writer = csv.writer(out)
    writer.writerow(["text", "member"])
    writer.writerows([[t, "yes"] for t in members] + [[t, "no"] for t in nonmembers])
    return out.getvalue().encode()
