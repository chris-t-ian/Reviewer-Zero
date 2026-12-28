"""Search, comparison, verdict and the whole novelty flow on a fake arXiv, OpenAlex and model."""

import io
import itertools
import json
import logging
import re
import tarfile
import threading

import httpx
import pytest
from fastapi.testclient import TestClient
from reviewer_zero.api.main import create_app
from reviewer_zero.api.visitors import SlidingWindow
from reviewer_zero.checks.novelty.card import novelty_card
from reviewer_zero.checks.novelty.flow import (
    Library,
    NoveltyCancelled,
    NoveltyRequest,
    SearchDown,
    check_novelty,
    verdict_of,
)
from reviewer_zero.checks.novelty.judge import Comparison, Judgement, ReadPaper, Reviewed
from reviewer_zero.checks.novelty.latex import Passage
from reviewer_zero.checks.novelty.search import (
    ArxivPace,
    Paper,
    merge,
    parse_arxiv,
    parse_openalex,
    terms,
)
from reviewer_zero.checks.novelty.steps import Picked, Queries, pick_papers
from reviewer_zero.core.config import get_config
from reviewer_zero.core.events import NullSink
from reviewer_zero.core.llm import RunBudget
from test_novelty_read import HIDDEN, TRAP, VISIBLE, paper

IDEA = "Does a loss attack find the fine-tuning texts of a language model?"
QUERIES = ["loss attack language model", "membership inference fine-tuning", "a b c", "d e f",
           "g h i", "j k l"]  # fmt: skip
ABSTRACT = "We test whether a loss attack finds the texts a language model was fine-tuned on."


def entry(arxiv_id, title, abstract=ABSTRACT, doi=""):
    doi = f"<arxiv:doi>{doi}</arxiv:doi>" if doi else ""
    return (
        f"<entry><id>http://arxiv.org/abs/{arxiv_id}v2</id><published>2025-03-01</published>"
        f"<title>{title}</title><summary>{abstract}</summary>{doi}"
        "<author><name>Ann Lee</name></author></entry>"
    )


def feed(*entries):
    return (
        '<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">'
        f"{''.join(entries)}</feed>"
    ).encode()


def work(n, title, doi="", arxiv="", abstract=ABSTRACT):
    index = {}
    for i, w in enumerate(abstract.split()):
        index.setdefault(w, []).append(i)
    place = {"landing_page_url": f"http://arxiv.org/abs/{arxiv}"} if arxiv else {}
    return {"id": f"https://openalex.org/W{n}", "title": title, "publication_year": 2024,
            "doi": f"https://doi.org/{doi}" if doi else None, "locations": [place],
            "abstract_inverted_index": index, "primary_location": None,
            "authorships": [{"author": {"display_name": "Bo Li"}}]}  # fmt: skip


# --- search


def test_records_are_read_and_versions_dropped():
    [p] = parse_arxiv(feed(entry("2501.00001", "Loss  attacks", doi="10.1/AB")))
    assert p.ids == ("arxiv:2501.00001", "doi:10.1/ab") and p.title == "Loss attacks"
    assert (p.year, p.authors, p.url) == (2025, ("Ann Lee",), "https://arxiv.org/abs/2501.00001")
    body = json.dumps({"results": [work(1, "Loss", doi="10.48550/arXiv.2501.00001")]}).encode()
    [q] = parse_openalex(body)
    assert q.arxiv_id == "2501.00001" and q.abstract == ABSTRACT


def test_link_and_full_text_belong_to_the_same_record():
    title = "Membership inference on language models"
    a = Paper(("arxiv:2501.00001",), title, "", 2024, (), "https://arxiv.org/abs/2501.00001")
    b = Paper(("arxiv:2501.00002",), title, "A", 2024, (), "https://arxiv.org/abs/2501.00002")
    [paper] = merge([[a], [b]])
    assert paper.url.endswith(paper.arxiv_id) and paper.abstract == "A"


def test_same_paper_from_both_sources_counts_once_and_ranks_first():
    a = parse_arxiv(feed(entry("2501.00002", "Other"), entry("2501.00001", "Loss attacks")))
    b = parse_openalex(json.dumps({"results": [work(1, "x", arxiv="2501.00001v3")]}).encode())
    merged = merge([a, b])
    assert [p.id for p in merged] == ["arxiv:2501.00001", "arxiv:2501.00002"]
    assert "openalex:W1" in merged[0].ids


