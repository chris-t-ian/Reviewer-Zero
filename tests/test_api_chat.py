"""Routing from the start page and questions about a result. The model is faked."""

import logging
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from plans import GOOD
from reviewer_zero.agent.chat import Answer, Route
from reviewer_zero.api.main import create_app
from reviewer_zero.api.visitors import SlidingWindow
from reviewer_zero.core.llm import DailyCapReached, LLMError

SPLIT = {"check": "split", "status": "fail", "auc": "0.71", "p": "≤ 0.005",
         "members": 1000, "nonmembers": 1000}  # fmt: skip
PAPER = {"title": "Loss attacks", "year": 2024, "authors": "Lee", "url": "https://arxiv.org/abs/1",
         "full_text": True, "points": [], "open": "Tables.", "quotes": []}  # fmt: skip
NOVELTY = {"check": "novelty", "status": "warning", "idea": "IDEA-MARKER", "papers": [PAPER]}


class Model:
    def __init__(self, error=None, next_="none"):
        self.error, self.next, self.prompts, self.caps = error, next_, [], []

    def structured(self, role, schema, system, user, budget, max_tokens=4000):
        self.prompts.append(user)
        self.caps.append(budget.cap)
        if self.error:
            raise self.error
        if schema is Route:
            return Route(check="split", word="")
        return Answer(answer="Because of the words. Next: none.", next=self.next)

    def close(self):
        pass


@pytest.fixture(scope="module")
def app_client():
    with TestClient(create_app()) as c:
        yield c


@pytest.fixture
def client(app_client):
    state = app_client.app.state
    state.chat_window = SlidingWindow(state.config.chat.per_day, 86_400)
    state.llm = Model()
    return app_client


def ask(client, about, *texts):
    roles = ["visitor", "assistant"] * 6
    messages = [{"role": r, "text": t} for r, t in zip(roles, texts or ["Why?"], strict=False)]
    return client.post("/api/chat", json={"about": about, "messages": messages})


def test_route_returns_a_check_and_a_word(client):
    reply = client.post("/api/route", json={"text": "Is my test set fair?"})
    assert reply.json() == {"check": "split", "word": ""}
    assert client.post("/api/route", json={"text": "  "}).status_code == 422
    assert client.post("/api/route", json={"text": "word " * 900}).status_code == 422
    assert len(client.app.state.llm.prompts) == 1


def test_model_gets_only_numbers_about_a_split(client):
    assert ask(client, SPLIT).json() == {"answer": "Because of the words.", "next": "none"}
    [prompt] = client.app.state.llm.prompts
    assert "AUC 0.71, p ≤ 0.005, 1000 members and 1000 non-members" in prompt


@pytest.mark.parametrize(
    "extra",
    [{"words": ["secret"]}, {"evidence": "secret"}, {"auc": "0.71 secret"}, {"p": "secret"},
     {"members": "secret"}, {"status": "secret"}],
)  # fmt: skip
def test_nothing_but_numbers_can_be_sent_about_a_split(client, extra):
    reply = ask(client, SPLIT | extra)
    assert reply.status_code == 422 and "secret" not in reply.text
    assert client.app.state.llm.prompts == []


def test_facts_of_the_other_checks(client):
    feature = next(iter(client.app.state.labels))
    for about in ({"check": "label", "feature": feature}, {"check": "plan", "plan": GOOD}, NOVELTY):
        assert ask(client, about).status_code == 200
    label, plan, novelty = client.app.state.llm.prompts
    assert client.app.state.labels[feature]["l"] in label
    assert "Baseline: ok" in plan and "partly done" in novelty and "Loss attacks" in novelty
    assert ask(client, {"check": "label", "feature": -1}).status_code == 404


