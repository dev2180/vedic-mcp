"""Transit card: play/pause sits above the chart, and the day buttons move exactly one day."""
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_cards import BIRTH, CHROME, ROOT, _py_with_playwright, needs_browser  # noqa: E402
from vedic_mcp import api_tools, widget  # noqa: E402


@needs_browser
def test_controls_on_top_and_day_buttons(tmp_path):
    out = json.loads(api_tools.show_transits(**BIRTH, start_date="2026-12-10", end_date="2027-02-10"))["data"]
    (tmp_path / "card.html").write_text(widget.page_html(widget.CARDS["show_transits"][0]), encoding="utf-8")
    (tmp_path / "msg.json").write_text(json.dumps({"structuredContent": out["view"], "_meta": {widget.HEAVY: out["heavy"]}}))
    code = f"""
import json
from playwright.sync_api import sync_playwright
msg = json.load(open({str(tmp_path / 'msg.json')!r}))
open({str(tmp_path / 'host.html')!r}, 'w').write('''<body style="margin:0"><iframe id=f src="file://{tmp_path}/card.html" style="width:360px;height:1500px;border:0"></iframe><script>
const f=document.getElementById('f');addEventListener('message',e=>{{if(e.source!==f.contentWindow)return;
if(e.data.method==='ui/initialize')f.contentWindow.postMessage({{jsonrpc:'2.0',id:e.data.id,result:{{protocolVersion:'x',hostContext:{{theme:'dark'}}}}}},'*');}});
window.push=m=>f.contentWindow.postMessage({{jsonrpc:'2.0',method:'ui/notifications/tool-result',params:m}},'*');</script>''')
r = {{}}
with sync_playwright() as p:
    b = p.chromium.launch(executable_path={CHROME!r}, args=['--no-sandbox'])
    pg = b.new_page(viewport={{'width': 380, 'height': 1500}}); errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto('file://{tmp_path}/host.html'); pg.wait_for_timeout(500)
    pg.evaluate('m => push(m)', msg); pg.wait_for_timeout(1200)
    fr = pg.frames[1]
    top = lambda sel: fr.evaluate('s => document.querySelector(s).getBoundingClientRect().top', sel)
    r['play_top'], r['svg_top'], r['dm_top'], r['dp_top'] = top('#play'), top('#ch'), top('#dm'), top('#dp')
    r['dm_h'] = fr.evaluate('document.querySelector("#dm").getBoundingClientRect().height')
    fr.evaluate('document.querySelector("#play").click()')      # pause
    pg.wait_for_timeout(300)
    r['label_pause'] = fr.evaluate('document.querySelector("#play").textContent')
    fr.evaluate('document.querySelector("#rst").click(); document.querySelector("#play").click()')
    pg.wait_for_timeout(200)
    day = lambda: fr.evaluate('[document.querySelector("#date").textContent, document.querySelector("#dn").textContent]')
    fr.evaluate('document.querySelector("#dp").click()'); pg.wait_for_timeout(250); r['d1'] = day()
    fr.evaluate('document.querySelector("#dp").click()'); pg.wait_for_timeout(250); r['d2'] = day()
    fr.evaluate('document.querySelector("#dm").click()'); pg.wait_for_timeout(250); r['d3'] = day()
    for _ in range(5): fr.evaluate('document.querySelector("#dm").click()')
    pg.wait_for_timeout(250); r['at_start'] = day(); r['dm_disabled'] = fr.evaluate('document.querySelector("#dm").disabled')
    fr.evaluate('dispatchEvent(new KeyboardEvent("keydown",{{key:"ArrowRight"}}))'); pg.wait_for_timeout(250); r['arrow'] = day()
    r['overflow'] = fr.evaluate('document.documentElement.scrollWidth - window.innerWidth'); r['errors'] = errs
    pg.screenshot(path={os.path.join(ROOT, 'tests', '_shots', 'transit_controls.png')!r}, full_page=True); b.close()
print(json.dumps(r))
"""
    res = subprocess.run([_py_with_playwright(), "-c", code], capture_output=True, text=True, timeout=120)
    assert res.returncode == 0, res.stderr[-800:]
    r = json.loads(res.stdout.strip().splitlines()[-1])
    assert r["play_top"] < r["svg_top"] and r["dm_top"] < r["svg_top"] and r["dp_top"] < r["svg_top"], r   # all controls above the chart
    assert r["dm_h"] >= 44 and r["label_pause"] == "Play", r
    assert r["d1"][1] == "day 2 of 63" and r["d2"][1] == "day 3 of 63" and r["d3"][1] == "day 2 of 63", r      # exactly one day each
    assert r["at_start"][1] == "day 1 of 63" and r["dm_disabled"] is True and r["arrow"][1] == "day 2 of 63", r
    assert r["overflow"] <= 1 and not r["errors"], r
