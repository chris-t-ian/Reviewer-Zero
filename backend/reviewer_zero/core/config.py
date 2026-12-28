"""App configuration from config/app.yaml plus a few environment variables."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict

ROOT = Path(os.environ.get("APP_ROOT") or Path(__file__).resolve().parents[3])


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class SplitConfig(_Strict):
    shuffles: int
    alpha: float
    strong_auc: float
    min_per_group: int
    small_per_group: int
    max_per_group: int
    max_chars: int
    max_upload_mb: float
    upload_timeout_s: float
    per_hour: int
    waiting: int
    uploads: int
    uploads_per_hour: int


class ModelConfig(_Strict):
    id: str
    providers: list[str]
    usd_per_1m_in: float
    usd_per_1m_out: float
    temperature: float | None


class LLMConfig(_Strict):
    base_url: str
    timeout_s: float
    daily_cap_usd: float
    models: dict[Literal["main", "judge", "critic"], ModelConfig]


class PlanConfig(_Strict):
    max_idea_chars: int
    max_change_chars: int
    per_day: int
    run_cap_usd: float
    running: int
    waiting: int


class NoveltyConfig(_Strict):
    max_idea_chars: int
    per_day: int
    run_cap_usd: float
    waiting: int
    results_per_query: int
    arxiv_api: str
    arxiv_source: str
    openalex_api: str


class ChatConfig(_Strict):
    per_day: int
    run_cap_usd: float


class LabelConfig(_Strict):
    per_minute: int


class FeedbackConfig(_Strict):
    per_hour: int
    max_comment_chars: int


class LegalConfig(_Strict):
    # Only the page shows these. A line without a value is None.
    name: str | None
    address: str | None
    email: str | None


class AppConfig(_Strict):
    name: str
    subtitle: str
    headline: str
    legal: LegalConfig
    split: SplitConfig
    llm: LLMConfig
    plan: PlanConfig
    novelty: NoveltyConfig
    chat: ChatConfig
    label: LabelConfig
    feedback: FeedbackConfig


@lru_cache
def get_config() -> AppConfig:
    return AppConfig.model_validate(yaml.safe_load((ROOT / "config/app.yaml").read_text("utf-8")))


def data_dir() -> Path:
    """Persistent directory: the Railway volume in production, var/ locally."""
    path = Path(os.environ.get("DATA_DIR") or ROOT / "var")
    path.mkdir(parents=True, exist_ok=True)
    return path


def cpu_workers(limit: int = 4) -> int:
    """Worker processes: SPLIT_WORKERS, else the container's CPU quota, else the CPU count."""
    if env := os.environ.get("SPLIT_WORKERS"):
        return max(1, int(env))
    cpus = os.cpu_count() or 1
    try:
        quota, period = Path("/sys/fs/cgroup/cpu.max").read_text().split()
        if quota != "max":
            cpus = max(1, round(int(quota) / int(period)))
    except (OSError, ValueError):
        pass
    return max(1, min(limit, cpus))
