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

from vedic_mcp import core
from vedic_mcp import storage

ORCID_AUTHORIZE = "https://orcid.org/oauth/authorize"
ORCID_TOKEN = "https://orcid.org/oauth/token"
ORCID_RE = re.compile(r"^\d{4}-\d{4}-\d{4}-\d{3}[\dX]$")
GITHUB_AUTHORIZE = "https://github.com/login/oauth/authorize"
GITHUB_TOKEN = "https://github.com/login/oauth/access_token"
GITHUB_USER = "https://api.github.com/user"
# A user is identified by an ORCID iD or by "github:<numeric account id>" (the id never changes; the login name can).
IDENT_RE = re.compile(r"^(\d{4}-\d{4}-\d{4}-\d{3}[\dX]|github:[1-9]\d{0,19})$")


def valid_identity(value) -> bool:
    return isinstance(value, str) and bool(IDENT_RE.match(value))


def github_enabled() -> bool:
    return bool(os.environ.get("GITHUB_CLIENT_ID", "").strip() and os.environ.get("GITHUB_CLIENT_SECRET", "").strip())


def default_provider() -> str:
    """GitHub when it is configured, otherwise ORCID."""
    return "github" if github_enabled() else "orcid"
COOKIE = "vedic_oauth"
STATE_TTL = 600


def base_url() -> str:
    local = os.environ.get("VEDIC_BASE_URL", "").strip().rstrip("/")
    if local:
        return local
    host = os.environ.get("SPACE_HOST", "").strip() or "dev2180-vedic-mcp-space.hf.space"
    return f"https://{host}"


def redirect_uri(provider: str = "orcid") -> str:
    return base_url() + f"/auth/{provider}/callback"


def authorize_url(provider: str, state: str) -> str | None:
    """The provider's sign-in address for this state, or None when that provider is not configured."""
    if provider == "github":
        cid = os.environ.get("GITHUB_CLIENT_ID", "").strip()
        if not cid or not github_enabled():
            return None
        # no scope: GitHub then shares only the public profile, which is all we read (the numeric id)
        return GITHUB_AUTHORIZE + "?" + urlencode({"client_id": cid, "redirect_uri": redirect_uri("github"),
                                                    "state": state, "allow_signup": "true"})
    cid = os.environ.get("ORCID_CLIENT_ID", "").strip()
    if not cid:
        return None
    return ORCID_AUTHORIZE + "?" + urlencode({"client_id": cid, "response_type": "code", "scope": "openid",
                                               "redirect_uri": redirect_uri("orcid"), "state": state})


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
def _seal_uri() -> str:
    import base64
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "seal.png"), "rb") as f:
            return "data:image/png;base64," + base64.b64encode(f.read()).decode()
    except OSError:
        return ""


_RASHI = "♈︎♉︎♊︎♋︎♌︎♍︎♎︎♏︎♐︎♑︎♒︎♓︎"


def _sky() -> str:
    """Decorative backdrop: a slowly turning zodiac wheel with the nine grahas orbiting."""
    glyphs = "".join(f"<b style='--i:{i}'>{g}</b>" for i, g in enumerate(_RASHI.replace("︎", "︎|").split("|")[:12]))
    rings = ("<svg viewBox='-500 -500 1000 1000' aria-hidden=true>"
             "<defs><radialGradient id=g><stop offset=0 stop-color='#ffd98a' stop-opacity=.55 />"
             "<stop offset=1 stop-color='#ffd98a' stop-opacity=0 /></radialGradient></defs>"
             "<circle r=120 fill='url(#g)' />"
             + "".join(f"<circle r={r} fill=none stroke='#e9c46a' stroke-opacity={o} stroke-width={w} />"
                       for r, o, w in ((470, .5, 1.5), (430, .25, 1), (330, .3, 1), (240, .22, 1), (150, .3, 1)))
             + "".join(f"<line x1=0 y1=-470 x2=0 y2=-330 stroke='#e9c46a' stroke-opacity=.28 "
                       f"transform='rotate({k * 30})' />" for k in range(12))
             + "<g class=o1><circle cx=0 cy=-150 r=7 fill='#ffe9a8' /><circle cx=150 cy=0 r=5 fill='#cfd8ff' />"
               "<circle cx=-106 cy=106 r=5 fill='#ff7a6b' /></g>"
               "<g class=o2><circle cx=0 cy=-240 r=6 fill='#7be0b0' /><circle cx=240 cy=0 r=8 fill='#ffd24d' />"
               "<circle cx=-170 cy=170 r=6 fill='#ff9ad5' /></g>"
               "<g class=o3><circle cx=0 cy=-330 r=7 fill='#8aa4ff' /><circle cx=330 cy=0 r=5 fill='#9aa0b4' />"
               "<circle cx=-233 cy=233 r=5 fill='#b7a58a' /></g></svg>")
    return f"<div class=sky><div class=wheel>{rings}<div class=glyphs>{glyphs}</div></div><div class=stars></div></div>"


