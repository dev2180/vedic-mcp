"""The other cards (transit animation, dasha, today, strength): payloads, MCP wire format, and each page in headless Chrome."""
import asyncio
import json
import os
import shutil
import socket
import subprocess
import sys
import time

import pytest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
from vedic_mcp import api_tools, cards, widget  # noqa: E402

BIRTH = dict(natal_datetime_iso="2001-07-15T09:20:00+05:30", natal_latitude=28.6139, natal_longitude=77.2090)
CHROME = "/usr/bin/google-chrome"
CALLS = {
    "show_transits": dict(**BIRTH, start_date="2026-12-10", end_date="2027-02-10", frames=40),
    "show_dasha": dict(**BIRTH, when_iso="2026-12-10T12:00:00+05:30"),
    "show_today": dict(**BIRTH, when_iso="2026-12-10T12:00:00+05:30", latitude=28.61, longitude=77.21, place="New Delhi"),
    "show_strength": dict(**BIRTH),
    "show_scene": dict(**BIRTH, theme="neon", script=json.dumps([
        {"do": "chart", "caption": "Birth chart", "highlight": ["Jupiter"], "zoom": ["Jupiter"]},
        {"do": "rotate", "refs": ["house:7", "bhavat:7"], "transition": "flip"},
        {"do": "compare", "charts": "D1,D9", "transition": "slide"}])),
}
HEAVY_TOOLS = ("show_transits", "show_scene")


def _out(tool):
    out = json.loads(getattr(api_tools, tool)(**CALLS[tool]))
    assert out["status"] == "ok", out
    return out["data"]


@pytest.mark.parametrize("tool", sorted(CALLS))
def test_payload_shape(tool):
    d = _out(tool)
    kind = widget.CARDS[tool][1]
    assert d["view"]["kind"] == kind and "already" in d["summary"] and "<svg" not in d["summary"]
    assert len(json.dumps(d["view"])) < 8000, "the view goes to the model: keep it small"
    assert len(d["summary"]) < 3500
    assert (tool in HEAVY_TOOLS) == ("heavy" in d)


def test_transit_bulk_data_stays_out_of_the_models_text():
    d = _out("show_transits")
    from mcp import types
    res = widget.split_tool_result(types.CallToolResult(content=[types.TextContent(type="text", text=json.dumps(
        {"status": "ok", "data": d, "error": None}))]), "show_transits")
    assert widget.HEAVY in res.meta and "lons" in res.meta[widget.HEAVY]
    assert "lons" not in res.content[0].text and "lons" not in json.dumps(res.structuredContent)
    assert res.meta["ui"]["resourceUri"] == cards.TRANSIT_URI


def test_every_tool_links_to_its_own_registered_page():
    uris = set()
    for tool, (uri, kind, *_rest) in widget.CARDS.items():
        meta = getattr(api_tools, tool)._mcp_meta
        assert meta["ui"]["resourceUri"] == uri == meta["openai/outputTemplate"]
        assert uri not in uris and uri.startswith("ui://vedic/") and uri.endswith("-v1.html")
        uris.add(uri)
        html = widget.page_html(uri)
        assert "VedicBridge" in html or uri == widget.CHART_URI
        assert "https://" not in html.replace("https://www.w3.org", "") and "fetch(" not in html, tool
        # the animation page (existing, also served at /anim) builds a few elements from fixed planet names and colours the
        # server sets; the other pages never use innerHTML
        unsafe = ("document.write", "eval(", "new Function", "<script src", "<link ") + (() if tool == "show_transits" else ("innerHTML",))
        for bad in unsafe:
            assert bad not in html, (tool, bad)


def test_bad_input_fails_cleanly():
    assert json.loads(api_tools.show_transits(**BIRTH, chart="D1,D9"))["status"] == "failed"
    assert json.loads(api_tools.show_dasha())["status"] == "failed"       # no birth data


def _free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    return port


