"""account.py - sign in with ORCID, then save your birth details and fetch only what is new.

Flow: /auth/orcid/login -> ORCID -> /auth/orcid/callback -> a private token shown once. AI tools take
that token as an argument. Only a hash of the token is stored; signing in again replaces it.
Everything is lazy and optional: if this module or the database is down, the astrology tools still work.
"""
import hashlib
import hmac
import html
import os
import re
import secrets
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

import httpx

import core
import storage

ORCID_AUTHORIZE = "https://orcid.org/oauth/authorize"
ORCID_TOKEN = "https://orcid.org/oauth/token"
ORCID_RE = re.compile(r"^\d{4}-\d{4}-\d{4}-\d{3}[\dX]$")
COOKIE = "vedic_oauth"
STATE_TTL = 600


def base_url() -> str:
    host = os.environ.get("SPACE_HOST", "").strip() or "dev2180-vedic-mcp-space.hf.space"
    return f"https://{host}"


def redirect_uri() -> str:
    return base_url() + "/auth/orcid/callback"


def _secret() -> bytes:
    s = os.environ.get("ORCID_CLIENT_SECRET", "").strip()
    if not s:
        raise RuntimeError("ORCID_CLIENT_SECRET is not set")
    return s.encode()


def _sign(msg: str) -> str:
    return hmac.new(_secret(), msg.encode(), hashlib.sha256).hexdigest()[:32]


def make_state(nonce: str) -> str:
    body = f"{int(time.time())}.{nonce}"
    return f"{body}.{_sign(body)}"


def check_state(state: str, nonce_cookie: str) -> bool:
    try:
        ts, nonce, sig = state.split(".")
        return (hmac.compare_digest(sig, _sign(f"{ts}.{nonce}")) and hmac.compare_digest(nonce, nonce_cookie or "")
                and 0 <= time.time() - int(ts) <= STATE_TTL)
    except (ValueError, RuntimeError):
        return False


# ------------------------------------------------------------------ pages
_PAGE = ("<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
         "<title>Vedic MCP sign-in</title><body style='font-family:system-ui;background:#111;color:#eee;"
         "max-width:34rem;margin:2rem auto;padding:0 1rem;line-height:1.5'>{}</body>")


def _page(inner: str, status: int = 200):
    from starlette.responses import HTMLResponse
    return HTMLResponse(_PAGE.format(inner), status_code=status,
                        headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})


async def login(request):
    from starlette.responses import RedirectResponse
    cid = os.environ.get("ORCID_CLIENT_ID", "").strip()
    if not cid:
        return _page("<h2>Sign-in unavailable</h2><p>ORCID_CLIENT_ID is not set on this Space.</p>", 503)
    try:
        nonce = secrets.token_urlsafe(16)
        state = make_state(nonce)
    except RuntimeError as exc:
        return _page(f"<h2>Sign-in unavailable</h2><p>{html.escape(str(exc))}</p>", 503)
    url = ORCID_AUTHORIZE + "?" + urlencode({"client_id": cid, "response_type": "code", "scope": "openid",
                                              "redirect_uri": redirect_uri(), "state": state})
    resp = RedirectResponse(url, status_code=302)
    resp.set_cookie(COOKIE, nonce, max_age=STATE_TTL, httponly=True, secure=True, samesite="lax")
    return resp


