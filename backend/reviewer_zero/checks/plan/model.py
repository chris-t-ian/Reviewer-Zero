"""The structured plan. The model fills it; code draws the diagram and runs the checks on it.

Missing parts are allowed here (0, null, empty text) so that the checks can flag them. Code never
fills a gap silently.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class DataSet(_Strict):
    name: str = Field(max_length=120, description="The dataset, short")
    what: str = Field(max_length=500, description="What is taken from it, and how it is divided")


class Group(_Strict):
    name: str = Field(max_length=80, description="Short name of this condition")
    role: Literal["tested", "baseline"]
    what: str = Field(
        max_length=500,
        description="What happens in it. For a baseline also: which explanation it rules out",
    )


class Metric(_Strict):
    name: str = Field(max_length=200, description="The one primary metric")
    better: Literal["higher", "lower"]


class SampleSize(_Strict):
    n: int | None = Field(ge=0, le=10_000_000, description="Number of units in each group")
    unit: str = Field(max_length=200, description='What is counted, e.g. "texts per group"')


class Plan(_Strict):
    question: str = Field(max_length=400, description="The idea as one testable question")
    rationale: str = Field(max_length=2500)
    data: DataSet
    groups: list[Group] = Field(max_length=6)
    metric: Metric
    seeds: int | None = Field(ge=0, le=1000)
    sample_size: SampleSize
    expected_outcome: str = Field(max_length=1000)
    falsified_if: str = Field(max_length=1000)
    threats_to_validity: list[Annotated[str, StringConstraints(max_length=500)]] = Field(
        max_length=6
    )

    @property
    def baselines(self) -> list[Group]:
        return [g for g in self.groups if g.role == "baseline"]

    @property
    def tested(self) -> list[Group]:
        return [g for g in self.groups if g.role == "tested"]

    def texts(self) -> dict[str, str]:
        """Every free text by the name shown to the reader."""
        return {
            "question": self.question,
            "rationale": self.rationale,
            "data": f"{self.data.name}. {self.data.what}",
            "groups": "\n".join(f"{g.name}: {g.what}" for g in self.groups),
            "metric": self.metric.name,
            "expected outcome": self.expected_outcome,
            "what would prove you wrong": self.falsified_if,
            "threats": "\n".join(self.threats_to_validity),
        }


class ClaimItem(_Strict):
    claim: str = Field(max_length=400, description="The offending words, copied exactly")
    kind: Literal["novelty", "too broad", "result as fact", "beyond measurement", "comparison"]
    problem: str = Field(max_length=400, description="One sentence")
    decision: Literal["flag", "drop"] = Field(
        description="drop if, after writing the problem down, it is not a clear case after all"
    )


class ClaimReview(_Strict):
    items: list[ClaimItem] = Field(max_length=6)


class PlanCheck(_Strict):
    name: str
    status: Literal["ok", "warning", "fail", "unsure"]  # unsure: the check could not run
    message: str
