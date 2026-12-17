"""OpenAI domain verification: the token is served exactly, as plain text, only when it is set."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("VEDIC_BASE_URL", "https://example.test")
from fastapi import FastAPI
from starlette.testclient import TestClient

from vedic_mcp import oauth


def _client():
    app = FastAPI()
    oauth.attach(app)
    return TestClient(app)


def test_token_is_served_exactly_as_plain_text(monkeypatch):
    monkeypatch.setenv("OPENAI_APPS_VERIFICATION_TOKEN", "  abc123_-.XYZ \n")
    r = _client().get("/.well-known/openai-apps-challenge")
    assert r.status_code == 200 and r.text == "abc123_-.XYZ" and r.headers["content-type"].startswith("text/plain")


def test_missing_or_odd_token_is_a_404(monkeypatch):
    monkeypatch.delenv("OPENAI_APPS_VERIFICATION_TOKEN", raising=False)
    assert _client().get("/.well-known/openai-apps-challenge").status_code == 404
    monkeypatch.setenv("OPENAI_APPS_VERIFICATION_TOKEN", "two words")
    assert _client().get("/.well-known/openai-apps-challenge").status_code == 404
