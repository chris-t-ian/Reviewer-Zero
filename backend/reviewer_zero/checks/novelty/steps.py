"""The model calls of the novelty check: write queries, pick papers."""

from __future__ import annotations

from functools import cache
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from reviewer_zero.checks.novelty.search import Paper
from reviewer_zero.core.llm import LLMClient, RunBudget
from reviewer_zero.core.text import data_block, new_boundary

Query = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=120)]
PICKED = 3
NAMED = 6  # papers the model names, closest first; the first PICKED are read
MAX_LISTED = 150  # papers shown to the model that picks
ABSTRACT_CHARS = 1500  # 700 cut off the results in 98 % of the abstracts


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Queries(_Strict):
    queries: list[Query] = Field(min_length=6, max_length=8)


class Picked(_Strict):
    numbers: list[int] = Field(max_length=NAMED, description="Numbers of the closest papers")


@cache
def prompt(name: str) -> str:
    return (Path(__file__).parent / "prompts" / f"{name}.md").read_text("utf-8")


def write_queries(
    llm: LLMClient, budget: RunBudget, idea: str, tried: list[str] | None = None
) -> list[str]:
    boundary = new_boundary()
    user = data_block(boundary, "idea", idea)
    if tried:
        user += "\n\n" + data_block(boundary, "queries tried before", "\n".join(tried))
        user += "\n\nThe earlier queries did not find the right papers. Write different ones."
    found = llm.structured("main", Queries, prompt("queries"), user, budget, max_tokens=600)
    return list(dict.fromkeys(found.queries))


def pick_papers(llm: LLMClient, budget: RunBudget, idea: str, papers: list[Paper]) -> list[Paper]:
    listed = papers[:MAX_LISTED]
    if len(listed) <= PICKED:
        return listed
    boundary = new_boundary()
    entries = "\n\n".join(
        f"[{i}] {p.model_title} ({p.year or 'no year'})\n{p.abstract[:ABSTRACT_CHARS]}"
        for i, p in enumerate(listed, 1)
    )
    user = f"{data_block(boundary, 'idea', idea)}\n\n{data_block(boundary, 'papers', entries)}"
    answer = llm.structured("main", Picked, prompt("pick"), user, budget, max_tokens=300)
    numbers = [n for n in dict.fromkeys(answer.numbers) if 1 <= n <= len(listed)]
    return [listed[n - 1] for n in numbers[:PICKED]] or listed[:PICKED]
