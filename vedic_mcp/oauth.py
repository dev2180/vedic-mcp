"""oauth.py - lets MCP connectors (Claude, ChatGPT) sign in once (GitHub, or ORCID), no pasted token.

This Space is both the MCP server and a small OAuth 2.1 authorization server (PKCE, S256 only):
  /mcp                                    the signed-in MCP endpoint (401 + pointer to the metadata below)
  /.well-known/oauth-protected-resource   RFC 9728  where to sign in
  /.well-known/oauth-authorization-server RFC 8414  endpoints and capabilities
  /oauth/register                         RFC 7591  connectors register themselves
  /oauth/authorize -> ORCID -> consent -> redirect back with a one-time code
  /oauth/token                            code -> access token (1 h) + refresh token (90 days, rotated)
The public endpoint /gradio_api/mcp/ is left exactly as it was.

Design notes
- Stateless where possible: client ids, codes and access tokens are HMAC-signed blobs. Only refresh
  tokens live in Supabase (hashed). The signing key is derived from ORCID_CLIENT_SECRET.
- The gate strips any caller-supplied identity header on EVERY request, and tools trust only a
  signed one that the gate itself sets after checking the bearer token.
"""
import base64
import hashlib
import hmac
import html
import json
import os
import re
import secrets
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlencode, urlparse

from vedic_mcp import account
from vedic_mcp import storage

IDENT_HEADER = b"x-vedic-identity"
# Some connector clients never renew an expired access token and send the user through sign-in again, so the access token
# lives for a week by default. A stolen token would work until it expires; rotating ORCID_CLIENT_SECRET revokes all of them.
ACCESS_TTL = int(os.environ.get("VEDIC_ACCESS_TTL", str(7 * 24 * 3600)))
REFRESH_TTL_DAYS = 90
CODE_TTL = 300
PKCE_CHALLENGE = re.compile(r"^[A-Za-z0-9_-]{43}$")
PKCE_VERIFIER = re.compile(r"^[A-Za-z0-9._~-]{43,128}$")
_USED_CODES: dict[str, float] = {}


def base() -> str:
    return account.base_url()


def resource() -> str:
    return base() + "/mcp"


