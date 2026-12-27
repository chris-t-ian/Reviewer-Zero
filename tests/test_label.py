import json
from collections import Counter

import pytest
from fastapi.testclient import TestClient
from reviewer_zero.api.main import create_app
from reviewer_zero.checks.label.lookup import STATUS, label_card, load_labels
from reviewer_zero.core.config import ROOT

LABELS = load_labels(ROOT / "data/labels.json")


def test_all_926_labels_load_and_give_a_card():
    cards = [label_card(r) for r in LABELS.values()]
    assert len(cards) == 926
    assert Counter(c.status for c in cards) == {
        "ok": 316,
        "warning": 434,
        "unsure": 150,
        "fail": 26,
    }


def test_bundled_data_is_the_original():
    assert (ROOT / "data/labels.json").read_bytes() == (
        ROOT / "label-check/labels.json"
    ).read_bytes()


def test_recorded_verdicts_follow_from_the_recorded_counts():
    """Recomputes every verdict from its counts, with the rule in label-check/code/build.py."""
    for r in LABELS.values():
        strong = r["s"][0] / r["s"][1]
        weak = r["k"][0] / r["k"][1] if r["k"][1] >= 3 else None
        if strong < 0.1:
            expected = "wrong"
        elif strong >= 0.9 and weak is not None:
            expected = "top" if weak < 0.5 else "holds"
        else:
            expected = "mixed"
        assert r["v"] == expected and r["v"] in STATUS


def test_card_text_names_the_counts_it_rests_on():
    for r in LABELS.values():
        detail = label_card(r).detail
        assert f"{r['s'][0]} of {r['s'][1]}" in detail and r["w"] in detail
        if r["v"] == "mixed" and r["s"][0] / r["s"][1] >= 0.9:
            assert r["k"][1] < 3 and "too few" in detail


@pytest.fixture(scope="module")
def client():
    with TestClient(create_app()) as c:
        yield c


def test_fukushima_is_wrong(client):
    hits = [x for x in client.get("/api/labels").json() if "fukushima" in x["label"].lower()]
    assert [x["status"] for x in hits] == ["fail"]
    card = client.get(f"/api/labels/{hits[0]['id']}").json()
    assert card["status"] == "fail" and "wrong" in card["verdict"]
    assert "0 of 35" in card["detail"]
    assert not any(s["hit"] for s in card["evidence"][0]["snippets"])


def test_only_chosen_labels_are_counted(client):
    count = client.app.state.store.totals
    before = count().get("label", 0)
    client.get("/api/labels/16689?auto=true")
    assert count().get("label", 0) == before
    client.get("/api/labels/16689")
    assert count()["label"] == before + 1


def test_unknown_feature(client):
    assert client.get("/api/labels/5").status_code == 404
    assert client.get("/api/labels/abc").status_code == 422


def test_answer_then_one_comment_is_kept_across_a_restart(client):
    key = client.post("/api/feedback", json={"check": "split", "useful": False}).json()["id"]
    url = f"/api/feedback/{key}/comment"
    assert client.post(url, json={"comment": "  More tests ä "}).status_code == 200
    assert client.post(url, json={"comment": "again"}).status_code == 409
    assert client.post("/api/feedback/nope/comment", json={"comment": "x"}).status_code == 409
    with TestClient(create_app()) as restarted:
        rows = restarted.app.state.store.feedback()
    assert [r[1:] for r in rows] == [("split", False, "More tests ä")]


@pytest.mark.parametrize(
    "body",
    [{"check": "other", "useful": True}, {"check": "split"},
     {"check": "split", "useful": True, "text": "x"}],
)  # fmt: skip
def test_malformed_answers_are_refused(client, body):
    assert client.post("/api/feedback", json=body).status_code == 422


def test_overlong_comment_is_refused(client):
    key = client.post("/api/feedback", json={"check": "label", "useful": True}).json()["id"]
    r = client.post(f"/api/feedback/{key}/comment", content=json.dumps({"comment": "x" * 1001}))
    assert r.status_code == 422
