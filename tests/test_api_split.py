"""The upload route, including the privacy test behind milestone 1."""

import asyncio
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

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
    assert not client.app.state.split_gate.line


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


def test_gate_order_limits_and_double_release():
    async def go():
        gate = Gate(waiting=1)
        a, b = gate.enter("a"), gate.enter("b")
        assert a.turn.is_set() and not b.turn.is_set() and b.ahead == 1
        with pytest.raises(AlreadyRunning):
            gate.enter("a")
        with pytest.raises(Busy):
            gate.enter("c")
        a.release()
        a.release()
        assert b.turn.is_set() and b.ahead == 0

    asyncio.run(go())


def _server(env, log):
    return subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "reviewer_zero.api.main:app", "--port", env["PORT"]],
        env={**os.environ, **env},
        stdout=log,
        stderr=subprocess.STDOUT,
        cwd=ROOT,
    )


def test_uploaded_text_leaves_no_trace(tmp_path):
    """Milestone 1: a marker in an uploaded text appears in no log and no stored file, for a good
    check, a rejected file, a crash inside the check, and a visitor who leaves half-way."""
    mark = "xqzmarkerqzx"
    data, tmp = tmp_path / "data", tmp_path / "tmp"
    tmp.mkdir()
    port = str(20000 + os.getpid() % 20000)
    env = {"PORT": port, "DATA_DIR": str(data), "TMPDIR": str(tmp)}
    good = to_csv(texts(400, 1, f" {mark}" + " pad" * 900), texts(400, 2))
    assert len(good) > 1_000_000  # large enough that a spooled upload would hit the disk
    bad = [f"text,member\n{mark},{mark}\n", f'{{"text": "{mark}', f"{mark},{mark}\n1,2\n"]
    seen_in_flight = []
    log_path = tmp_path / "server.log"
    with log_path.open("wb") as log:
        server = _server(env, log)
        try:
            with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=120) as c:
                for _ in range(120):
                    try:
                        c.get("/api/health")
                        break
                    except httpx.TransportError:
                        time.sleep(0.5)
                with c.stream("POST", "/api/split", content=good) as r:
                    for i, line in enumerate(r.iter_lines()):
                        if i == 3:
                            seen_in_flight = _files_with(mark, tmp_path)
                        last = json.loads(line)
                assert last["card"]["status"] == "fail"
                for raw in bad:
                    r = c.post("/api/split", content=raw.encode())
                    assert r.status_code == 422 and mark not in r.text
                c.get(f"/{mark}?q={mark}")
                with c.stream("POST", "/api/split", content=good) as r:
                    next(r.iter_lines())  # leave during the check
                time.sleep(3)
                assert c.post("/api/split", content=GOOD).status_code == 200  # slot is free again
        finally:
            server.terminate()
            server.wait(20)
    assert seen_in_flight == []
    assert _files_with(mark, tmp_path) == []
    assert "POST /api/split 200" in log_path.read_text()
    assert [p for p in Path(tempfile.gettempdir()).glob(f"*{mark}*")] == []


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