async def _exchange(code: str):
    """Trade an ORCID code for the user's iD. Returns (orcid, None) or (None, error_response)."""
    try:
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.post(ORCID_TOKEN, headers={"Accept": "application/json"}, data={
                "client_id": os.environ.get("ORCID_CLIENT_ID", "").strip(),
                "client_secret": os.environ.get("ORCID_CLIENT_SECRET", "").strip(),
                "grant_type": "authorization_code", "code": code, "redirect_uri": redirect_uri()})
        if r.status_code != 200:
            try:
                body = r.json()
                why = f"{body.get('error', '')}: {body.get('error_description', '')}"[:160]
            except ValueError:
                why = ""
            hint = ""
            if r.status_code in (400, 401) and "invalid_client" in why or r.status_code == 401:
                hint = ("<p>ORCID did not accept this app's client ID and secret. Re-check the "
                        "<code>ORCID_CLIENT_SECRET</code> Space secret against ORCID Developer Tools.</p>")
            return None, _page(f"<h2>Sign-in failed</h2><p>ORCID refused the code (HTTP {r.status_code}"
                               f"{': ' + html.escape(why) if why.strip(': ') else ''}).</p>{hint}"
                               "<p>Start the sign-in again.</p>", 502)
        orcid = str(r.json().get("orcid", ""))
    except Exception as exc:  # noqa: BLE001
        return None, _page(f"<h2>Sign-in failed</h2><p>Could not reach ORCID ({type(exc).__name__}).</p>", 502)
    if not ORCID_RE.match(orcid):
        return None, _page("<h2>Sign-in failed</h2><p>ORCID did not return an iD.</p>", 502)
    return orcid, None


async def callback(request):
    q = request.query_params
    state = q.get("state", "")
    if state.startswith("oauth."):  # a connector (Claude/ChatGPT) sign-in, handled in oauth.py
        import oauth
        pend = oauth.open_pending(state, request.cookies.get(COOKIE, ""))
        if not pend:
            return _page("<h2>Sign-in failed</h2><p>The sign-in expired or did not match this browser. "
                         "Start again from the connector.</p>", 400)
        if q.get("error") or not q.get("code"):
            return oauth._redirect(pend["ru"], {"error": "access_denied", "state": pend["st"], "iss": oauth.base()}, True)
        orcid, bad = await _exchange(q["code"])
        return bad or oauth.consent_page(orcid, pend)
    if q.get("error"):
        return _page(f"<h2>Sign-in cancelled</h2><p>ORCID said: {html.escape(q.get('error', '')[:80])}.</p>", 400)
    code = q.get("code", "")
    try:
        ok = bool(code) and check_state(state, request.cookies.get(COOKIE, ""))
    except Exception:  # noqa: BLE001
        ok = False
    if not ok:
        return _page("<h2>Sign-in failed</h2><p>The sign-in link expired or did not match this browser. "
                     "<a href='/auth/orcid/login'>Try again</a>.</p>", 400)
    orcid, bad = await _exchange(code)
    if bad:
        return bad
    token = "vmcp_" + secrets.token_urlsafe(32)
    try:
        storage.set_user_token(orcid, token)
    except Exception as exc:  # noqa: BLE001
        return _page(f"<h2>Signed in, but saving failed</h2><p>{html.escape(str(exc))}</p>", 502)
    resp = _page(
        f"<h2>Signed in</h2><p>ORCID iD <b>{html.escape(orcid)}</b></p>"
        "<p>Your private token (shown once; signing in again replaces it):</p>"
        f"<pre style='background:#222;padding:.8rem;overflow-x:auto;user-select:all'>{html.escape(token)}</pre>"
        "<p>Give it to an AI as the <code>token</code> argument of <code>save_profile</code>, "
        "<code>my_profile</code> and <code>my_updates</code>. Anyone with it can read your saved data, "
        "so do not share it.</p>")
    resp.delete_cookie(COOKIE)
    return resp


async def landing(request):
    return _page("<h2>Vedic MCP account</h2><p>Sign in with your ORCID iD to save your birth details and "
                 "get a private token for the AI tools.</p>"
                 "<p><a style='color:#9cf' href='/auth/orcid/login'>Sign in with ORCID</a></p>")


def attach(app) -> None:
    """Put the sign-in routes ahead of everything else on Gradio's FastAPI app."""
    from starlette.routing import Route
    app.router.routes[0:0] = [Route("/auth", landing), Route("/auth/", landing),
                              Route("/auth/orcid/login", login), Route("/auth/orcid/callback", callback)]


def ui() -> None:
    """Account tab (call inside a Blocks/Tabs context)."""
    import gradio as gr
    link = base_url() + "/auth/orcid/login"
    gr.Markdown("## Account\nSign in with ORCID to save your birth details and get a private token for AI "
                f"tools.\n\n<a href=\"{link}\" target=\"_blank\" rel=\"noopener\">Sign in with ORCID</a>")