_CSS = """
*{box-sizing:border-box}
html{background:#070614}
body{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;padding:1.2rem;position:relative;
overflow-x:hidden;color:#efe9ff;line-height:1.6;font-family:ui-sans-serif,system-ui,-apple-system,'Segoe UI',Roboto,sans-serif;
background:radial-gradient(900px 600px at 50% 40%,#2a1a5e 0%,#120c33 55%,#070614 100%)}
.sky{position:fixed;inset:0;overflow:hidden;pointer-events:none}
.stars{position:absolute;inset:0;opacity:.9;background-image:
radial-gradient(1.2px 1.2px at 12% 18%,#fff,transparent),radial-gradient(1px 1px at 78% 12%,#ffe9b8,transparent),
radial-gradient(1.5px 1.5px at 30% 72%,#fff,transparent),radial-gradient(1px 1px at 88% 66%,#cfe0ff,transparent),
radial-gradient(1px 1px at 55% 90%,#fff,transparent),radial-gradient(1.3px 1.3px at 6% 52%,#ffe9b8,transparent),
radial-gradient(1px 1px at 66% 36%,#fff,transparent),radial-gradient(1px 1px at 44% 8%,#cfe0ff,transparent),
radial-gradient(1.2px 1.2px at 94% 90%,#fff,transparent),radial-gradient(1px 1px at 20% 92%,#ffe9b8,transparent);
animation:tw 6s ease-in-out infinite alternate}
@keyframes tw{from{opacity:.55}to{opacity:1}}
.wheel{position:absolute;left:50%;top:50%;width:max(130vmin,760px);height:max(130vmin,760px);margin:calc(max(130vmin,760px)/-2) 0 0 calc(max(130vmin,760px)/-2);
opacity:.8;filter:drop-shadow(0 0 14px #e9c46a55);animation:spin 240s linear infinite}
.wheel svg{position:absolute;inset:0;width:100%;height:100%}
.o1{animation:spin 40s linear infinite;transform-origin:0 0}.o2{animation:spin 90s linear infinite reverse;transform-origin:0 0}
.o3{animation:spin 160s linear infinite;transform-origin:0 0}
.glyphs b{position:absolute;left:50%;top:50%;font-weight:400;font-size:clamp(1.4rem,4vmin,2.6rem);color:#f4d98a;text-shadow:0 0 12px #e9c46a88;
width:2rem;height:2rem;margin:-1rem;text-align:center;line-height:2rem;
transform:rotate(calc(var(--i)*30deg + 15deg)) translateY(calc(max(130vmin,760px)*-.4)) rotate(calc(var(--i)*-30deg - 15deg))}
@keyframes spin{to{transform:rotate(360deg)}}
.card{position:relative;width:100%;max-width:27rem;padding:1.9rem 1.6rem 1.4rem;border-radius:22px;
background:linear-gradient(160deg,#1d174799,#0e0a2ab3);backdrop-filter:blur(7px);-webkit-backdrop-filter:blur(7px);
border:1px solid transparent;background-clip:padding-box;
box-shadow:0 0 0 1px #e9c46a55,0 0 40px #7c5cff33,0 30px 80px #000a, inset 0 1px 0 #ffffff14}
.seal{position:absolute;left:50%;top:-46px;width:92px;height:92px;margin-left:-46px;border-radius:50%;
padding:4px;background:conic-gradient(from 200deg,#ffe9a8,#c98f2a,#fff1c2,#b9801f,#ffe9a8);
box-shadow:0 0 0 6px #120c33,0 0 34px #e9c46a77,0 10px 30px #000a}
.seal img{display:block;width:100%;height:100%;border-radius:50%;object-fit:cover;background:#0b0824}
.card.has-seal{padding-top:3.4rem;margin-top:2.6rem}
.card:before,.card:after{content:"✦";position:absolute;color:#e9c46a;font-size:.85rem;opacity:.9}
.card:before{top:.6rem;left:.8rem}.card:after{bottom:.6rem;right:.8rem}
.brand{display:flex;align-items:center;justify-content:center;gap:.55rem;margin:.1rem 0 1.3rem;
font-family:Georgia,'Iowan Old Style','Palatino Linotype',serif;letter-spacing:.32em;text-transform:uppercase;
font-size:.78rem;color:#e9c46a}
.brand i{font-style:normal;font-size:1.15rem;letter-spacing:0}
.brand:before,.brand:after{content:"";height:1px;flex:1;background:linear-gradient(90deg,transparent,#e9c46a88)}
.brand:after{background:linear-gradient(270deg,transparent,#e9c46a88)}
h2{font-family:Georgia,'Iowan Old Style','Palatino Linotype',serif;font-weight:600;font-size:1.85rem;line-height:1.2;
margin:.2rem 0 .9rem;text-align:center;background:linear-gradient(180deg,#fff3c9,#e9b94f);-webkit-background-clip:text;
background-clip:text;color:transparent}
p{margin:.55rem 0;color:#d6cff5}
code{background:#0b0824;border:1px solid #e9c46a44;border-radius:6px;padding:.05rem .4rem;font-size:.88em;color:#f6e7b4}
.who{text-align:center;color:#a79fd8;font-size:.78rem;letter-spacing:.18em;text-transform:uppercase;margin:.3rem 0 .4rem}
.chip{display:flex;width:max-content;max-width:100%;align-items:center;gap:.55rem;margin:.1rem auto 1.2rem;padding:.4rem .95rem;
border-radius:999px;background:#0b0824cc;border:1px solid #e9c46a66;color:#fff;font-size:.98rem;letter-spacing:.04em}
.chip:before{content:"";width:.65rem;height:.65rem;border-radius:50%;background:#a6ce39;box-shadow:0 0 10px #a6ce39aa}
.perm{list-style:none;padding:0;margin:.4rem 0 1.4rem}
.perm li{display:flex;gap:.7rem;align-items:baseline;padding:.55rem .2rem;color:#ece6ff;border-top:1px solid #e9c46a22}
.perm li:first-child{border-top:0}
.perm li:before{content:"✦";color:#e9c46a;font-size:.8rem}
.btns{display:flex;gap:.7rem}
button,.btn{flex:1;font:inherit;font-weight:700;letter-spacing:.03em;border-radius:14px;padding:.9rem 1rem;cursor:pointer;
text-align:center;text-decoration:none;display:block;border:1px solid transparent;transition:transform .12s,filter .12s}
button:active,.btn:active{transform:scale(.98)}
.primary{background:linear-gradient(180deg,#ffe08a,#e0a93a);color:#2b1b00;box-shadow:0 8px 24px #e0a93a44}
.primary:hover{filter:brightness(1.07)}
.ghost{background:transparent;color:#e9d9a6;border-color:#e9c46a66}
.ghost:hover{background:#e9c46a14}
.fine{color:#8f88c8;font-size:.8rem;margin:1.1rem 0 0;text-align:center}
.token{background:#0b0824;border:1px dashed #e9c46a88;border-radius:12px;padding:.9rem;user-select:all;
font:.82rem ui-monospace,Menlo,Consolas,monospace;color:#f6e7b4;word-break:break-all;white-space:pre-wrap}
.warn{margin-top:.9rem;background:#2a1a10cc;border:1px solid #8a5a24;border-radius:12px;padding:.7rem .9rem;color:#f6d7a6;font-size:.9rem}
a{color:#ffd98a}
.card.wide{max-width:46rem}
.card.wide h2{font-size:1.7rem}.card.wide h3{margin:1.4rem 0 .4rem;font-size:1.05rem;color:#f6e7b4}
.card.wide p,.card.wide li{line-height:1.6}
.tools{list-style:none;padding:0;margin:.4rem 0}.tools li{padding:.45rem 0;border-top:1px solid #e9c46a22;font-size:.93rem}
.tools code{margin-right:.4rem}.tools .w{color:#f6d7a6;font-size:.8rem;margin-left:.4rem}
details>summary{cursor:pointer;color:#ffd98a;margin:.4rem 0}
@media (prefers-reduced-motion:reduce){.wheel,.o1,.o2,.o3,.stars{animation:none}}
"""
_PAGE = ("<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
         "<title>Vedic MCP</title><link rel=icon href=/icon.png><link rel=apple-touch-icon href=/icon.png><style>" + _CSS + "</style><body>" + _sky() + "<main class='card has-seal'>"
         "<div class=seal><img alt='' src='" + _seal_uri() + "'></div>"
         "<div class=brand><i>&#9788;</i><span>Vedic MCP</span></div>@@CONTENT@@"
         "<p class=fine><a href='/help'>Help</a> &middot; <a href='/privacy'>Privacy</a> &middot; <a href='/support'>Support</a></p>"
         "</main></body>")


