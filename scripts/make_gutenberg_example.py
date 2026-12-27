"""Builds data/examples/gutenberg.csv from a checkout of github.com/ethz-spylab/Blind-MIA.

Usage: uv run python scripts/make_gutenberg_example.py <checkout>
The excerpts come from Project Gutenberg books; the other benchmark sets are not bundled.
"""

import csv
import sys
from pathlib import Path

root = Path(sys.argv[1]) / "data/gutenberg"
out = Path(__file__).parents[1] / "data/examples/gutenberg.csv"
with out.open("w", encoding="utf-8", newline="") as f:
    writer = csv.writer(f)
    writer.writerow(["text", "member"])
    for folder, member in (("member", "yes"), ("nonmember", "no")):
        for path in sorted((root / folder).glob("*.txt")):
            writer.writerow([path.read_text("utf-8", errors="ignore"), member])