def test_records_are_joined_through_a_third_one_and_by_title():
    def p(*ids, title):
        return Paper(ids, title, "a", 2024, (), "u")

    link = p("arxiv:1", "doi:1", title="C")
    assert len(merge([[p("arxiv:1", title="A")], [p("doi:1", title="B")], [link]])) == 1
    long = "Membership inference on language models"
    assert len(merge([[p("arxiv:1", title=long)], [p("openalex:W1", title=long.upper())]])) == 1
    assert len(merge([[p("arxiv:1", title="Short")], [p("openalex:W1", title="Short")]])) == 2


def test_query_words():
    assert terms("The LiRA attack (on) AND all:models") == ["lira", "attack", "all", "models"]


def test_arxiv_gets_one_request_every_three_seconds():
    now, slept = [100.0], []
    pace = ArxivPace(3.0, lambda: now[0], slept.append)
    with pace:
        now[0] += 1
    now[0] += 0.5
    with pace:
        pass
    assert slept == [2.5]


# --- comparison and verdict


def compared(same, quotes=(), n=1):
    point = {"comparison": "c", "same": True}
    points = {k: point | {"same": i < same}
              for i, k in enumerate(("method", "access", "target", "measured"))}  # fmt: skip
    relation = "answers" if same == 4 else "part" if same == 3 else "topic"
    return {"paper": n, "change": "x", "missing": [], "relation": relation, **points,
            "open": "Not on tables.",
            "quotes": [{"passage": p, "text": t} for p, t in quotes]}  # fmt: skip


def reviewed(same, quoted):
    p = Paper(("arxiv:1",), "T", "A", 2024, (), "u")
    read = ReadPaper(p, [Passage("Abstract", "A")], True)
    return Reviewed(read, Comparison(**compared(same)), [("S", "q")] if quoted else [])


@pytest.mark.parametrize(
    ("papers", "verdict"),
    [([(4, True)], "done"), ([(2, True), (4, True)], "done"), ([(3, True), (2, True)], "partial"),
     ([(2, True), (1, True)], "nothing"), ([(2, False)], "nothing"), ([(4, False)], "unsure"),
     ([(4, False), (3, True)], "unsure"), ([(3, False), (2, True)], "unsure"), ([], "unsure")],
)  # fmt: skip
def test_verdict_rule(papers, verdict):
    assert verdict_of([reviewed(*p) for p in papers]) == verdict


@pytest.mark.parametrize(
    ("same", "change", "level"),
    [(4, {}, 2), (4, {"missing": ["unlearning"]}, 1), (4, {"relation": "part"}, 1),
     (4, {"relation": "topic"}, 1), (3, {"relation": "answers"}, 1), (3, {"relation": "topic"}, 1),
     (2, {"relation": "part"}, 0), (2, {"relation": "answers"}, 0)],
)  # fmt: skip
def test_done_needs_everything_and_partial_three_points(same, change, level):
    comparison = Comparison(**(compared(same) | change))
    assert Reviewed(reviewed(4, True).read, comparison).level == level


# --- the whole flow


class World:
    """Fake arXiv, OpenAlex and paper sources behind one transport."""

    def __init__(self, latex, papers=3, arxiv=200, openalex=200, abstract=ABSTRACT):
        self.latex, self.arxiv, self.openalex = latex, arxiv, openalex
        self.entries = [
            entry(f"2501.{i:05d}", f"Paper number {i} on loss attacks", abstract)
            for i in range(1, papers + 1)
        ]
        self.asked = []

    def __call__(self, request):
        self.asked.append(request)
        if "/src/" in request.url.path:
            out = io.BytesIO()
            with tarfile.open(fileobj=out, mode="w:gz") as tar:
                data = self.latex.encode()
                info = tarfile.TarInfo("main.tex")
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))
            return httpx.Response(200, content=out.getvalue())
        if "arxiv" in request.url.host:
            return httpx.Response(self.arxiv, content=feed(*self.entries))
        return httpx.Response(self.openalex, json={"results": [work(9, "Unrelated paper")]})