def _page(inner: str, status: int = 200, wide: bool = False):
    from starlette.responses import HTMLResponse
    page = _PAGE.replace("<main class='card has-seal'>", "<main class='card has-seal wide'>") if wide else _PAGE
    return HTMLResponse(page.replace("@@CONTENT@@", inner), status_code=status,
                        headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})


async def _login(provider: str):
    from starlette.responses import RedirectResponse
    name = "GitHub" if provider == "github" else "ORCID"
    try:
        nonce = secrets.token_urlsafe(16)
        state = make_state(nonce)
    except RuntimeError as exc:
        return _page(f"<h2>Sign-in unavailable</h2><p>{html.escape(str(exc))}</p>", 503)
    url = authorize_url(provider, state)
    if not url:
        return _page(f"<h2>Sign-in unavailable</h2><p>{name} sign-in is not set up on this Space.</p>", 503)
    resp = RedirectResponse(url, status_code=302)
    resp.set_cookie(COOKIE, nonce, max_age=STATE_TTL, httponly=True, secure=True, samesite="lax")
    return resp


async def login(request):
    return await _login("orcid")


async def github_login(request):
    return await _login("github")


async def _github_identity(code: str):
    """Trade a GitHub code for the account's numeric id. Returns ((identity, label), None) or (None, error_response)."""
    try:
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.post(GITHUB_TOKEN, headers={"Accept": "application/json"}, data={
                "client_id": os.environ.get("GITHUB_CLIENT_ID", "").strip(),
                "client_secret": os.environ.get("GITHUB_CLIENT_SECRET", "").strip(),
                "code": code, "redirect_uri": redirect_uri("github")})
            body = r.json() if r.status_code == 200 else {}
            access = body.get("access_token")
            if not access:  # GitHub answers 200 with an error field for a bad code or secret
                why = str(body.get("error", f"HTTP {r.status_code}"))[:60]
                return None, _page(f"<h2>Sign-in failed</h2><p>GitHub refused the code ({html.escape(why)}).</p>"
                                   "<p>Start the sign-in again.</p>", 502)
            u = await c.get(GITHUB_USER, headers={"Authorization": f"Bearer {access}", "Accept": "application/vnd.github+json",
                                                  "User-Agent": "vedic-mcp"})
            info = u.json() if u.status_code == 200 else {}
    except Exception as exc:  # noqa: BLE001
        return None, _page(f"<h2>Sign-in failed</h2><p>Could not reach GitHub ({type(exc).__name__}).</p>", 502)
    uid = info.get("id")
    if not isinstance(uid, int) or isinstance(uid, bool) or uid < 1:
        return None, _page("<h2>Sign-in failed</h2><p>GitHub did not return an account id.</p>", 502)
    login_name = re.sub(r"[^A-Za-z0-9-]", "", str(info.get("login", "")))[:39]
    return (f"github:{uid}", login_name or f"id {uid}"), None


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


