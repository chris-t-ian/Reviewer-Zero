from collections import Counter

import pytest
from fastapi.testclient import TestClient
from reviewer_zero.api.main import create_app
from reviewer_zero.checks.label.lookup import STATUS, _is_word_itself, label_card, load_labels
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


def test_each_status_has_its_own_sentence_and_counts():
    start = {"wrong": "This label is wrong.", "top": "This label holds only when",
             "holds": "This label holds.", "mixed": "It is unclear"}  # fmt: skip
    for r in LABELS.values():
        card = label_card(r)
        assert card.verdict.startswith(start[r["v"]])
        if r["v"] in ("top", "holds"):
            assert f"{r['k'][0]} of {r['k'][1]} weak" in card.detail


def test_letters_inside_longer_words_are_named():
    def warned(feature):
        return any("longer word" in w for w in label_card(LABELS[feature]).warnings)

    assert warned(22489) and warned(11194)  # "our" in "Bourbon", "ang" in "Orang"
    assert sum(warned(f) for f in LABELS) < 60
    assert _is_word_itself("our", "in ", "our", " house")
    assert _is_word_itself("top", "the ", "tops", ".")
    assert not _is_word_itself("our", "B", "our", "bon")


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
    url = "/api/feedback/comment"  # the host logs URLs, so the id is not in there
    assert client.post(url, json={"id": key, "comment": "  More tests ä "}).status_code == 200
    assert client.post(url, json={"id": key, "comment": "again"}).status_code == 409
    assert client.post(url, json={"id": "nope", "comment": "x"}).status_code == 409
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
    r = client.post("/api/feedback/comment", json={"id": key, "comment": "x" * 1001})
    assert r.status_code == 422


@pytest.mark.parametrize("path", ["/api/feedback", "/api/feedback/comment", "/api/plan"])
def test_large_bodies_are_cut_off_while_they_arrive(client, path):
    sent = 0

    def chunks():  # no content-length
        nonlocal sent
        for _ in range(500):
            sent += 10_000
            yield b"x" * 10_000

    r = client.post(path, content=chunks())
    assert r.status_code == 413 and len(r.content) < 200


def test_refused_input_is_not_repeated(client):
    start = '{"id": "nope", "comment": '
    for body in (start + '"MARKER", "extra": 1}', start + '"\\ud800MARKER"}', "MARKER"):
        r = client.post("/api/feedback/comment", content=body)
        assert r.status_code in (409, 422) and "MARKER" not in r.text
