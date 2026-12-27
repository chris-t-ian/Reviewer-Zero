"""Every example that the page offers exists and is a card of today's format."""

import re

import pytest
from reviewer_zero.core.cards import ResultCard
from reviewer_zero.core.config import ROOT

PAGES = "\n".join(p.read_text("utf-8") for p in (ROOT / "frontend/src").rglob("*.ts*"))


def test_files_the_page_loads_exist():
    names = {f"{n}.json" for n in re.findall(r"recorded\('(\w+)'\)", PAGES)}
    names |= set(re.findall(r"/examples/([\w.]+)'", PAGES))
    assert names == {"plan.json", "novelty.json", "gutenberg.csv"}
    assert all((ROOT / "data/examples" / n).exists() for n in names)


@pytest.mark.parametrize("name", ["plan", "novelty"])
def test_recorded_cards_are_valid(name):
    text = (ROOT / f"data/examples/{name}.json").read_text("utf-8")
    assert ResultCard.model_validate_json(text).check == name