async def _callback(request, provider: str):
    q = request.query_params
    state = q.get("state", "")
    if state.startswith("oauth."):  # a connector (Claude/ChatGPT) sign-in, handled in oauth.py
        from vedic_mcp import oauth
        pend = oauth.open_pending(state, request.cookies.get(COOKIE, ""))
        if not pend:
            return _page("<h2>Sign-in failed</h2><p>The sign-in expired or did not match this browser. "
                         "Start again from the connector.</p>", 400)
        if q.get("error") or not q.get("code"):
            return oauth._redirect(pend["ru"], {"error": "access_denied", "state": pend["st"], "iss": oauth.base()}, True)
        ident, bad = await _identity(provider, q["code"])
        return bad or oauth.consent_page(ident[0], pend, ident[1])
    if q.get("error"):
        return _page(f"<h2>Sign-in cancelled</h2><p>The provider said: {html.escape(q.get('error', '')[:80])}.</p>", 400)
    code = q.get("code", "")
    try:
        ok = bool(code) and check_state(state, request.cookies.get(COOKIE, ""))
    except Exception:  # noqa: BLE001
        ok = False
    if not ok:
        return _page("<h2>Sign-in failed</h2><p>The sign-in link expired or did not match this browser. "
                     f"<a href='/auth/{provider}/login'>Try again</a>.</p>", 400)
    ident, bad = await _identity(provider, code)
    if bad:
        return bad
    orcid, label = ident
    token = "vmcp_" + secrets.token_urlsafe(32)
    try:
        storage.set_user_token(orcid, token)
    except Exception as exc:  # noqa: BLE001
        return _page(f"<h2>Signed in, but saving failed</h2><p>{html.escape(str(exc))}</p>", 502)
    resp = _page(
        f"<h2>Signed in</h2><div class=chip>{html.escape(label)}</div>"
        "<p>Your private token. It is shown once, and signing in again replaces it:</p>"
        f"<div class=token>{html.escape(token)}</div>"
        "<p class=fine style='text-align:left'>Only needed for clients that cannot sign in themselves. "
        "Paste it as the <code>token</code> argument of <code>my_updates</code> or <code>save_profile</code>.</p>"
        "<div class=warn>Anyone with this token can read your saved data. Do not share it.</div>")
    resp.delete_cookie(COOKIE)
    return resp


