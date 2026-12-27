"""The upload route, including the privacy test behind milestone 1."""

import asyncio
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager

import httpx
import pytest
from fastapi.testclient import TestClient
from reviewer_zero.api.gate import AlreadyRunning, Busy, Gate
from reviewer_zero.api.main import create_app
from reviewer_zero.api.visitors import SlidingWindow
from reviewer_zero.core.config import ROOT
from splits import texts, to_csv

GOOD = to_csv(texts(110, 1), texts(110, 2))


@pytest.fixture(scope="module")
def client():
    with TestClient(create_app()) as c:
        yield c


@pytest.fixture(autouse=True)
def fresh_limits(request):
    if "client" in request.fixturenames:
        state = request.getfixturevalue("client").app.state
        state.split_window = SlidingWindow(state.config.split.per_hour, 3600)
        state.upload_window = SlidingWindow(state.config.split.uploads_per_hour, 3600)


def events(response):
    return [json.loads(line) for line in response.text.splitlines()]


def test_check_streams_progress_and_ends_with_the_card(client):
    got = events(client.post("/api/split", content=GOOD))
    assert got[-1]["type"] == "result" and got[-1]["card"]["check"] == "split"
    assert [e["done"] for e in got if e["type"] == "progress"][-1] == 200


def test_bad_file_is_422_and_frees_the_slot(client):
    for _ in range(3):
        r = client.post("/api/split", content=b"text,member\na,b\n")
        assert r.status_code == 422 and "Row 2" in r.json()["detail"]


def test_named_columns_arrive_through_headers(client):
    raw = GOOD.replace(b"text,member", "Träger,seen".encode(), 1)
    headers = {"x-text-column": "Tr%C3%A4ger", "x-member-column": "seen"}
    assert client.post("/api/split", content=raw, headers=headers).status_code == 200


def test_too_large(client):
    assert client.post("/api/split", content=b"x" * 20_000_001).status_code == 413

    def chunks():  # no content-length
        for _ in range(21):
            yield b"x" * 1_000_000

    assert client.post("/api/split", content=chunks()).status_code == 413
    gate = client.app.state.split_gate
    assert not gate.line and not gate.uploads


def test_hourly_limit(client):
    window = client.app.state.split_window
    client.app.state.split_window = SlidingWindow(1, 3600)
    try:
        assert client.post("/api/split", content=GOOD).status_code == 200
        r = client.post("/api/split", content=GOOD)
        assert r.status_code == 429 and int(r.headers["retry-after"]) > 3500
    finally:
        client.app.state.split_window = window


def test_forged_ip_header_is_ignored_outside_railway(client):
    class Fake:
        def __init__(self, ip):
            self.headers, self.client = {"x-real-ip": ip}, type("C", (), {"host": "9.9.9.9"})

    v = client.app.state.visitors
    assert v.key(Fake("1.1.1.1")) == v.key(Fake("2.2.2.2"))


def test_rejected_files_count_towards_an_upload_limit(client):
    client.app.state.upload_window = SlidingWindow(2, 3600)
    codes = [client.post("/api/split", content=b"x").status_code for _ in range(3)]
    assert codes == [422, 422, 429]


def test_railway_header_separates_visitors(client, monkeypatch):
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_ID", "x")
    client.app.state.upload_window = SlidingWindow(1, 3600)
    codes = [
        client.post("/api/split", content=b"x", headers={"x-real-ip": ip}).status_code
        for ip in ("1.1.1.1", "1.1.1.1", "2.2.2.2")
    ]
    assert codes == [422, 429, 422]


def test_gate_order_limits_and_double_release():
    async def go():
        gate = Gate(waiting=1, uploads=2)
        stalled, a = gate.enter("stalled"), gate.enter("a")
        with pytest.raises(Busy):  # both upload slots taken
            gate.enter("b")
        a.join_line()
        assert a.turn.is_set()  # the stalled upload holds nobody up
        b = gate.enter("b")
        b.join_line()
        assert not b.turn.is_set() and b.ahead == 1
        for visitor in ("a", "b", "stalled"):
            with pytest.raises(AlreadyRunning):
                gate.enter(visitor)
        with pytest.raises(Busy):  # queue full
            stalled.join_line()
        stalled.release()
        a.release()
        a.release()
        assert b.turn.is_set() and b.ahead == 0
        b.release()
        assert not gate.line and not gate.uploads

    asyncio.run(go())