def test_over_a_real_mcp_client():
    from mcp import ClientSession
    from mcp.client.streamable_http import streamablehttp_client

    port = _free_port()
    env = dict(os.environ, PYTHONPATH=ROOT, SYSTEM="spaces", SPACE_ID="dev2180/vedic-mcp-space")
    p = subprocess.Popen([sys.executable, "-c", f"from vedic_mcp.app import main; main(local=True, port={port})"],
                         env=env, cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    async def go():
        async with streamablehttp_client(f"http://127.0.0.1:{port}/gradio_api/mcp/") as (r, w, _):
            async with ClientSession(r, w) as c:
                await c.initialize()
                tools = {t.name: t for t in (await c.list_tools()).tools}
                res = {str(x.uri): x for x in (await c.list_resources()).resources}
                pages = {u: await c.read_resource(u) for u in res}
                calls = {t: await c.call_tool(t, a) for t, a in CALLS.items()}
                return tools, res, pages, calls
    try:
        for _ in range(120):
            try:
                socket.create_connection(("127.0.0.1", port), 1).close()
                break
            except OSError:
                time.sleep(1)
        tools, res, pages, calls = asyncio.run(go())
    finally:
        p.terminate()
        p.wait(10)
    for tool, (uri, kind, *_r) in widget.CARDS.items():
        assert tools[tool].meta["ui"]["resourceUri"] == uri and tools[tool].annotations.readOnlyHint is True
        assert uri in res and res[uri].mimeType == widget.MIME
        item = pages[uri].contents[0]
        assert item.mimeType == widget.MIME and len(item.text) > 5000 and item.meta["ui"]["prefersBorder"] is True
    for tool, r in calls.items():
        kind = widget.CARDS[tool][1]
        assert not r.isError and len(r.content) == 1 and r.structuredContent["kind"] == kind, (tool, r.content[0].text[:300])
        assert r.meta["ui"]["resourceUri"] == widget.CARDS[tool][0]
        assert ("vedic/heavy" in r.meta) == (tool in HEAVY_TOOLS)


# --------------------------------------------------------------------------- pages in a browser
def _py_with_playwright():
    for c in (sys.executable, shutil.which("python3"), "/usr/local/bin/python3"):
        if c and os.path.exists(c) and subprocess.run([c, "-c", "import playwright"], capture_output=True).returncode == 0:
            return c
    return None


needs_browser = pytest.mark.skipif(not os.path.exists(CHROME) or _py_with_playwright() is None, reason="no Chrome/Playwright")

CHECKS = {   # what must be on the page after the host pushes the tool result
    "show_transits": "document.querySelectorAll('#ch *').length > 20 && document.querySelector('#err').textContent === ''",
    "show_dasha": "document.querySelectorAll('.bar .seg').length >= 8 && document.body.innerText.toLowerCase().includes('moon-rahu')",
    "show_today": "document.querySelectorAll('.hs').length === 12 && document.body.innerText.toLowerCase().includes('rahu kaala')",
    "show_strength": "document.querySelectorAll('.col').length === 12 && document.querySelectorAll('.row .fill').length === 7",
    "show_scene": "document.querySelectorAll('.stage .layer svg').length >= 1 && document.querySelectorAll('.ctl button').length === 3 && document.querySelector('.count').textContent === '1 / 5'",
}


@needs_browser
@pytest.mark.parametrize("tool", sorted(CALLS))
def test_page_draws_in_a_host_frame(tool, tmp_path):
    d = _out(tool)
    uri = widget.CARDS[tool][0]
    (tmp_path / "card.html").write_text(widget.page_html(uri), encoding="utf-8")
    meta = {widget.HEAVY: d["heavy"]} if "heavy" in d else {}
    (tmp_path / "msg.json").write_text(json.dumps({"structuredContent": d["view"], "_meta": meta}))
    shot = os.path.join(ROOT, "tests", "_shots", f"{tool}.png")
    os.makedirs(os.path.dirname(shot), exist_ok=True)
    code = f"""
import json
from playwright.sync_api import sync_playwright
msg = json.load(open({str(tmp_path / 'msg.json')!r}))
host = '''<body style="margin:0;background:#212121"><iframe id=f src="file://{tmp_path}/card.html" style="width:360px;height:900px;border:0"></iframe><script>
window.sent=[]; const f=document.getElementById('f');
addEventListener('message', e => {{ if (e.source!==f.contentWindow) return; sent.push(e.data.method||'reply');
  if (e.data.method==='ui/initialize') f.contentWindow.postMessage({{jsonrpc:'2.0',id:e.data.id,result:{{protocolVersion:'x',hostContext:{{theme:'dark'}}}}}},'*'); }});
window.push = m => f.contentWindow.postMessage({{jsonrpc:'2.0',method:'ui/notifications/tool-result',params:m}},'*');
</script>'''
open({str(tmp_path / 'host.html')!r}, 'w').write(host)
res = {{}}
with sync_playwright() as p:
    b = p.chromium.launch(executable_path={CHROME!r}, args=['--no-sandbox'])
    pg = b.new_page(viewport={{'width': 380, 'height': 920}})
    errors = []; pg.on('pageerror', lambda e: errors.append(str(e)))
    pg.goto('file://{tmp_path}/host.html'); pg.wait_for_timeout(600)
    pg.evaluate('m => push(m)', msg); pg.wait_for_timeout(1500)
    fr = pg.frames[1]
    res['ok'] = fr.evaluate({'() => ' + CHECKS[tool]!r})
    res['overflow'] = fr.evaluate('document.documentElement.scrollWidth - window.innerWidth')
    res['font'] = fr.evaluate('parseFloat(getComputedStyle(document.body).fontSize)')
    res['sent'] = pg.evaluate('sent'); res['errors'] = errors
    res['text'] = fr.evaluate('document.body.innerText')[:300]
    pg.screenshot(path={shot!r}, full_page=True)
    b.close()
print(json.dumps(res))
"""
    r = subprocess.run([_py_with_playwright(), "-c", code], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr[-800:]
    out = json.loads(r.stdout.strip().splitlines()[-1])
    assert out["ok"], out
    assert not out["errors"], out
    assert out["overflow"] <= 1, ("sideways overflow at phone width", out)
    assert out["font"] >= 15 or tool == "show_transits", out
    assert "ui/initialize" in out["sent"] and "ui/notifications/initialized" in out["sent"], out
    assert os.path.getsize(shot) > 5000