async def _identity(provider: str, code: str):
    """(identity, label) for a provider's code, or (None, error_response)."""
    if provider == "github":
        return await _github_identity(code)
    orcid, bad = await _exchange(code)
    return ((orcid, orcid), None) if not bad else (None, bad)


async def callback(request):
    return await _callback(request, "orcid")


async def github_callback(request):
    return await _callback(request, "github")


async def landing(request):
    gh = ("<p><a class='btn primary' href='/auth/github/login'>Sign in with GitHub</a></p>" if github_enabled() else "")
    orc = f"<p><a class='btn{'' if gh else ' primary'}' href='/auth/orcid/login'>Sign in with ORCID</a></p>"
    return _page("<h2>Your Vedic MCP account</h2><p>Sign in to save your birth details and "
                 f"use them from Claude, ChatGPT or any MCP client.</p>{gh}{orc}"
                 "<p class=fine>To connect Claude or ChatGPT, add the connector URL and sign in there instead.</p>")


async def icon(request):
    from starlette.responses import Response
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "icon.png"), "rb") as f:
            data = f.read()
    except OSError:
        return Response(status_code=404)
    return Response(data, media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})


def attach(app) -> None:
    """Put the sign-in routes ahead of everything else on Gradio's FastAPI app."""
    from starlette.routing import Route
    from vedic_mcp import pages
    app.router.routes[0:0] = pages.routes() + [Route("/icon.png", icon), Route("/favicon.ico", icon),
                              Route("/apple-touch-icon.png", icon), Route("/auth", landing), Route("/auth/", landing),
                              Route("/auth/orcid/login", login), Route("/auth/orcid/callback", callback),
                              Route("/auth/github/login", github_login), Route("/auth/github/callback", github_callback)]


def ui() -> None:
    """Account tab (call inside a Blocks/Tabs context)."""
    import gradio as gr
    prov = default_provider()
    link = base_url() + f"/auth/{prov}/login"
    gr.Markdown("## Account\nSign in to save your birth details and get a private token for AI "
                f"tools.\n\n<a href=\"{link}\" target=\"_blank\" rel=\"noopener\">Sign in with "
                f"{'GitHub' if prov == 'github' else 'ORCID'}</a>")


# ------------------------------------------------------------------ tools
def _who(token: str = "", request=None) -> str:
    """Signed-in identity from the connector (verified by the gate) or, failing that, the pasted token."""
    from vedic_mcp import oauth
    return oauth.identity_from_request(request) or storage.orcid_for_token(token)


def resolve_birth(natal_iso: str = "", lat: float = 0.0, lon: float = 0.0, token: str = "", request=None):
    """Birth data for a tool call: explicit values win; otherwise the signed-in user's saved profile."""
    if natal_iso and str(natal_iso).strip():
        return natal_iso.strip(), float(lat), float(lon), "request"
    try:
        orcid = _who(token, request)
    except Exception:  # noqa: BLE001
        raise ValueError("No birth data given. Pass natal_datetime_iso, natal_latitude and natal_longitude, "
                         "or sign in (connector) and call save_profile once.") from None
    prof = storage.get_profile(orcid)
    if not prof:
        raise ValueError("No saved profile yet: call save_profile once, or pass the birth data.")
    return prof["birth_iso"], float(prof["latitude"]), float(prof["longitude"]), "saved_profile"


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
    from vedic_mcp import forecast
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
