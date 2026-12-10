"""debug.py - lets an AI client file a complaint about a tool, and lets you read the complaints back.

report_issue stores one row in Supabase (table vedic_reports); if the database is unreachable it
falls back to an in-memory list so the report is never silently lost while the server stays up.
Safety: text is length-capped, anything that looks like a token is redacted, calls are rate limited,
and each person can read back only their own reports (ADMIN_ORCID, a Space variable, reads all).
"""
import collections
import os
import re
import threading
import time

from vedic_mcp import core

SEVERITIES = ("bug", "wrong_result", "confusing", "missing_feature", "slow", "other")
LIMITS = {"summary": 300, "details": 2000, "expected": 1000, "tool_name": 60, "client": 60}
RATE_PER_HOUR = 20

_FALLBACK = collections.deque(maxlen=200)
_HITS = collections.deque()
_LOCK = threading.Lock()

_SECRET_RES = [
    re.compile(r"\b(?:vat|vrt)_[A-Za-z0-9_\-\.]{8,}"),             # connector access / refresh tokens
    re.compile(r"\b[A-Fa-f0-9]{32,}\b"),                              # hex tokens and hashes
    re.compile(r"\beyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-\.]+"),      # JWTs
    re.compile(r"(?i)\b(api[_-]?key|secret|token|password)\s*[:=]\s*\S+"),
]


def redact(text: str) -> str:
    for rx in _SECRET_RES:
        text = rx.sub("[redacted]", text)
    return text


def _clean(value, field: str) -> str:
    raw = str(value or "")[:LIMITS[field] * 3]          # bound the work before scanning for secrets
    return redact(raw.replace("\x00", "").strip())[:LIMITS[field]]


def _allowed() -> bool:
    now = time.time()
    with _LOCK:
        while _HITS and now - _HITS[0] > 3600:
            _HITS.popleft()
        if len(_HITS) >= RATE_PER_HOUR:
            return False
        _HITS.append(now)
        return True


def _identity(token: str, request) -> str | None:
    """Signed-in ORCID if there is one; reports are allowed anonymously, reading is not."""
    try:
        from vedic_mcp import oauth
        who = oauth.identity_from_request(request)
        if who:
            return who
        if token:
            from vedic_mcp import storage
            return storage.orcid_for_token(token)
    except Exception:  # noqa: BLE001
        pass
    return None


def report_issue(summary: str, tool_name: str = "", severity: str = "bug", details: str = "",
                 expected: str = "", client: str = "", token: str = "", request=None) -> dict:
    summary = _clean(summary, "summary")
    if len(summary) < 5:
        raise ValueError("summary is required: one or two sentences saying what went wrong")
    severity = severity if severity in SEVERITIES else "other"
    if not _allowed():
        raise RuntimeError(f"rate limit: at most {RATE_PER_HOUR} reports per hour; try again later")
    recent = list(core.RECENT_ERRORS)[-5:]
    context = {"server_version": core.VERSION, "uptime_s": int(time.time() - core.STARTED),
               "recent_server_errors": recent}
    row = {"orcid": _identity(token, request), "client": _clean(client, "client"), "severity": severity,
           "tool_name": _clean(tool_name, "tool_name"), "summary": summary,
           "details": _clean(details, "details"), "expected": _clean(expected, "expected"), "context": context}
    try:
        from vedic_mcp import storage
        saved = storage.add_report(row)
        return {"filed": True, "stored": "database", "id": saved.get("id"),
                "note": "Thanks. The owner can read this with issue_log. Attached the last server errors automatically."}
    except Exception as exc:  # noqa: BLE001 - never lose the report because storage is down
        row["created_at"] = core.datetime.now(core.timezone.utc).isoformat(timespec="seconds")
        _FALLBACK.append(row)
        return {"filed": True, "stored": "memory_only", "id": None,
                "note": "Filed, but the database was unreachable so it only lives until the next restart "
                        f"({type(exc).__name__}). Tell the owner directly if it is urgent."}


def issue_log(limit: int = 20, status: str = "open", token: str = "", request=None) -> dict:
    who = _identity(token, request)
    if not who:
        raise PermissionError("sign in (or pass your private token) to read reports")
    limit = max(1, min(int(limit or 20), 100))
    admin = os.environ.get("ADMIN_ORCID", "").strip()
    scope = "all" if admin and who == admin else "own"
    from vedic_mcp import storage
    rows = storage.list_reports(None if scope == "all" else who, status if status in ("open", "closed", "all") else "open", limit)
    mem = [r for r in _FALLBACK if scope == "all" or r.get("orcid") == who]
    return {"scope": scope, "count": len(rows), "reports": rows, "memory_only_reports": mem[-limit:],
            "note": "Set the Space variable ADMIN_ORCID to your ORCID iD (or github:<your numeric id>) to read everyone's reports."
                    if scope == "own" and not admin else None}