# ------------------------------------------------------------- signed blobs
def _b64e(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _b64d(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _key(purpose: str) -> bytes:
    secret = os.environ.get("ORCID_CLIENT_SECRET", "").strip()
    if not secret:
        raise RuntimeError("ORCID_CLIENT_SECRET is not set")
    return hmac.new(secret.encode(), b"vedic-oauth-v1:" + purpose.encode(), hashlib.sha256).digest()


def seal(purpose: str, payload: dict, ttl: int | None = None) -> str:
    body = dict(payload)
    if ttl:
        body["exp"] = int(time.time()) + ttl
    raw = _b64e(json.dumps(body, separators=(",", ":")).encode())
    return raw + "." + _b64e(hmac.new(_key(purpose), raw.encode(), hashlib.sha256).digest())


def unseal(purpose: str, token: str) -> dict | None:
    try:
        raw, sig = token.split(".")
        if not hmac.compare_digest(sig, _b64e(hmac.new(_key(purpose), raw.encode(), hashlib.sha256).digest())):
            return None
        body = json.loads(_b64d(raw))
        if not isinstance(body, dict) or body.get("exp", time.time() + 1) < time.time():
            return None
        return body
    except Exception:  # noqa: BLE001 - any malformed token is simply invalid
        return None


def _h(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()[:22]


def identity_from_request(request) -> str | None:
    """The identity (ORCID iD or github:<id>) the gate verified for this call, or None. Safe to call with request=None."""
    try:
        value = request.headers.get(IDENT_HEADER.decode(), "") if request is not None else ""
        body = unseal("ident", value) if value else None
        return body["o"] if body and account.valid_identity(body.get("o", "")) else None
    except Exception:  # noqa: BLE001
        return None


# --------------------------------------------------------------- responses
def _cors(h: dict | None = None) -> dict:
    return {"Access-Control-Allow-Origin": "*", "Access-Control-Allow-Headers": "*",
            "Access-Control-Allow-Methods": "GET, POST, OPTIONS", **(h or {})}


def _json(data: dict, status: int = 200, extra: dict | None = None):
    from starlette.responses import JSONResponse
    return JSONResponse(data, status_code=status, headers=_cors({"Cache-Control": "no-store", **(extra or {})}))


def _oauth_error(code: str, desc: str = "", status: int = 400):
    return _json({"error": code, **({"error_description": desc} if desc else {})}, status)


def _preflight(request):
    from starlette.responses import Response
    return Response(status_code=204, headers=_cors())


def _redirect(url: str, params: dict, cookie_clear: bool = False):
    from starlette.responses import RedirectResponse
    sep = "&" if urlparse(url).query else "?"
    resp = RedirectResponse(url + sep + urlencode({k: v for k, v in params.items() if v}), status_code=303)
    resp.headers["Cache-Control"] = "no-store"
    if cookie_clear:
        resp.delete_cookie(account.COOKIE)
    return resp


# ------------------------------------------------------------------ metadata
async def protected_resource(request):
    return _json({"resource": resource(), "authorization_servers": [base()],
                  "bearer_methods_supported": ["header"], "scopes_supported": ["offline_access"],
                  "resource_name": "Vedic MCP"})


async def server_metadata(request):
    b = base()
    return _json({"issuer": b, "authorization_endpoint": b + "/oauth/authorize", "token_endpoint": b + "/oauth/token",
                  "registration_endpoint": b + "/oauth/register", "response_types_supported": ["code"],
                  "grant_types_supported": ["authorization_code", "refresh_token"],
                  "code_challenge_methods_supported": ["S256"], "token_endpoint_auth_methods_supported": ["none"],
                  "scopes_supported": ["offline_access"],
                  "authorization_response_iss_parameter_supported": True})


# ------------------------------------------------------------ registration
def _valid_redirect(u) -> bool:
    if not isinstance(u, str) or len(u) > 500:
        return False
    p = urlparse(u)
    if not p.netloc or p.fragment:
        return False
    return p.scheme == "https" or (p.scheme == "http" and p.hostname in ("localhost", "127.0.0.1", "::1"))


async def register(request):
    try:
        body = json.loads((await request.body())[:8192] or b"{}")
        uris = body.get("redirect_uris")
    except ValueError:
        return _oauth_error("invalid_client_metadata", "body must be JSON")
    if not isinstance(uris, list) or not 1 <= len(uris) <= 10 or not all(_valid_redirect(u) for u in uris):
        return _oauth_error("invalid_redirect_uri", "redirect_uris must be 1-10 https (or localhost) URLs")
    name = re.sub(r"[\x00-\x1f]", "", str(body.get("client_name") or "MCP client"))[:80]
    cid = seal("client", {"ru": uris, "n": name})
    return _json({"client_id": cid, "client_id_issued_at": int(time.time()), "client_name": name,
                  "redirect_uris": uris, "grant_types": ["authorization_code", "refresh_token"],
                  "response_types": ["code"], "token_endpoint_auth_method": "none"}, 201)


# ---------------------------------------------------------------- authorize
def _error_page(msg: str, status: int = 400):
    return account._page(f"<h2>Cannot continue</h2><p>{html.escape(msg)}</p><p class=fine>Go back to the connector and start again.</p>", status)


async def authorize(request):
    from starlette.responses import RedirectResponse
    q = request.query_params
    try:
        client = unseal("client", q.get("client_id", "")[:2000])
    except Exception:  # noqa: BLE001
        client = None
    if not client:
        return _error_page("Unknown connector. Remove it and add it again.")
    ru = q.get("redirect_uri") or (client["ru"][0] if len(client["ru"]) == 1 else "")
    if ru not in client["ru"]:
        return _error_page("This redirect address was not registered by the connector.")
    state = q.get("state", "")[:512]

    def err(code: str):
        return _redirect(ru, {"error": code, "state": state, "iss": base()})

    if q.get("response_type") != "code":
        return err("unsupported_response_type")
    cc = q.get("code_challenge", "")
    if q.get("code_challenge_method") != "S256" or not PKCE_CHALLENGE.match(cc):
        return err("invalid_request")
    res = q.get("resource", "")
    if res and res.rstrip("/") not in (resource(), base()):
        return err("invalid_target")
    nonce = secrets.token_urlsafe(16)
    pend = seal("pending", {"cid": _h(q["client_id"]), "cn": client["n"], "ru": ru, "cc": cc, "st": state, "n": nonce}, 600)
    url = account.authorize_url(account.default_provider(), "oauth." + pend)
    if not url:
        return _error_page("Sign-in is not configured on this server.", 503)
    resp = RedirectResponse(url, status_code=302)
    resp.set_cookie(account.COOKIE, nonce, max_age=600, httponly=True, secure=True, samesite="lax")
    return resp


def open_pending(state: str, nonce_cookie: str) -> dict | None:
    """Validate the state coming back from ORCID for a connector sign-in."""
    body = unseal("pending", state[len("oauth."):])
    if body and hmac.compare_digest(body.get("n", ""), nonce_cookie or ""):
        return body
    return None


def consent_page(orcid: str, pend: dict, label: str | None = None):
    ticket = seal("consent", {**pend, "o": orcid}, 600)
    host = html.escape(urlparse(pend["ru"]).netloc)
    name = html.escape(pend["cn"])
    return account._page(
        f"<h2>Connect {name}?</h2>"
        f"<p class=who>Signing in as</p><div class=chip>{html.escape(label or orcid)}</div>"
        f"<p><b>{name}</b> will be able to:</p>"
        "<ul class=perm><li>Save and read your birth details</li>"
        "<li>Run the chart, dasha and transit tools for you</li>"
        "<li>Keep your updates feed up to date</li></ul>"
        "<form method=post action='/oauth/approve'>"
        f"<input type=hidden name=ticket value='{html.escape(ticket)}'>"
        "<div class=btns><button class=ghost name=decision value=deny>Deny</button>"
        "<button class=primary name=decision value=approve>Allow</button></div></form>"
        f"<p class=fine>You will return to <code>{host}</code>. Only allow connectors you just added yourself. "
        "You can revoke access any time by removing the connector.</p>")


async def approve(request):
    form = parse_qs((await request.body())[:20000].decode("utf-8", "ignore"))
    t = unseal("consent", form.get("ticket", [""])[0])
    if not t or not hmac.compare_digest(t.get("n", ""), request.cookies.get(account.COOKIE, "")):
        return _error_page("This approval link expired or belongs to another browser. Start again from the connector.")
    ru, st = t["ru"], t["st"]
    if form.get("decision", [""])[0] != "approve":
        return _redirect(ru, {"error": "access_denied", "state": st, "iss": base()}, True)
    try:
        storage.ensure_user(t["o"])
    except Exception as exc:  # noqa: BLE001
        return _redirect(ru, {"error": "server_error", "error_description": type(exc).__name__, "state": st, "iss": base()}, True)
    code = seal("code", {"cid": t["cid"], "ru": ru, "cc": t["cc"], "o": t["o"], "j": secrets.token_urlsafe(12)}, CODE_TTL)
    return _redirect(ru, {"code": code, "state": st, "iss": base()}, True)


# -------------------------------------------------------------------- token
def _issue(orcid: str, cid_hash: str) -> dict:
    access = "vat_" + seal("access", {"o": orcid, "c": cid_hash, "aud": resource()}, ACCESS_TTL)
    refresh = "vrt_" + secrets.token_urlsafe(32)
    expires = (datetime.now(timezone.utc) + timedelta(days=REFRESH_TTL_DAYS)).isoformat()
    storage.add_refresh(storage.hash_token(refresh), orcid, cid_hash, expires)
    return {"access_token": access, "token_type": "Bearer", "expires_in": ACCESS_TTL, "refresh_token": refresh}


def _prune():
    now = time.time()
    for k in [k for k, v in _USED_CODES.items() if v < now]:
        _USED_CODES.pop(k, None)


async def token(request):
    form = {k: v[0] for k, v in parse_qs((await request.body())[:20000].decode("utf-8", "ignore")).items()}
    client_id, grant = form.get("client_id", ""), form.get("grant_type", "")
    if not unseal("client", client_id[:2000]):
        return _oauth_error("invalid_client", "unknown client_id", 401)
    chash = _h(client_id)
    try:
        if grant == "authorization_code":
            code = unseal("code", form.get("code", ""))
            if not code or code["cid"] != chash:
                return _oauth_error("invalid_grant", "code is invalid or expired")
            if form.get("redirect_uri") and form["redirect_uri"] != code["ru"]:
                return _oauth_error("invalid_grant", "redirect_uri mismatch")
            verifier = form.get("code_verifier", "")
            if not PKCE_VERIFIER.match(verifier) or not hmac.compare_digest(
                    _b64e(hashlib.sha256(verifier.encode()).digest()), code["cc"]):
                return _oauth_error("invalid_grant", "PKCE verification failed")
            res = form.get("resource", "")
            if res and res.rstrip("/") not in (resource(), base()):
                return _oauth_error("invalid_target")
            _prune()
            if code["j"] in _USED_CODES:
                return _oauth_error("invalid_grant", "code already used")
            _USED_CODES[code["j"]] = time.time() + 2 * CODE_TTL
            return _json(_issue(code["o"], chash))
        if grant == "refresh_token":
            row = storage.take_refresh(storage.hash_token(form.get("refresh_token", "")))
            if not row or row["client_id"] != chash or datetime.fromisoformat(
                    row["expires_at"].replace("Z", "+00:00")) < datetime.now(timezone.utc):
                return _oauth_error("invalid_grant", "refresh token is invalid or expired")
            return _json(_issue(row["orcid"], chash))
    except storage.StorageError as exc:
        return _oauth_error("server_error", str(exc)[:120], 503)
    return _oauth_error("unsupported_grant_type")


# --------------------------------------------------------------------- gate
class Gate:
    """ASGI middleware: strips caller-supplied identity, guards /mcp, and maps /mcp to Gradio's MCP app."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        # Gradio relays the header to the tool over its own loopback HTTP call, so keep it there; anything
        # arriving from outside loses it. Either way tools accept only an HMAC-signed value (see unseal).
        loopback = (scope.get("client") or ("", 0))[0] in ("127.0.0.1", "::1")
        headers = [(k, v) for k, v in scope["headers"] if loopback or k != IDENT_HEADER]
        path = scope["path"]
        if path != "/mcp" and not path.startswith("/mcp/"):
            return await self.app({**scope, "headers": headers}, receive, send)
        auth = dict(headers).get(b"authorization", b"").decode()
        token_str = auth[7:].strip() if auth[:7].lower() == "bearer " else ""
        body = None
        try:
            body = unseal("access", token_str[4:]) if token_str.startswith("vat_") else None
        except Exception:  # noqa: BLE001
            body = None
        if not body or body.get("aud") != resource():
            challenge = f'Bearer resource_metadata="{base()}/.well-known/oauth-protected-resource/mcp"'
            if token_str:
                challenge += ', error="invalid_token"'
            payload = b'{"error":"unauthorized","detail":"sign in through the connector"}'
            await send({"type": "http.response.start", "status": 401, "headers": [
                (b"www-authenticate", challenge.encode()), (b"content-type", b"application/json"),
                (b"content-length", str(len(payload)).encode()), (b"cache-control", b"no-store")]})
            return await send({"type": "http.response.body", "body": payload})
        headers = [(k, v) for k, v in headers if k != IDENT_HEADER]  # never trust a client-supplied one on /mcp
        headers.append((IDENT_HEADER, seal("ident", {"o": body["o"]}, 300).encode()))
        new_path = "/gradio_api/mcp/" + path[5:].lstrip("/")
        return await self.app({**scope, "headers": headers, "path": new_path, "raw_path": new_path.encode()},
                              receive, send)


async def openai_challenge(request):
    """OpenAI's domain-verification token, served as plain text from the OPENAI_APPS_VERIFICATION_TOKEN Space variable."""
    from starlette.responses import PlainTextResponse
    tok = os.environ.get("OPENAI_APPS_VERIFICATION_TOKEN", "").strip()
    if not tok or any(c in tok for c in "\r\n\t <>\"'"):
        return PlainTextResponse("not found", status_code=404)
    return PlainTextResponse(tok, headers={"cache-control": "no-store"})


def attach(app) -> None:
    """Add the OAuth routes and the gate to Gradio's FastAPI app (call after launch)."""
    from starlette.middleware import Middleware
    from starlette.routing import Route
    both = ["GET", "OPTIONS"]
    routes = [
        Route("/.well-known/oauth-protected-resource", protected_resource, methods=both),
        Route("/.well-known/oauth-protected-resource/mcp", protected_resource, methods=both),
        Route("/.well-known/oauth-authorization-server", server_metadata, methods=both),
        Route("/.well-known/openai-apps-challenge", openai_challenge, methods=["GET"]),
        Route("/oauth/register", register, methods=["POST"]),
        Route("/oauth/authorize", authorize, methods=["GET"]),
        Route("/oauth/approve", approve, methods=["POST"]),
        Route("/oauth/token", token, methods=["POST"]),
    ]
    app.router.routes[0:0] = routes
    app.user_middleware.insert(0, Middleware(Gate))
    app.middleware_stack = None
