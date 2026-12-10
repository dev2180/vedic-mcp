"""storage.py - tiny Supabase (PostgREST) client for the account features.

Needs two Space settings: SUPABASE_URL (variable) and SUPABASE_SERVICE_KEY (secret). The key never
leaves the server. Nothing here is imported unless an account tool or the sign-in page is used, so
a missing setting or an outage only disables the account features, never the astrology tools.
"""
import hashlib
import os
from datetime import datetime, timezone

import httpx

TIMEOUT = 15.0


class StorageError(RuntimeError):
    pass


def _cfg() -> tuple[str, str]:
    url = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
    key = os.environ.get("SUPABASE_SERVICE_KEY", "").strip()
    if not url or not key:
        raise StorageError("storage is not configured (SUPABASE_URL / SUPABASE_SERVICE_KEY missing)")
    return url, key


def _headers(key: str, prefer: str = "") -> dict:
    h = {"apikey": key, "Content-Type": "application/json", "Accept": "application/json"}
    if key.startswith("eyJ"):  # legacy JWT service_role key also goes in Authorization
        h["Authorization"] = f"Bearer {key}"
    if prefer:
        h["Prefer"] = prefer
    return h


def _req(method: str, table: str, params: dict | None = None, body=None, prefer: str = ""):
    url, key = _cfg()
    try:
        r = httpx.request(method, f"{url}/rest/v1/{table}", params=params, json=body,
                          headers=_headers(key, prefer), timeout=TIMEOUT)
    except httpx.HTTPError as exc:
        raise StorageError(f"could not reach the database: {type(exc).__name__}") from None
    if r.status_code >= 400:
        raise StorageError(f"database error {r.status_code}: {r.text[:200]}")
    return r.json() if r.text.strip() else []


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


# ------------------------------------------------------------------ users
def set_user_token(orcid: str, token: str) -> None:
    """Create the user if new, otherwise rotate their token (old one stops working)."""
    _req("POST", "vedic_users", {"on_conflict": "orcid"},
         {"orcid": orcid, "token_hash": hash_token(token)}, "resolution=merge-duplicates,return=minimal")


def orcid_for_token(token: str) -> str:
    token = (token or "").strip()
    if not token:
        raise StorageError("token required: sign in with ORCID on the Account tab to get one")
    rows = _req("GET", "vedic_users", {"select": "orcid", "token_hash": f"eq.{hash_token(token)}", "limit": "1"})
    if not rows:
        raise StorageError("token not recognised (it is replaced each time you sign in again)")
    return rows[0]["orcid"]


# --------------------------------------------------------------- profiles
def save_profile(orcid: str, label: str, birth_iso: str, lat: float, lon: float, place: str) -> dict:
    row = {"orcid": orcid, "label": label, "birth_iso": birth_iso, "latitude": lat, "longitude": lon,
           "place": place, "updated_at": _now()}
    _req("POST", "vedic_profiles", {"on_conflict": "orcid"}, row, "resolution=merge-duplicates,return=minimal")
    return row


def get_profile(orcid: str) -> dict | None:
    rows = _req("GET", "vedic_profiles", {"select": "*", "orcid": f"eq.{orcid}", "limit": "1"})
    return rows[0] if rows else None


# ---------------------------------------------------------------- caches
def get_computed(orcid: str, kind: str) -> dict | None:
    rows = _req("GET", "vedic_computed", {"select": "*", "orcid": f"eq.{orcid}", "kind": f"eq.{kind}", "limit": "1"})
    return rows[0] if rows else None


def put_computed(orcid: str, kind: str, computed_through: str, payload: dict) -> None:
    _req("POST", "vedic_computed", {"on_conflict": "orcid,kind"},
         {"orcid": orcid, "kind": kind, "computed_through": computed_through, "payload": payload,
          "updated_at": _now()}, "resolution=merge-duplicates,return=minimal")


def clear_computed(orcid: str) -> None:
    _req("DELETE", "vedic_computed", {"orcid": f"eq.{orcid}"}, prefer="return=minimal")


def delete_user(orcid: str) -> None:
    """Remove everything stored for this person (profile, caches, problem reports, sign-in, then the user)."""
    _req("DELETE", "vedic_reports", {"orcid": f"eq.{orcid}"}, prefer="return=minimal")
    _req("DELETE", "vedic_computed", {"orcid": f"eq.{orcid}"}, prefer="return=minimal")
    _req("DELETE", "vedic_profiles", {"orcid": f"eq.{orcid}"}, prefer="return=minimal")
    _req("DELETE", "vedic_refresh", {"orcid": f"eq.{orcid}"}, prefer="return=minimal")
    _req("DELETE", "vedic_users", {"orcid": f"eq.{orcid}"}, prefer="return=minimal")


# ---------------------------------------------------- connector sign-in
def ensure_user(orcid: str) -> None:
    """Create the user row if missing; never touches an existing private token."""
    _req("POST", "vedic_users", {"on_conflict": "orcid"}, {"orcid": orcid},
         "resolution=ignore-duplicates,return=minimal")


def add_refresh(token_hash: str, orcid: str, client_id: str, expires_at: str) -> None:
    _req("POST", "vedic_refresh", None, {"token_hash": token_hash, "orcid": orcid,
                                         "client_id": client_id, "expires_at": expires_at}, "return=minimal")


def take_refresh(token_hash: str) -> dict | None:
    """Atomically delete and return a refresh token row (single use, so it rotates)."""
    rows = _req("DELETE", "vedic_refresh", {"token_hash": f"eq.{token_hash}"}, prefer="return=representation")
    if not rows:
        return None
    # opportunistic cleanup of expired rows
    _req("DELETE", "vedic_refresh", {"expires_at": f"lt.{_now()}"}, prefer="return=minimal")
    return rows[0]


# ----------------------------------------------------------------- reports
def add_report(row: dict) -> dict:
    rows = _req("POST", "vedic_reports", None, row, "return=representation")
    return rows[0] if rows else {}


def list_reports(orcid: str | None, status: str, limit: int) -> list:
    params = {"select": "id,created_at,severity,tool_name,summary,details,expected,context,status,client",
              "order": "created_at.desc", "limit": str(limit)}
    if orcid:
        params["orcid"] = f"eq.{orcid}"
    if status != "all":
        params["status"] = f"eq.{status}"
    return _req("GET", "vedic_reports", params)