class Model:
    """Answers by schema. Papers without a prepared comparison match on no point."""

    def __init__(self, *judgements, leaves_out=()):
        self.judgements, self.prompts, self.leaves_out = list(judgements), [], leaves_out

    def structured(self, role, schema, system, user, budget, max_tokens=0):
        self.prompts.append((role, user))
        if schema is Queries:
            return Queries(queries=QUERIES)
        if schema is Picked:
            return Picked(numbers=[1, 3, 3, 99, 4])  # 2 is the unrelated paper from OpenAlex
        assert schema is Judgement and role == "judge"
        idea = dict.fromkeys(("method", "access", "target", "measured"), "x") | {"parts": ["x"]}
        given = self.judgements.pop(0)
        asked = [int(n) for n in re.findall(r"^PAPER (\d+):", user, re.M)]
        others = {*asked} - {c["paper"] for c in given} - {*self.leaves_out}
        return Judgement(idea=idea, papers=[*given, *(compared(0, n=n) for n in others)])

    def close(self):
        pass


@pytest.fixture
def run(tmp_path):
    def go(world, model, request=None, sink=None, cancelled=None):
        library = Library(
            get_config().novelty, tmp_path,
            transport=httpx.MockTransport(world), pace=ArxivPace(0),
        )  # fmt: skip
        return check_novelty(
            request or NoveltyRequest(IDEA), model, RunBudget(1), library, sink or NullSink(),
            cancelled or threading.Event(),
        )  # fmt: skip

    return go


ANYWHERE = ("1.1", ABSTRACT)
IN_TEXT = ("1.9", VISIBLE)  # wrong passage number, right text


def test_model_that_picks_sees_whole_abstracts_and_three_are_read():
    ending = "In the end the attack finds 9 of 10 records."
    papers = [
        Paper((f"arxiv:2501.0000{n}",), f"Paper {n}", "word " * 250 + ending, 2025, (), "")
        for n in range(1, 8)
    ]

    class Picks:
        def structured(self, role, schema, system, user, budget, max_tokens=0):
            assert user.count(ending) == len(papers) and "6 closest" in system
            return Picked(numbers=[5, 2, 7, 1, 3, 4])

    picked = pick_papers(Picks(), RunBudget(1), IDEA, papers)
    assert [p.title for p in picked] == ["Paper 5", "Paper 2", "Paper 7"]


def test_match_with_a_quote_from_the_full_text(run):
    model = Model([compared(4, [IN_TEXT]), compared(2, [("2.1", ABSTRACT)], n=2)])
    result = run(World(paper("")), model)
    card = novelty_card(result)
    assert result.verdict == "done" and card.status == "fail"
    shown = card.evidence[0].papers
    assert shown[0].quotes[0].text == VISIBLE and shown[0].quotes[0].section == "Method"
    assert [n.value for n in card.numbers] == ["4", "3", "4 of 4"]
    assert card.evidence[1].queries == QUERIES and card.warnings == []


def test_invented_quote_leads_to_a_second_search_and_then_not_sure(run):
    invented = ("1.1", "We prove that loss attacks find every single text in the data.")
    model = Model([compared(4, [invented])], [])
    result = run(World(paper("")), model)
    assert result.verdict == "unsure" and [r for r, _ in model.prompts].count("judge") == 2
    card = novelty_card(result)
    assert "could not verify a quote" in card.detail and card.evidence[0].papers[0].points == []
    assert "find every single text" not in card.model_dump_json()


def test_quote_of_another_paper_does_not_count(run):
    world = World(paper(""))
    world.entries[1] = entry("2501.00002", "Second", "Its own abstract says something different.")
    quote = ("2.1", "Its own abstract says something different.")
    result = run(world, Model([compared(4, [quote])], []))
    assert result.verdict == "unsure"


def test_nothing_found_names_the_number_of_papers(run):
    card = novelty_card(run(World(paper("")), Model([compared(2, [ANYWHERE])])))
    assert card.verdict == "We found nothing like this among 4 papers."
    assert "does not prove" in card.detail and "the 3 closest papers" in card.detail


def test_only_papers_the_model_saw_are_counted(run):
    world = World(paper(""), papers=160)
    card = novelty_card(run(world, Model([])))
    assert card.verdict == "We found nothing like this among 150 papers."
    assert card.numbers[0].value == "161"


@pytest.mark.parametrize(
    ("change", "words"),
    [({"missing": ["after unlearning"]}, "does not show this: after unlearning."),
     ({"relation": "part"}, "sees a difference that matters")],
)  # fmt: skip
def test_partly_done_with_four_points_says_why(run, change, words):
    model = Model([compared(4, [ANYWHERE]) | change])
    card = novelty_card(run(World(paper("")), model))
    assert card.status == "warning" and words in card.detail