def test_upload_never_goes_through_a_temporary_file(client, monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("a temporary file was opened")

    for name in ("SpooledTemporaryFile", "TemporaryFile", "NamedTemporaryFile", "mkstemp"):
        monkeypatch.setattr(tempfile, name, refuse)
    monkeypatch.setattr("starlette.formparsers.SpooledTemporaryFile", refuse)
    big = to_csv([t + " pad" * 2500 for t in texts(110, 1)], texts(110, 2))
    assert len(big) > 1_000_000  # UploadFile would move this to disk
    assert events(client.post("/api/split", content=big))[-1]["type"] == "result"


MARK = "xqzmarkerqzx"


@contextmanager
def _server(tmp_path, app="reviewer_zero.api.main:app"):
    """A real uvicorn process, so that everything it prints or stores can be searched."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = str(s.getsockname()[1])
    (tmp_path / "tmp").mkdir()
    env = {"DATA_DIR": str(tmp_path / "data"), "TMPDIR": str(tmp_path / "tmp")}
    with (tmp_path / "server.log").open("wb") as log:
        server = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", app, "--port", port, "--app-dir", "tests"],
            env={**os.environ, **env},
            stdout=log,
            stderr=subprocess.STDOUT,
            cwd=ROOT,
        )
        try:
            with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=120) as c:
                for _ in range(120):
                    try:
                        c.get("/api/health")
                        break
                    except httpx.TransportError:
                        time.sleep(0.5)
                yield c
        finally:
            server.terminate()
            server.wait(30)


def test_uploaded_text_leaves_no_trace(tmp_path):
    """Milestone 1: a marker in an uploaded text appears in no log and no stored file, for a good
    check, rejected files, and a visitor who leaves half-way."""
    good = to_csv(texts(110, 1, f" {MARK}"), texts(110, 2))
    bad = [f"text,member\n{MARK},{MARK}\n", f'{{"text": "{MARK}', f"{MARK},{MARK}\n1,2\n"]
    in_flight = []
    with _server(tmp_path) as c:
        with c.stream("POST", "/api/split", content=good) as r:
            for i, line in enumerate(r.iter_lines()):
                if i == 3:
                    in_flight = _files_with(MARK, tmp_path)
                last = json.loads(line)
        assert last["card"]["status"] == "fail"
        for raw in bad:
            r = c.post("/api/split", content=raw.encode())
            assert r.status_code == 422 and MARK not in r.text
        c.get(f"/{MARK}?q={MARK}")
        c.request(MARK.upper(), "/api/split")
        with c.stream("POST", "/api/split", content=good) as r:
            next(r.iter_lines())  # leave during the check
        for _ in range(40):  # the slot is freed once the check has stopped
            if (r := c.post("/api/split", content=GOOD)).status_code == 200:
                break
            time.sleep(0.25)
        assert r.status_code == 200
    assert in_flight == [] and _files_with(MARK, tmp_path) == []
    log = (tmp_path / "server.log").read_text()
    assert "POST /api/split 200" in log and "ERROR" not in log and MARK.upper() not in log


def test_crash_that_quotes_a_text_leaves_no_trace(tmp_path):
    """The check fails and quotes the text, with the visitor present and after they left."""
    good = to_csv(texts(110, 1, f" {MARK}"), texts(110, 2))
    with _server(tmp_path, "crashing_app:app") as c:
        r = c.post("/api/split", content=good)
        assert events(r)[-1]["type"] == "error" and MARK not in r.text
        with c.stream("POST", "/api/split", content=good) as r:
            next(r.iter_lines())
        time.sleep(2)
        assert c.get("/api/health").status_code == 200
    log = (tmp_path / "server.log").read_text()
    assert "ValueError at crashing_app.py" in log
    assert _files_with(MARK, tmp_path) == []


def _files_with(mark, root):
    return [p for p in root.rglob("*") if p.is_file() and mark.encode() in p.read_bytes()]


def test_crash_messages_never_reach_the_log(capsys):
    import logging

    from reviewer_zero.core.logs import configure_logging

    root = logging.getLogger()
    before = root.handlers[:], root.level
    try:
        configure_logging()
        try:
            float("xqzmarkerqzx")
        except ValueError as exc:
            logging.getLogger("uvicorn.error").error("Exception in ASGI application", exc_info=exc)
            logging.getLogger("a").exception("failed: %s", exc)
            logging.getLogger("a").exception(exc)
        out = capsys.readouterr().out
        assert out.count("ValueError at test_api_split.py") >= 3 and "xqzmarkerqzx" not in out
    finally:
        root.handlers[:], root.level = before
