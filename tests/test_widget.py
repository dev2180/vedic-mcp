"""show_chart: the chart card page, the tool that feeds it, the resource over a real MCP client, and the page in a browser."""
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
from vedic_mcp import api_tools, toolmeta, widget  # noqa: E402

BIRTH = dict(natal_datetime_iso="2001-07-15T09:20:00+05:30", natal_latitude=28.6139, natal_longitude=77.2090)
WHEN = "2026-12-10T12:00:00+00:00"
CHROME = "/usr/bin/google-chrome"


def _payload(charts="D9"):
    out = json.loads(api_tools.show_chart(**BIRTH, charts=charts, when_iso=WHEN))
    assert out["status"] == "ok", out
    return out["data"]


def test_payload_has_summary_for_the_model_and_view_for_the_card():
    d = _payload("D9,D10")
    assert d["view"]["kind"] == "chart-card" and [c["chart"] for c in d["view"]["charts"]] == ["D9", "D10"]
    assert "D9 Navamsa" in d["summary"] and "already drawn" in d["summary"] and "<svg" not in d["summary"]
    c = d["view"]["charts"][0]
    assert c["checks"] == "passed" and c["svg"].startswith("<svg") and len(c["rows"]) >= 9
    assert {"planet", "sign", "house", "degree"} <= set(c["rows"][0])


def test_too_many_charts_and_bad_input_fail_cleanly():
    out = json.loads(api_tools.show_chart(**BIRTH, charts="D1,D2,D3,D4,D5", when_iso=WHEN))
    assert out["status"] == "failed" and "at most" in out["error"]
    assert json.loads(api_tools.show_chart())["status"] == "failed"      # no birth data


def test_tool_is_linked_to_the_page_and_registered():
    assert api_tools.show_chart._mcp_meta["ui"]["resourceUri"] == widget.CHART_URI
    assert api_tools.show_chart._mcp_meta["openai/outputTemplate"] == widget.CHART_URI
    assert "show_chart" in {f.__name__ for f in api_tools.TOOLS} and "show_chart" in toolmeta.TABLE
    assert widget.MIME == "text/html;profile=mcp-app"


def test_page_makes_no_outside_requests_and_uses_no_unsafe_sinks():
    html = widget.chart_html()
    assert "http://" not in html.replace("http://www.w3.org", "") and "https://" not in html
    for bad in ("innerHTML", "document.write", "eval(", "new Function", "fetch(", "XMLHttpRequest", "<script src", "<link "):
        assert bad not in html, bad


def test_split_leaves_other_results_and_errors_alone():
    from mcp import types
    err = types.CallToolResult(content=[types.TextContent(type="text", text="boom")], isError=True)
    assert widget.split_tool_result(err) is err
    plain = types.CallToolResult(content=[types.TextContent(type="text", text='{"status":"ok","data":{"a":1}}')])
    assert widget.split_tool_result(plain) is plain
    failed = widget.split_tool_result(types.CallToolResult(
        content=[types.TextContent(type="text", text='{"status":"failed","error":"ValueError: x"}')]))
    assert failed.isError and failed.content[0].text == "ValueError: x" and not failed.meta


def _free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    return port


def test_over_a_real_mcp_client():
    """tools/list links the tool to the page, resources/list + read serve it, and tools/call returns text for the model
    plus the view as structuredContent (and nothing widget-only in the text)."""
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
                tools = (await c.list_tools()).tools
                res = await c.list_resources()
                page = await c.read_resource(widget.CHART_URI)
                ok = await c.call_tool("show_chart", {**BIRTH, "charts": "D9", "when_iso": WHEN})
                bad = await c.call_tool("show_chart", {**BIRTH, "charts": "D1,D2,D3,D4,D5", "when_iso": WHEN})
                other = await c.call_tool("health", {})
                return tools, res, page, ok, bad, other
    try:
        for _ in range(120):
            try:
                socket.create_connection(("127.0.0.1", port), 1).close()
                break
            except OSError:
                time.sleep(1)
        tools, res, page, ok, bad, other = asyncio.run(go())
    finally:
        p.terminate()
        p.wait(10)
    t = next(t for t in tools if t.name == "show_chart")
    assert t.meta["ui"]["resourceUri"] == widget.CHART_URI and t.meta["openai/outputTemplate"] == widget.CHART_URI
    assert t.annotations.readOnlyHint is True and t.title
    assert [str(r.uri) for r in res.resources if str(r.uri) == widget.CHART_URI] == [widget.CHART_URI]
    item = page.contents[0]
    assert item.mimeType == widget.MIME and "ui/initialize" in item.text and item.meta["ui"]["prefersBorder"] is True
    assert not ok.isError and len(ok.content) == 1 and "D9 Navamsa" in ok.content[0].text and "<svg" not in ok.content[0].text
    assert ok.structuredContent["kind"] == "chart-card" and ok.structuredContent["charts"][0]["svg"].startswith("<svg")
    assert ok.meta["ui"]["resourceUri"] == widget.CHART_URI
    assert bad.isError and "at most" in bad.content[0].text
    assert not other.isError and other.structuredContent is None or "kind" not in (other.structuredContent or {})


# --------------------------------------------------------------------------- the page in a browser
needs_browser = pytest.mark.skipif(not (os.path.exists(CHROME) and shutil.which("python3")),
                                   reason="no Chrome available for the page test")