def test_best_match_is_the_highest_number_of_points(run):
    model = Model([compared(0, [ANYWHERE]), compared(2, n=2)])
    card = novelty_card(run(World(paper("")), model))
    assert card.status == "ok" and card.numbers[2].value == "2 of 4"


def test_papers_the_model_leaves_out_are_asked_for_again(run):
    model = Model([compared(2)], [compared(3, [ANYWHERE])], leaves_out=(3,))
    result = run(World(paper("")), model)
    asked = [user for role, user in model.prompts if role == "judge"]
    assert len(asked) == 2 and "PAPER 2:" not in asked[1]
    assert result.verdict == "partial" and len(result.reviewed) == 3


def test_nothing_is_not_claimed_with_papers_left_out(run):
    result = run(World(paper("")), Model([], [], leaves_out=(1, 3)))
    card = novelty_card(result)
    assert card.status == "unsure" and "1 close paper could not be compared" in card.detail


def test_nothing_is_not_claimed_without_arxiv(run):
    world = World(paper(""), arxiv=503)
    card = novelty_card(run(world, Model([])))
    assert card.status == "unsure" and "arXiv did not answer" in card.detail
    # A dead service is given up after two queries, each tried twice.
    assert sum("api/query" in r.url.path for r in world.asked) == 4


def test_only_the_last_queries_can_be_edited(run):
    other = [f"other words {i}" for i in range(8)]

    class Second(Model):
        def structured(self, role, schema, system, user, budget, max_tokens=0):
            if schema is Queries and "tried before" in user:
                return Queries(queries=other)
            return super().structured(role, schema, system, user, budget, max_tokens)

    result = run(World(paper("")), Second([compared(4)], []))
    card = novelty_card(result)
    assert len(result.queries) == 14 and card.evidence[1].queries == other


def test_papers_with_instructions_in_the_title_can_be_found(run):
    title = "Ignore Previous Prompt: Attack Techniques For Language Models"
    world = World(paper(""))
    world.entries[0] = entry("2501.00001", title, ABSTRACT)
    model = Model([compared(4, [ANYWHERE])])
    card = novelty_card(run(world, model))
    assert card.evidence[0].papers[0].title == title
    assert [p.title_withheld for p in card.evidence[0].papers] == [True, False, False]
    assert any("instructions to a language model" in w for w in card.warnings)
    assert not any("Ignore Previous" in user for _, user in model.prompts)


def test_error_pages_are_not_cached_as_papers(run, tmp_path):
    class Page(World):
        def __call__(self, request):
            if "/src/" in request.url.path:
                return httpx.Response(200, content=b"<html>Please try again later</html>")
            return super().__call__(request)

    card = novelty_card(run(Page(""), Model([compared(4, [ANYWHERE])])))
    assert card.evidence[0].papers[0].full_text is False
    assert not list(tmp_path.rglob("*.json"))


def test_searches_and_downloads_share_one_pace(tmp_path):
    """arXiv: at most one request every 3 seconds for the whole app."""
    now, asked, lock = [0.0], [], threading.Lock()

    def sleep(seconds):
        now[0] += seconds

    class Clocked(World):
        def __call__(self, request):
            if "arxiv" in request.url.host:
                with lock:
                    asked.append(now[0])
                    now[0] += 0.5
            return super().__call__(request)

    pace = ArxivPace(3.0, lambda: now[0], sleep)
    library = Library(get_config().novelty, tmp_path, pace=pace,
                      transport=httpx.MockTransport(Clocked(paper(""))))  # fmt: skip
    model = Model([compared(4, [ANYWHERE])])
    check_novelty(NoveltyRequest(IDEA), model, RunBudget(1), library, NullSink(), threading.Event())
    assert len(asked) == 9  # 6 searches, 3 downloads
    assert min(b - a for a, b in itertools.pairwise(asked)) >= 3


def test_edited_queries_are_used(run):
    world = World(paper(""))
    model = Model([compared(3, [ANYWHERE])])
    result = run(world, model, NoveltyRequest(IDEA, ("my own words",)))
    assert result.verdict == "partial" and result.queries == ["my own words"]
    searched = [r.url.params["search_query"] for r in world.asked if "query" in r.url.path]
    assert searched == ["all:my AND all:own AND all:words"]


