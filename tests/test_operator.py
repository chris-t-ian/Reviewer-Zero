from fastapi.testclient import TestClient
from reviewer_zero.api.main import create_app

NAMES = ("LEGAL_NAME", "LEGAL_ADDRESS", "LEGAL_EMAIL")


def test_details_come_from_the_environment(monkeypatch):
    for name, value in zip(
        NAMES, ("Ada Test", " Teststr. 1, 12345 Ort ", "a@example.org"), strict=True
    ):
        monkeypatch.setenv(name, value)
    assert TestClient(create_app()).get("/api/operator").json() == {
        "name": "Ada Test",
        "address": "Teststr. 1, 12345 Ort",
        "email": "a@example.org",
    }


def test_missing_or_blank_details_are_none(monkeypatch):
    monkeypatch.delenv("LEGAL_NAME", raising=False)
    monkeypatch.setenv("LEGAL_ADDRESS", "  ")
    monkeypatch.delenv("LEGAL_EMAIL", raising=False)
    reply = TestClient(create_app()).get("/api/operator").json()
    assert reply == {"name": None, "address": None, "email": None}
