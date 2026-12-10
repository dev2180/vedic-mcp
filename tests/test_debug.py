"""report_issue / issue_log: storage fallback, redaction, caps, rate limit, access rules, error recorder."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("ORCID_CLIENT_SECRET", "testsecret")
for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "ADMIN_ORCID"):
    os.environ.pop(k, None)
import pytest
from vedic_mcp import api_tools
from vedic_mcp import core
from vedic_mcp import debug
from vedic_mcp import storage


@pytest.fixture(autouse=True)
def fresh():
    debug._HITS.clear(); debug._FALLBACK.clear()
    yield


def test_report_falls_back_to_memory_when_storage_missing():
    r = debug.report_issue("Shadbala total looks wrong for the Sun", "shadbala", "wrong_result", "got 4, expected 6")
    assert r["filed"] and r["stored"] == "memory_only" and len(debug._FALLBACK) == 1


def test_report_stores_in_database_when_available(monkeypatch):
    seen = {}
    monkeypatch.setattr(storage, "add_report", lambda row: seen.update(row) or {"id": 7})
    r = debug.report_issue("Moon forecast is empty", "moon_forecast")
    assert r["stored"] == "database" and r["id"] == 7 and seen["tool_name"] == "moon_forecast"
    assert "recent_server_errors" in seen["context"] and seen["severity"] == "bug"


def test_secrets_are_redacted():
    debug.report_issue("It failed with token vat_abcdefghijklmnop1234 and key=sk-123456", "x",
                       details="hash " + "a" * 64 + " Authorization: password=hunter2")
    row = debug._FALLBACK[-1]
    blob = json.dumps(row)
    assert "vat_abcdefghijklmnop1234" not in blob and "hunter2" not in blob and "a" * 64 not in blob and "[redacted]" in blob


def test_length_caps_and_validation():
    debug.report_issue("x" * 5000, "t" * 500, details="z" * 99999)
    row = debug._FALLBACK[-1]
    assert len(row["summary"]) == 300 and len(row["details"]) == 2000 and len(row["tool_name"]) == 60
    with pytest.raises(ValueError):
        debug.report_issue("  ", "x")
    assert debug.report_issue("something odd happened", severity="catastrophic")["filed"]
    assert debug._FALLBACK[-1]["severity"] == "other"


def test_rate_limit():
    for i in range(debug.RATE_PER_HOUR):
        debug.report_issue(f"problem number {i}")
    with pytest.raises(RuntimeError):
        debug.report_issue("one too many")


def test_reading_requires_sign_in():
    with pytest.raises(PermissionError):
        debug.issue_log()


def test_reading_scope(monkeypatch):
    monkeypatch.setattr(debug, "_identity", lambda t, r: "0000-0000-0000-0001")
    got = {}
    monkeypatch.setattr(storage, "list_reports", lambda who, status, limit: got.update(who=who, status=status, limit=limit) or [])
    assert debug.issue_log(500, "weird")["scope"] == "own" and got == {"who": "0000-0000-0000-0001", "status": "open", "limit": 100}
    monkeypatch.setenv("ADMIN_ORCID", "0000-0000-0000-0001")
    assert debug.issue_log(5, "all")["scope"] == "all" and got["who"] is None and got["status"] == "all"


def test_failures_are_recorded_without_arguments():
    core.RECENT_ERRORS.clear()
    out = json.loads(api_tools.planet_positions("garbage-date-SECRET", 0.0, 0.0))
    assert out["status"] == "failed"
    rec = list(core.RECENT_ERRORS)[-1]
    assert rec["tool"] == "planet_positions" and set(rec) == {"at", "tool", "error"}


def test_health_reports_config_without_leaking_values(monkeypatch):
    monkeypatch.setenv("SUPADATA_API_KEY", "supersecretvalue")
    blob = api_tools.health()
    assert json.dumps(json.loads(blob)["data"]).count('"supadata_key_set": true') == 1 and "supersecretvalue" not in blob


def test_tools_registered_and_enveloped():
    names = [f.__name__ for f in api_tools.TOOLS]
    assert "report_issue" in names and "issue_log" in names
    assert json.loads(api_tools.report_issue("tool returned nonsense", "shadbala"))["status"] == "ok"
    assert json.loads(api_tools.issue_log())["status"] == "failed"
