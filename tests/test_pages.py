"""Public pages (/privacy, /help, /support) and the erase-everything promise they make."""
import os
import re
import sys

import pytest
from starlette.applications import Starlette
from starlette.testclient import TestClient

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from vedic_mcp import api_tools, oauth, pages, storage  # noqa: E402

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


@pytest.fixture()
def client():
    return TestClient(Starlette(routes=pages.routes()))


@pytest.mark.parametrize("path", ["/privacy", "/help", "/support"])
def test_pages_load_and_are_not_cached(client, path):
    r = client.get(path)
    assert r.status_code == 200 and "text/html" in r.headers["content-type"]
    assert r.headers["cache-control"] == "no-store"
    assert "Help</a>" in r.text and "Privacy</a>" in r.text and "Support</a>" in r.text  # footer links


def test_privacy_numbers_come_from_the_code(client):
    t = client.get("/privacy").text
    assert f"{oauth.REFRESH_TTL_DAYS} days" in t and pages._days(oauth.ACCESS_TTL) in t
    for word in ("forget_me", "save_profile", "report_issue", "Supabase", "Hugging Face", "supadata", "row-level security"):
        assert word in t, word


def test_every_table_the_server_writes_is_covered_by_the_privacy_page():
    """If someone adds a table, this fails until the privacy page and this list are updated together."""
    src = open(os.path.join(ROOT, "vedic_mcp", "storage.py"), encoding="utf-8").read()
    tables = set(re.findall(r'_req\(\s*"[A-Z]+",\s*"(\w+)"', src))
    assert tables == {"vedic_users", "vedic_refresh", "vedic_reports", "vedic_profiles", "vedic_computed"}, tables


def test_help_lists_every_tool_and_reviewer_steps_use_real_tools(client):
    t = client.get("/help").text
    names = {fn.__name__ for fn in api_tools.TOOLS}
    for n in names:
        assert f"<code>{n}</code>" in t, n
    used = set(re.findall(r"<code>(\w+)\(", t))
    assert used and used <= names, used - names
    assert "/mcp" in t and "forget_me" in t


def test_support_contact_is_optional_and_safe(client, monkeypatch):
    monkeypatch.delenv("SUPPORT_CONTACT", raising=False)
    assert "report_issue" in client.get("/support").text
    monkeypatch.setenv("SUPPORT_CONTACT", "help@example.org")
    assert "href='mailto:help@example.org'" in client.get("/support").text
    monkeypatch.setenv("SUPPORT_CONTACT", "https://example.org/contact")
    assert "href='https://example.org/contact'" in client.get("/help").text
    monkeypatch.setenv("SUPPORT_CONTACT", "<script>alert(1)</script>")
    t = client.get("/support").text
    assert "<script>alert(1)</script>" not in t and "&lt;script&gt;" in t
    monkeypatch.setenv("SUPPORT_CONTACT", "javascript:alert(1)")
    assert "href='javascript" not in client.get("/support").text


def test_forget_me_erases_every_table_including_reports(monkeypatch):
    calls = []
    monkeypatch.setattr(storage, "_req", lambda method, table, params=None, body=None, prefer="": calls.append((method, table, params)))
    storage.delete_user("github:123")
    assert {t for m, t, p in calls if m == "DELETE"} == {"vedic_reports", "vedic_computed", "vedic_profiles", "vedic_refresh", "vedic_users"}
    assert all(p == {"orcid": "eq.github:123"} for _, _, p in calls)
    assert calls[-1][1] == "vedic_users"  # the user row goes last
