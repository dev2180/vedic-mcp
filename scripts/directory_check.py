#!/usr/bin/env python3
"""One-command check of what the Claude and ChatGPT connector directories ask for.

    python scripts/directory_check.py                      # starts the app on this machine and checks it
    python scripts/directory_check.py --url https://dev2180-vedic-mcp-space.hf.space
    python scripts/directory_check.py --json               # machine-readable

PASS / FAIL / WARN / SKIP lines for everything a computer can check, then a short list of what only a person can do.
Exit code 1 if anything FAILs, 2 if the address cannot be reached. Needs the package's own dependencies (gradio[mcp], httpx), nothing else.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import socket
import struct
import subprocess
import sys
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, ROOT)

TOOL_LIST_LIMIT = 60_000          # characters across the tools/list reply (see tests/test_budgets.py)
NAME_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
ISO_RE = re.compile(r"\d{4}-\d{2}-\d{2}T")
RESULTS: list[tuple[str, str, str]] = []


def rec(status: str, name: str, detail: str = "") -> None:
    RESULTS.append((status, name, detail))


def is_local(url: str) -> bool:
    return bool(re.match(r"^https?://(127\.0\.0\.1|localhost|\[::1\])(:\d+)?(/|$)", url))


# ----------------------------------------------------------------------------- server under test
def start_local():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    url = f"http://127.0.0.1:{port}"
    env = dict(os.environ, PYTHONPATH=ROOT, VEDIC_BASE_URL=url, ORCID_CLIENT_SECRET="directory-check-signing-key",
               ORCID_CLIENT_ID="check", SUPPORT_CONTACT=os.environ.get("SUPPORT_CONTACT", ""))
    proc = subprocess.Popen([sys.executable, "-c", f"from vedic_mcp.app import main; main(port={port})"],
                            env=env, cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(180):
        try:
            socket.create_connection(("127.0.0.1", port), 1).close()
            return url, proc
        except OSError:
            time.sleep(1)
    proc.terminate()
    raise SystemExit("the app did not start within 3 minutes")


# ----------------------------------------------------------------------------- checks
async def list_tools(url: str):
    from mcp import ClientSession
    from mcp.client.streamable_http import streamablehttp_client
    async with streamablehttp_client(url.rstrip("/") + "/gradio_api/mcp/") as (r, w, _):
        async with ClientSession(r, w) as c:
            await c.initialize()
            return (await c.list_tools()).tools


def check_tools(tools) -> list[str]:
    names = [t.name for t in tools]
    rec("PASS" if tools else "FAIL", "tools are listed", f"{len(tools)} tools")
    bad = [n for n in names if not NAME_RE.match(n)]
    rec("FAIL" if bad else "PASS", "tool names are 1-64 characters of letters, digits, _ or -", ", ".join(bad))
    no_title = [t.name for t in tools if not (t.title or (t.annotations and t.annotations.title))]
    rec("FAIL" if no_title else "PASS", "every tool has a title", ", ".join(no_title[:6]))
    no_hint = [t.name for t in tools if not t.annotations or t.annotations.readOnlyHint is None
               or t.annotations.destructiveHint is None]
    rec("FAIL" if no_hint else "PASS", "every tool says read-only / destructive", ", ".join(no_hint[:6]))
    writers = sorted(t.name for t in tools if t.annotations and t.annotations.readOnlyHint is False)
    destructive = sorted(t.name for t in tools if t.annotations and t.annotations.destructiveHint)
    rec("PASS", "tools that change data", f"{len(writers)}: {', '.join(writers)}; destructive: {', '.join(destructive) or 'none'}")
    short = [t.name for t in tools if len(t.description or "") < 40]
    rec("FAIL" if short else "PASS", "every tool has a real description", ", ".join(short[:6]))
    undocumented = [f"{t.name}.{p}" for t in tools for p, v in (t.inputSchema or {}).get("properties", {}).items()
                    if not v.get("description")]
    rec("FAIL" if undocumented else "PASS", "every parameter is described", ", ".join(undocumented[:6]))
    size = sum(len(t.description or "") + len(json.dumps(t.inputSchema)) + len(json.dumps(
        t.annotations.model_dump(exclude_none=True) if t.annotations else {})) for t in tools)
    rec("PASS" if size <= TOOL_LIST_LIMIT else "FAIL", "tool list stays small", f"{size:,} of {TOOL_LIST_LIMIT:,} characters")
    leaks = []
    for t in tools:
        for p, v in (t.inputSchema or {}).get("properties", {}).items():
            d = v.get("default")
            if isinstance(d, str) and ISO_RE.search(d):
                leaks.append(f"{t.name}.{p}")
            # birth place only: calendar tools (panchanga, muhurta, prashna) document a New Delhi default place on purpose
            if p.startswith("natal_") and any(k in p for k in ("latitude", "longitude")) and d not in (None, "", 0, 0.0):
                leaks.append(f"{t.name}.{p}")
    rec("FAIL" if leaks else "PASS", "no tool defaults to a real birth date or place", ", ".join(leaks[:6]))
    return names


def get(httpx, url, **kw):
    try:
        return httpx.get(url, timeout=30, follow_redirects=False, **kw)
    except Exception as exc:  # noqa: BLE001
        return exc


def check_oauth(httpx, url: str) -> None:
    local = is_local(url)
    if local:
        rec("SKIP", "address uses HTTPS", "checked only against the real address")
    else:
        rec("PASS" if url.startswith("https://") else "FAIL", "address uses HTTPS", url)
    r = get(httpx, url + "/mcp")
    if isinstance(r, Exception):
        return rec("FAIL", "the /mcp connector address answers", str(r)[:100])
    ok = r.status_code == 401 and "resource_metadata" in r.headers.get("www-authenticate", "")
    rec("PASS" if ok else "FAIL", "/mcp asks for sign-in and points to its metadata", f"HTTP {r.status_code}")
    pr = get(httpx, url + "/.well-known/oauth-protected-resource/mcp")
    try:
        j = pr.json()
        rec("PASS" if j.get("resource") and j.get("authorization_servers") else "FAIL", "protected-resource metadata", pr.url.path)
    except Exception:  # noqa: BLE001
        rec("FAIL", "protected-resource metadata", f"HTTP {getattr(pr, 'status_code', '?')}")
    am = get(httpx, url + "/.well-known/oauth-authorization-server")
    try:
        m = am.json()
        need = ["authorization_endpoint", "token_endpoint", "registration_endpoint"]
        miss = [k for k in need if not m.get(k)]
        rec("FAIL" if miss else "PASS", "authorization-server metadata has the endpoints", ", ".join(miss))
        rec("PASS" if "S256" in m.get("code_challenge_methods_supported", []) else "FAIL", "PKCE (S256) is offered")
        reg = None
        try:
            reg = httpx.post(m["registration_endpoint"], json={"redirect_uris": ["https://example.org/callback"],
                                                              "client_name": "directory check",
                                                              "token_endpoint_auth_method": "none"}, timeout=30)
        except Exception as exc:  # noqa: BLE001
            rec("FAIL", "clients can register themselves", str(exc)[:100])
        if reg is not None:
            rec("PASS" if reg.status_code in (200, 201) and reg.json().get("client_id") else "FAIL",
                "clients can register themselves", f"HTTP {reg.status_code}")
    except Exception:  # noqa: BLE001
        rec("FAIL", "authorization-server metadata", f"HTTP {getattr(am, 'status_code', '?')}")


def check_pages(httpx, url: str, names: list[str]) -> None:
    texts = {}
    for path in ("/privacy", "/help", "/support"):
        r = get(httpx, url + path)
        ok = not isinstance(r, Exception) and r.status_code == 200 and "text/html" in r.headers.get("content-type", "")
        rec("PASS" if ok else "FAIL", f"{path} page loads", "" if ok else str(getattr(r, "status_code", r))[:80])
        texts[path] = r.text if ok else ""
    p = texts["/privacy"]
    miss = [w for w in ("Last updated", "forget_me", "Supabase", "Hugging Face") if w not in p]
    rec("FAIL" if miss else "PASS", "privacy page says what is stored and how to delete it", "missing: " + ", ".join(miss) if miss else "")
    missing_tools = [n for n in names if f"<code>{n}</code>" not in texts["/help"]]
    rec("FAIL" if missing_tools else "PASS", "help page lists every tool", ", ".join(missing_tools[:6]))
    has_contact = bool(re.search(r"href='(mailto:[^']+|https?://(?!{})[^']+)'".format(re.escape(url.split('//')[1].split('/')[0])),
                                texts["/support"]))
    rec("PASS" if has_contact else "WARN", "support page shows a way to contact the operator",
        "" if has_contact else "set the SUPPORT_CONTACT Space variable")
    ic = get(httpx, url + "/icon.png")
    if isinstance(ic, Exception) or ic.status_code != 200 or ic.content[:8] != b"\x89PNG\r\n\x1a\n":
        rec("FAIL", "icon.png is served", "")
    else:
        w, h = struct.unpack(">II", ic.content[16:24])
        rec("PASS" if min(w, h) >= 128 else "FAIL", "icon.png is served and big enough", f"{w}x{h}")


def check_repo() -> None:
    if not os.path.exists(os.path.join(ROOT, "pyproject.toml")):
        return rec("SKIP", "repository files", "not run from a checkout")
    for f in ("LICENSE", "README.md", "TOOL_GUIDELINES.md"):
        rec("PASS" if os.path.exists(os.path.join(ROOT, f)) else "FAIL", f"{f} exists")
    import vedic_mcp
    pyproject = open(os.path.join(ROOT, "pyproject.toml"), encoding="utf-8").read()
    rec("PASS" if "vedic_mcp.__version__" in pyproject else "FAIL", "version comes from the package", vedic_mcp.__version__)
    needles = ("2004-03-22", "28.9845", "77.7064")
    hits = []
    for dp, _, fs in os.walk(os.path.join(ROOT, "vedic_mcp")):
        for f in fs:
            if f.endswith((".py", ".md", ".json", ".html")):
                t = open(os.path.join(dp, f), encoding="utf-8", errors="ignore").read()
                hits += [f"{f}:{n}" for n in needles if n in t]
    rec("FAIL" if hits else "PASS", "no private birth details in the served code", ", ".join(hits[:4]))


MANUAL = [
    "Paid Claude plan on the account that submits (a directory requirement).",
    "Logo: confirm you have the right to use the seal/portrait image, or replace it. The directory shows it publicly.",
    "Submit the three addresses: connector {url}/mcp, privacy {url}/privacy, support {url}/support.",
    "Paste the reviewer notes from {url}/help (no account needed; sign-in works with any GitHub account).",
    "ChatGPT's directory also needs your own domain for the connector (Space settings, 'Custom domain').",
    "Read a real tool call end to end in each app once (e.g. 'draw my D9 chart') before submitting.",
]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url", help="check a deployed server instead of starting one here")
    ap.add_argument("--json", action="store_true", help="print the results as JSON")
    a = ap.parse_args()
    import httpx
    proc = None
    url = (a.url or "").rstrip("/")
    if not url:
        url, proc = start_local()
    if a.url:  # a server we cannot reach says nothing about the server: report that, not a wall of FAILs
        try:
            r = httpx.get(url + "/privacy", timeout=30)
            blocked = r.status_code == 403 and "proxy" in r.text.lower()
            problem = "blocked by this machine's network settings" if blocked else None
        except Exception as exc:  # noqa: BLE001
            problem = f"{type(exc).__name__}: {str(exc)[:100]}"
        if problem:
            print(f"Cannot reach {url}: {problem}.\nNothing was checked. Run this on a machine that can open the address.")
            return 2
    try:
        try:
            names = check_tools(asyncio.run(list_tools(url)))
        except Exception as exc:  # noqa: BLE001
            rec("FAIL", "the tool list can be read over MCP", f"{type(exc).__name__}: {str(exc)[:100]}")
            names = []
        check_oauth(httpx, url)
        check_pages(httpx, url, names)
        check_repo()
    finally:
        if proc:
            proc.terminate()
    fails = [r for r in RESULTS if r[0] == "FAIL"]
    if a.json:
        print(json.dumps({"url": url, "results": [dict(zip(("status", "check", "detail"), r)) for r in RESULTS],
                          "manual": [m.format(url=url) for m in MANUAL], "failed": len(fails)}, indent=1))
    else:
        for s, n, d in RESULTS:
            print(f"{s:<5} {n}" + (f"  ({d})" if d else ""))
        print(f"\n{len(RESULTS) - len(fails)} of {len(RESULTS)} checks are not failing; {len(fails)} FAIL, "
              f"{sum(1 for r in RESULTS if r[0] == 'WARN')} WARN.")
        print("\nStill for a person to do:")
        for m in MANUAL:
            print(" - " + m.format(url=url))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