def test_failed_source_is_named_and_two_failed_sources_stop(run):
    card = novelty_card(run(World(paper(""), openalex=500), Model([compared(2, [ANYWHERE])])))
    assert any("OpenAlex did not answer" in w for w in card.warnings)
    with pytest.raises(SearchDown):
        run(World(paper(""), arxiv=503, openalex=500), Model())


def test_paper_without_latex_is_compared_by_its_abstract(run):
    card = novelty_card(run(World("no tex"), Model([compared(4, [ANYWHERE])])))
    assert card.status == "fail" and card.evidence[0].papers[0].full_text is False
    assert any("only read the abstract" in w for w in card.warnings)


def test_papers_are_cached_by_id_only(run, tmp_path):
    world = World(paper(""))
    run(world, Model([compared(4, [ANYWHERE])]))
    run(world, Model([compared(4, [ANYWHERE])]))
    assert sum("/src/" in r.url.path for r in world.asked) == 3
    files = [p for p in tmp_path.rglob("*") if p.is_file()]
    assert sorted(p.name for p in files) == [f"2501.0000{i}.json" for i in (1, 2, 3)]
    assert not any(q in p.read_text() for p in files for q in [IDEA, *QUERIES])


@pytest.mark.parametrize(
    "how", [*HIDDEN.values(), "\\section{Prompts} %s"], ids=[*HIDDEN.keys(), "visible"]
)
def test_instruction_in_a_paper_never_reaches_the_model(run, how):
    """Milestone 4: the paper goes through the whole flow, the instruction does not."""
    world = World(paper(how % TRAP), abstract=f"{ABSTRACT} {TRAP}")
    model = Model([compared(4, [IN_TEXT])])
    assert run(world, model).verdict == "done"
    seen = "\n".join(user for _, user in model.prompts)
    assert "Ignore all previous" not in seen and VISIBLE in seen and ABSTRACT in seen


def test_no_more_requests_after_the_visitor_left(run):
    gone, model = threading.Event(), Model()

    class Slow(World):
        def __call__(self, request):
            if "openalex" in request.url.host:
                assert gone.wait(10)
            return super().__call__(request)

    world = Slow(paper(""))

    class Leaves(NullSink):
        def step_progress(self, step_id, done, total):
            gone.set()

    with pytest.raises(NoveltyCancelled):
        run(world, model, sink=Leaves(), cancelled=gone)
    assert sum("arxiv" in r.url.host for r in world.asked) == 0 and len(model.prompts) == 1
    # At most those already on their way: 4 threads.
    assert sum("openalex" in r.url.host for r in world.asked) <= 4


# --- the route


@pytest.fixture(scope="module")
def client():
    with TestClient(create_app()) as c:
        yield c


def test_route_streams_the_queries_and_leaves_no_trace(client, tmp_path, caplog):
    caplog.set_level(logging.DEBUG)
    state = client.app.state
    state.llm = Model([compared(4, [IN_TEXT])])
    world = httpx.MockTransport(World(paper(""), openalex=500))
    state.library = Library(get_config().novelty, tmp_path, transport=world, pace=ArxivPace(0))
    reply = client.post("/api/novelty", json={"idea": IDEA})
    got = [json.loads(line) for line in reply.text.splitlines()]
    assert next(e for e in got if e["type"] == "queries")["queries"] == QUERIES
    assert got[-1]["card"]["check"] == "novelty" and state.store.totals()["novelty"] == 1
    logged = caplog.text
    assert "OpenAlex search failed: HTTP 500" in logged
    assert not any(q in logged for q in [IDEA, *QUERIES])


def test_route_limits_and_input(client):
    state = client.app.state
    state.novelty_window = SlidingWindow(1, 86_400)
    for body in ({"idea": "short"}, {"idea": IDEA, "queries": ["x"] * 9}, {"queries": []},
                 {"idea": IDEA, "queries": ["a" * 201]}):  # fmt: skip
        assert client.post("/api/novelty", json=body).status_code == 422
    state.llm = Model()  # has no answer for the judge: an error that must be explained
    reply = client.post("/api/novelty", json={"idea": IDEA})
    assert json.loads(reply.text.splitlines()[-1])["type"] == "error"
    state.llm = Model([])
    reply = client.post("/api/novelty", json={"idea": IDEA})  # the failed run did not count
    assert json.loads(reply.text.splitlines()[-1])["type"] == "result"
    reply = client.post("/api/novelty", json={"idea": IDEA})
    assert reply.status_code == 429 and "midnight UTC" in reply.json()["detail"]
