"""GitHub sign-in end to end against a fake GitHub (no network, no database)."""
import base64
import hashlib
import json
import os
import re
import sys
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["ORCID_CLIENT_SECRET"] = "testsecret"
os.environ["ORCID_CLIENT_ID"] = "APP-ORCID"
os.environ["VEDIC_BASE_URL"] = "https://example.test"
import httpx
import pytest
from fastapi import FastAPI
from starlette.testclient import TestClient

from vedic_mcp import account, oauth, storage

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GITHUB = {"code": "good-code", "token": "gho_fake", "id": 4242, "login": "dev-test"}


def _fake_github(req: httpx.Request) -> httpx.Response:
    if req.url.host == "github.com" and req.url.path == "/login/oauth/access_token":
        form = parse_qs(req.content.decode())
        ok = form.get("code") == [GITHUB["code"]] and form.get("client_secret") == ["gh-secret"]
        return httpx.Response(200, json={"access_token": GITHUB["token"]} if ok else {"error": "bad_verification_code"})
    if req.url.host == "api.github.com" and req.url.path == "/user":
        if req.headers.get("authorization") != f"Bearer {GITHUB['token']}":
            return httpx.Response(401, json={})
        return httpx.Response(200, json={"id": GITHUB["id"], "login": GITHUB["login"], "email": "private@example.com"})
    return httpx.Response(404)


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setenv("GITHUB_CLIENT_ID", "APP-GH")
    monkeypatch.setenv("GITHUB_CLIENT_SECRET", "gh-secret")
    real = httpx.AsyncClient
    monkeypatch.setattr(account.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(_fake_github), **kw))
    saved = {"users": [], "refresh": []}
    monkeypatch.setattr(storage, "ensure_user", lambda o: saved["users"].append(o))
    monkeypatch.setattr(storage, "set_user_token", lambda o, t: saved["users"].append(o))
    monkeypatch.setattr(storage, "add_refresh", lambda h, o, c, e: saved["refresh"].append(o))
    app = FastAPI()
    account.attach(app)
    oauth.attach(app)
    c = TestClient(app, base_url="https://example.test", follow_redirects=False)
    c.saved = saved
    return c


def _connect(c):
    """Register like Claude/ChatGPT, then start the authorize step. Returns (client_id, verifier, response)."""
    ru = "https://chat.example/callback"
    reg = c.post("/oauth/register", json={"redirect_uris": [ru], "client_name": "Test chat"}).json()
    verifier = "v" * 50
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    r = c.get("/oauth/authorize", params={"client_id": reg["client_id"], "redirect_uri": ru, "response_type": "code",
                                          "code_challenge": challenge, "code_challenge_method": "S256", "state": "xyz"})
    return reg["client_id"], verifier, ru, r


def test_connector_sign_in_goes_to_github_not_orcid(client):
    _, _, _, r = _connect(client)
    assert r.status_code == 302
    u = urlparse(r.headers["location"])
    assert u.netloc == "github.com" and u.path == "/login/oauth/authorize"
    q = parse_qs(u.query)
    assert q["client_id"] == ["APP-GH"] and q["redirect_uri"] == ["https://example.test/auth/github/callback"]
    assert "scope" not in q and q["state"][0].startswith("oauth.")  # no scope: public profile only


def test_full_connector_flow_issues_a_token_for_the_github_identity(client):
    cid, verifier, ru, r = _connect(client)
    state = parse_qs(urlparse(r.headers["location"]).query)["state"][0]
    cb = client.get("/auth/github/callback", params={"code": GITHUB["code"], "state": state})
    assert cb.status_code == 200 and "dev-test" in cb.text and "private@example.com" not in cb.text
    ticket = re.search(r"name=ticket value='([^']+)'", cb.text).group(1).replace("&#x27;", "'")
    ap = client.post("/oauth/approve", data={"ticket": ticket, "decision": "approve"})
    assert ap.status_code in (302, 303)
    code = parse_qs(urlparse(ap.headers["location"]).query)["code"][0]
    tok = client.post("/oauth/token", data={"grant_type": "authorization_code", "code": code, "client_id": cid,
                                            "redirect_uri": ru, "code_verifier": verifier})
    assert tok.status_code == 200, tok.text
    access = tok.json()["access_token"]
    assert oauth.unseal("access", access[4:])["o"] == "github:4242"
    assert client.saved["users"] == ["github:4242"] and client.saved["refresh"] == ["github:4242"]


def test_bad_code_and_bad_state_are_refused(client):
    _, _, _, r = _connect(client)
    state = parse_qs(urlparse(r.headers["location"]).query)["state"][0]
    assert client.get("/auth/github/callback", params={"code": "wrong", "state": state}).status_code == 502
    client.cookies.clear()  # another browser: nonce cookie missing
    assert client.get("/auth/github/callback", params={"code": GITHUB["code"], "state": state}).status_code == 400
    assert client.saved["users"] == []


def test_account_page_sign_in_shows_github_and_gives_a_token(client):
    assert "Sign in with GitHub" in client.get("/auth").text
    loc = client.get("/auth/github/login").headers["location"]
    state = parse_qs(urlparse(loc).query)["state"][0]
    r = client.get("/auth/github/callback", params={"code": GITHUB["code"], "state": state})
    assert r.status_code == 200 and "vmcp_" in r.text and client.saved["users"] == ["github:4242"]


def test_orcid_is_still_used_when_github_is_not_configured(client, monkeypatch):
    monkeypatch.delenv("GITHUB_CLIENT_SECRET")
    _, _, _, r = _connect(client)
    assert urlparse(r.headers["location"]).netloc == "orcid.org"
    assert client.get("/auth/github/login").status_code == 503


def test_identity_rules_and_database_rule_agree():
    good = ["0000-0002-1825-0097", "0000-0001-5109-370X", "github:1", "github:4242", "github:" + "9" * 20]
    bad = ["github:0", "github:012", "github:", "github:abc", "github:" + "9" * 21, "GitHub:5", "", "x@y.z", "github:5 ", "1234"]
    assert all(account.valid_identity(v) for v in good) and not any(account.valid_identity(v) for v in bad)
    sql = open(os.path.join(ROOT, "migrations", "2026-12-10-allow-github-identity.sql")).read()
    rule = re.search(r"orcid ~ '(.+?)'\)", sql).group(1)
    assert rule == account.IDENT_RE.pattern  # the SQL rule is the same text as the Python rule
