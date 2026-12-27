"""The model client on a fake transport: no network, no key."""

import json
import logging
import sqlite3

import httpx
import pytest
from pydantic import BaseModel
from reviewer_zero.core.config import get_config
from reviewer_zero.core.llm import (
    DailyCapReached,
    LLMClient,
    LLMError,
    LLMUnavailable,
    RunBudget,
    RunCapReached,
)
from reviewer_zero.core.store import Store

CONFIG = get_config().llm


class Answer(BaseModel):
    n: int


def endpoints(**change):
    return [
        {"name": f"X | {m.id}", "tag": f"{p}/fp8", "safety_retention": False} | change
        for m in CONFIG.models.values()
        for p in m.providers
    ]


class Fake:
    """Answers the endpoint list and then one prepared reply per model call."""

    def __init__(self, tmp_path, *replies, listed=None, config=CONFIG):
        self.replies, self.bodies, self.slept = list(replies), [], []
        self.listed = endpoints() if listed is None else listed
        self.store = Store(tmp_path / "llm.sqlite3")
        self.client = LLMClient(
            config, self.store, key="KEY", transport=httpx.MockTransport(self.handle),
            sleep=self.slept.append,
        )  # fmt: skip

    def handle(self, request):
        if request.url.path.endswith("/endpoints/zdr"):
            if self.listed == "down":
                return httpx.Response(500)
            return httpx.Response(200, json={"data": self.listed})
        self.bodies.append(json.loads(request.content))
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    def ask(self, role="main", budget=None, prompt="PROMPT-MARKER"):
        return self.client.structured(role, Answer, "system", prompt, budget or RunBudget(1), 100)


def ok(arguments='{"n": 3}', cost=0.001):
    call = {"function": {"name": "answer", "arguments": arguments}}
    return httpx.Response(
        200, json={"choices": [{"message": {"tool_calls": [call]}}], "usage": {"cost": cost}}
    )


def test_request_names_retention_free_providers_and_books_the_real_cost(tmp_path):
    fake, budget = Fake(tmp_path, ok()), RunBudget(1)
    assert fake.ask(budget=budget).n == 3
    main = CONFIG.models["main"]
    assert fake.bodies[0]["model"] == main.id
    assert fake.bodies[0]["provider"] == {
        "only": main.providers, "zdr": True, "data_collection": "deny",
    }  # fmt: skip
    assert budget.usd == 0.001 and fake.store.spent() == 1000


def test_provider_with_safety_retention_is_dropped(tmp_path):
    listed = endpoints()
    listed[0]["safety_retention"] = True
    fake = Fake(tmp_path, ok(), listed=listed)
    fake.ask()
    assert fake.bodies[0]["provider"]["only"] == CONFIG.models["main"].providers[1:]


@pytest.mark.parametrize(
    "listed", ["down", [], endpoints(safety_retention=True), endpoints(safety_retention=None)]
)
def test_no_call_without_a_proven_provider(tmp_path, listed):
    fake = Fake(tmp_path, listed=listed)
    assert not fake.client.available("main")
    with pytest.raises(LLMUnavailable):
        fake.ask()
    assert fake.bodies == [] and fake.store.spent() == 0


def test_no_call_without_a_key(tmp_path):
    fake = Fake(tmp_path)
    fake.client._key = ""
    with pytest.raises(LLMUnavailable):
        fake.ask()


def test_run_cap_and_daily_cap_stop_before_the_call(tmp_path):
    fake = Fake(tmp_path)
    with pytest.raises(RunCapReached):
        fake.ask(budget=RunBudget(0.00001))
    small = Fake(tmp_path, config=CONFIG.model_copy(update={"daily_cap_usd": 0.00001}))
    budget = RunBudget(1)
    with pytest.raises(DailyCapReached):
        small.ask(budget=budget)
    assert fake.bodies == small.bodies == [] and fake.store.spent() == 0 and budget.usd == 0


def test_daily_cap_counts_earlier_calls(tmp_path):
    fake = Fake(tmp_path, ok(cost=CONFIG.daily_cap_usd), ok())
    fake.ask()
    with pytest.raises(DailyCapReached):
        fake.ask()
    assert len(fake.bodies) == 1


def test_server_errors_are_retried_and_others_are_not(tmp_path):
    fake = Fake(tmp_path, httpx.Response(429), httpx.Response(503), ok())
    assert fake.ask().n == 3 and fake.slept == [2.0, 4.0]
    fake = Fake(tmp_path, httpx.Response(400))
    with pytest.raises(LLMError, match="HTTP 400"):
        fake.ask()
    assert len(fake.bodies) == 1


def test_lost_answers_count_with_their_worst_case(tmp_path):
    fake, budget = Fake(tmp_path, *[httpx.ReadTimeout("PROMPT-MARKER")] * 3), RunBudget(1)
    with pytest.raises(LLMError, match="ReadTimeout") as caught:
        fake.ask(budget=budget)
    assert "MARKER" not in str(caught.value)
    assert budget.usd > 0 and fake.store.spent() == budget.spent


def test_invalid_answer_is_sent_back_once(tmp_path):
    fake = Fake(tmp_path, ok('{"n": "many"}'), ok())
    assert fake.ask().n == 3
    assert "n: Input should be a valid integer" in fake.bodies[1]["messages"][-1]["content"]
    with pytest.raises(LLMError, match="no valid Answer"):
        Fake(tmp_path, ok("no"), ok("no")).ask()


def test_prompts_and_answers_are_never_logged_or_stored(tmp_path, caplog, capsys):
    caplog.set_level(logging.DEBUG)
    replies = [ok('{"n": "ANSWER-MARKER"}'), httpx.Response(500, text="ANSWER-MARKER"), ok("x")]
    with pytest.raises(LLMError) as caught:
        Fake(tmp_path, *replies).ask()
    out = capsys.readouterr()
    text = caplog.text + str(caught.value) + out.out + out.err
    text += "\n".join(sqlite3.connect(tmp_path / "llm.sqlite3").iterdump())
    assert "MARKER" not in text