# ------------------------------------------------------------------ tools
def _who(token: str = "", request=None) -> str:
    """Signed-in identity from the connector (verified by the gate) or, failing that, the pasted token."""
    import oauth
    return oauth.identity_from_request(request) or storage.orcid_for_token(token)


def save_profile(natal_datetime_iso: str, natal_latitude: float, natal_longitude: float,
                 label: str = "", place: str = "", token: str = "", request=None) -> dict:
    core._parse_dt(natal_datetime_iso)  # raises a clear error if the offset is missing
    if not (-90 <= float(natal_latitude) <= 90 and -180 <= float(natal_longitude) <= 180):
        raise ValueError("latitude must be -90..90 and longitude -180..180")
    orcid = _who(token, request)
    row = storage.save_profile(orcid, label[:80], natal_datetime_iso, float(natal_latitude),
                               float(natal_longitude), place[:120])
    storage.clear_computed(orcid)  # cached results belonged to the old birth details
    return {"saved": True, "orcid": orcid, "profile": {k: row[k] for k in
            ("label", "birth_iso", "latitude", "longitude", "place")}}


def my_profile(token: str = "", request=None) -> dict:
    orcid = _who(token, request)
    prof = storage.get_profile(orcid)
    feed = storage.get_computed(orcid, "feed")
    return {"orcid": orcid, "profile": prof,
            "updates_computed_through": feed["computed_through"] if feed else None,
            "note": None if prof else "No profile saved yet: call save_profile."}


def forget_me(token: str = "", confirm: str = "", request=None) -> dict:
    orcid = _who(token, request)
    if confirm != "DELETE":
        return {"deleted": False, "note": 'Pass confirm="DELETE" to erase your profile, caches and sign-in.'}
    storage.delete_user(orcid)
    return {"deleted": True}


def _today_ist() -> datetime:
    return datetime.now(timezone(timedelta(hours=5, minutes=30))).replace(hour=0, minute=0, second=0, microsecond=0)


def my_updates(token: str = "", horizon_days: int = 30, include_stored: bool = False, reset: bool = False,
               request=None) -> dict:
    """Moon and planet events from your saved profile, returning only what is new since the last call."""
    import forecast
    orcid = _who(token, request)
    prof = storage.get_profile(orcid)
    if not prof:
        raise ValueError("No profile saved yet: call save_profile first.")
    horizon = max(1, min(int(horizon_days), 90))
    today = _today_ist()
    end = today + timedelta(days=horizon)
    cache = None if reset else storage.get_computed(orcid, "feed")
    start = today
    if cache and cache.get("computed_through"):
        start = max(today, datetime.strptime(cache["computed_through"], "%Y-%m-%d").replace(tzinfo=today.tzinfo))
    now_s = datetime.now(today.tzinfo).strftime("%Y-%m-%d %H:%M")
    stored = [e for e in (cache or {}).get("payload", {}).get("events", []) if e["time_ist"] >= now_s]
    days = (end - start).days
    if days < 1:
        out = {"up_to_date_through": start.strftime("%Y-%m-%d"), "new_events": [],
               "note": "Nothing new: everything up to the horizon was already returned."}
    else:
        args = (prof["birth_iso"], prof["latitude"], prof["longitude"], start.strftime("%Y-%m-%d"), days)
        new = []
        moon = forecast.moon_forecast(*args)
        new += [{"body": "Moon", **e} for e in moon["events"]]
        slow = forecast.transit_events(*args)
        new += slow["events"]
        new.sort(key=lambda e: e["time_ist"])
        new = [e for e in new if e["time_ist"] >= now_s]
        stored += new
        storage.put_computed(orcid, "feed", end.strftime("%Y-%m-%d"), {"events": stored[-1500:]})
        out = {"window_ist": f"{start:%Y-%m-%d} to {end:%Y-%m-%d}", "new_events": new,
               "moon_at_start": moon["moon_at_start"],
               "note": "Only events not returned before. Call again later for more; reset=true recomputes."}
    if include_stored:
        out["stored_upcoming"] = stored
    out["computed_through"] = end.strftime("%Y-%m-%d") if days >= 1 else out["up_to_date_through"]
    return out