def _browser_run(script_body: str) -> dict:
    """Run a Playwright script in a separate interpreter (the test venv may lack playwright); it prints one JSON line."""
    code = "import json,sys\nfrom playwright.sync_api import sync_playwright\n" + script_body
    py = next((c for c in (sys.executable, shutil.which("python3"), "/usr/local/bin/python3")
               if c and os.path.exists(c) and subprocess.run([c, "-c", "import playwright"], capture_output=True).returncode == 0), None)
    if py is None:
        pytest.skip("playwright not installed")
    r = subprocess.run([py, "-c", code], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr[-800:]
    return json.loads(r.stdout.strip().splitlines()[-1])


@needs_browser
def test_card_draws_the_chart_from_a_host_message_and_from_window_openai(tmp_path):
    view = _payload("D9,D10")["view"]
    page = tmp_path / "card.html"
    page.write_text(widget.chart_html(), encoding="utf-8")
    shot = tmp_path / "card.png"
    (tmp_path / "view.json").write_text(json.dumps(view))
    hostile = {**view, "charts": [{**view["charts"][0], "name": "<img src=x onerror=window.__pwned=1>",
                                   "svg": "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 10 10' onload='window.__pwned=1'>"
                                          "<script>window.__pwned=1</script><foreignObject><div>x</div></foreignObject>"
                                          "<a href='javascript:window.__pwned=1'><text x='1' y='5' onclick='window.__pwned=1'>ok</text></a>"
                                          "<rect width='3' height='3' style='background:url(http://evil/x)'/></svg>"}]}
    (tmp_path / "hostile.json").write_text(json.dumps(hostile))
    out = _browser_run(f"""
view = json.load(open({str(tmp_path / 'view.json')!r})); hostile = json.load(open({str(tmp_path / 'hostile.json')!r}))
res = {{}}
with sync_playwright() as p:
    b = p.chromium.launch(executable_path={CHROME!r}, args=['--no-sandbox'])
    # 1) MCP Apps path: the page sits in a frame; the host replies to ui/initialize and pushes the tool result.
    pg = b.new_page(viewport={{'width': 520, 'height': 900}})
    errors = []; pg.on('pageerror', lambda e: errors.append(str(e)))
    host = '''<iframe id=f src="file://{page}" style="width:500px;height:880px;border:0"></iframe>
    <script>
      window.sent = []; const f = document.getElementById('f');
      addEventListener('message', e => {{ if (e.source !== f.contentWindow) return; sent.push(e.data);
        if (e.data.method === 'ui/initialize') f.contentWindow.postMessage({{jsonrpc:'2.0', id:e.data.id, result:{{protocolVersion:'x', hostContext:{{theme:'dark'}}}}}}, '*'); }});
      window.push = v => f.contentWindow.postMessage({{jsonrpc:'2.0', method:'ui/notifications/tool-result', params:{{content:[], structuredContent:v}}}}, '*');
    </script>'''
    open({str(tmp_path / 'host.html')!r}, 'w').write(host); pg.goto('file://{tmp_path}/host.html'); pg.wait_for_timeout(700)
    pg.evaluate('v => push(v)', view); pg.wait_for_timeout(500)
    fr = pg.frames[1]
    res['svgs'] = fr.locator('svg').count(); res['texts'] = fr.locator('svg text').count()
    res['tabs'] = fr.locator('.tab').all_inner_texts(); res['rows'] = fr.locator('tbody tr, table tr').count()
    res['theme'] = fr.evaluate('document.documentElement.getAttribute("data-theme")')
    res['sent'] = [m.get('method') for m in pg.evaluate('sent')]
    fr.locator('.tab').nth(1).click(); pg.wait_for_timeout(200)
    res['tab2_caption'] = fr.locator('figcaption').inner_text()
    pg.screenshot(path={str(shot)!r})
    # hostile payload: nothing runs, nothing dangerous survives
    pg.evaluate('v => push(v)', hostile); pg.wait_for_timeout(400)
    res['pwned'] = fr.evaluate('window.__pwned') or pg.evaluate('window.__pwned') or False
    res['bad_nodes'] = fr.locator('#app script, #app foreignObject, #app img, #app a').count()
    res['bad_attrs'] = fr.evaluate('document.querySelectorAll("svg [onclick], svg [onload], svg [href], svg [style]").length')
    res['caption_is_text'] = 'onerror' in fr.locator('figcaption').inner_text()
    # 2) ChatGPT path: window.openai.toolOutput
    pg2 = b.new_page(viewport={{'width': 520, 'height': 900}})
    pg2.add_init_script('window.openai = {{toolOutput: %s, theme: "light"}}' % json.dumps(view))
    pg2.goto('file://{page}'); pg2.wait_for_timeout(500)
    res['openai_svgs'] = pg2.locator('svg').count(); res['openai_tabs'] = pg2.locator('.tab').count()
    res['errors'] = errors
    b.close()
print(json.dumps(res))
""")
    assert out["svgs"] == 1 and out["texts"] >= 9, out
    assert out["tabs"] == ["D9", "D10"] and out["rows"] >= 10 and out["theme"] == "dark", out
    assert {"ui/initialize", "ui/notifications/initialized", "ui/notifications/size-changed"} <= set(out["sent"]), out
    assert "D10" in out["tab2_caption"] and "checks passed" in out["tab2_caption"], out
    assert not out["pwned"] and out["bad_nodes"] == 0 and out["bad_attrs"] == 0 and out["caption_is_text"], out
    assert out["openai_svgs"] == 1 and out["openai_tabs"] == 2 and not out["errors"], out
    assert os.path.getsize(shot) > 8000