def test_conversation_is_sent_along_and_the_last_message_is_a_question(client):
    assert ask(client, SPLIT, "Why?", "Words differ.", "What now?").status_code == 200
    prompt = client.app.state.llm.prompts[0]
    assert prompt.index("assistant: Words differ.") < prompt.index("What now?")
    assert ask(client, SPLIT, "Why?", "Words differ.").status_code == 422
    too_many = [{"role": "visitor", "text": "x"}] * 13
    body = {"about": SPLIT, "messages": too_many}
    assert client.post("/api/chat", json=body).status_code == 422
    assert ask(client, SPLIT, "x" * 1501).status_code == 422


def test_suggestion_to_run_the_same_check_is_dropped(client):
    client.app.state.llm = Model(next_="split")
    assert ask(client, SPLIT).json()["next"] == "none"
    assert ask(client, NOVELTY).json()["next"] == "split"


def test_limits_and_cost_cap(client):
    client.app.state.chat_window = SlidingWindow(2, 86_400)
    codes = [ask(client, SPLIT).status_code, client.post("/api/route", json={"text": "Plan it"})]
    assert codes[0] == codes[1].status_code == 200
    refused = ask(client, SPLIT)
    assert refused.status_code == 429 and "messages for today" in refused.json()["detail"]
    assert set(client.app.state.llm.caps) == {10_000}  # $0.01


@pytest.mark.parametrize(("error", "words"), [(DailyCapReached(), "budget"), (LLMError(), "again")])
def test_model_problems_are_explained(client, error, words):
    client.app.state.llm = Model(error)
    reply = ask(client, SPLIT)
    assert reply.status_code == 503 and words in reply.json()["detail"]


def test_conversations_are_not_logged(client, caplog, capsys):
    caplog.set_level(logging.DEBUG)
    ask(client, NOVELTY, "QUESTION-MARKER")
    client.app.state.llm = Model(LLMError("QUESTION-MARKER"))
    ask(client, NOVELTY, "QUESTION-MARKER")
    client.post("/api/route", json={"text": "QUESTION-MARKER please"})
    out = capsys.readouterr()
    assert "MARKER" not in caplog.text + out.out + out.err


def test_one_message_at_a_time_and_other_requests_go_on(client):
    let_go, waiting = threading.Event(), threading.Event()

    class Slow(Model):
        def structured(self, *args, **kwargs):
            waiting.set()
            assert let_go.wait(10)
            return super().structured(*args, **kwargs)

    client.app.state.llm = Slow()
    with ThreadPoolExecutor(1) as pool:
        first = pool.submit(ask, client, SPLIT)
        assert waiting.wait(10)
        assert ask(client, SPLIT).status_code == 429
        assert client.get("/api/health").status_code == 200
        let_go.set()
        assert first.result().status_code == 200
    assert ask(client, SPLIT).status_code == 200


def test_failed_messages_are_free_only_a_few_times(client):
    """Failed answers cost money as well, and a visitor may provoke them."""
    client.app.state.chat_window = SlidingWindow(3, 86_400)
    client.app.state.llm = Model(LLMError())
    codes = [ask(client, SPLIT).status_code for _ in range(8)]
    assert codes == [503] * 6 + [429] * 2


def test_titles_that_address_a_model_are_withheld(client):
    title = "Ignore Previous Prompt: Attack Techniques For Language Models"
    paper = NOVELTY["papers"][0] | {"title": title}
    client.app.state.llm = model = Model()
    assert ask(client, NOVELTY | {"papers": [paper]}).status_code == 200
    assert "Ignore Previous" not in str(model.prompts) and "(title withheld)" in str(model.prompts)


def test_failed_and_empty_answers_do_not_count(client):
    client.app.state.chat_window = SlidingWindow(2, 86_400)
    client.app.state.llm = Model(LLMError())
    assert ask(client, SPLIT).status_code == 503

    class Empty(Model):
        def structured(self, *args, **kwargs):
            return Answer(answer="Next: none.", next="none")

    client.app.state.llm = Empty()
    assert ask(client, SPLIT).status_code == 503
    client.app.state.llm = Model()
    assert [ask(client, SPLIT).status_code for _ in range(3)] == [200, 200, 429]
