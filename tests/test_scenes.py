"""Scene scripts: expansion into frames, highlights, themes, limits, hostile input, and the card playing in a browser."""
import json
import os
import re
import subprocess
import sys

import pytest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vedic_mcp import api_tools, engine, scenes, widget  # noqa: E402
from test_cards import BIRTH, CHROME, _py_with_playwright, needs_browser  # noqa: E402

ISO = BIRTH["natal_datetime_iso"]
CHART = engine.natal(ISO, BIRTH["natal_latitude"], BIRTH["natal_longitude"])


def build(script, **kw):
    return scenes.build(CHART, ISO, json.dumps(script), **kw)


def test_step_kinds_make_the_expected_number_of_frames():
    assert len(build([{"do": "chart"}])) == 1
    assert len(build([{"do": "rotate", "refs": ["moon", "house:7", "bhavat:7", "Jupiter"]}])) == 4
    assert len(build([{"do": "compare", "charts": "D1,D9,D10"}])) == 3
    assert len(build([{"do": "sweep", "from": "2027-01-01", "to": "2027-12-31", "frames": 5}])) == 5
    assert len(build([{"do": "dasha", "level": "antar", "frames": 4}])) == 4
    assert len(build([{"do": "reveal"}])) == 2 and len(build([{"do": "reveal", "lines": "transit"}])) == 3
    f = build([{"do": "chart", "caption": "x"}, {"do": "pause", "seconds": 5, "caption": "hold"}])
    assert f[1]["svg"] == f[0]["svg"] and f[1]["seconds"] == 5 and f[1]["transition"] == "none"


def test_rotation_frames_are_really_rotated():
    f = build([{"do": "rotate", "refs": ["lagna", "house:7"]}, {"do": "chart", "highlight": ["house:7"]}])
    assert f[0]["svg"] != f[1]["svg"]
    assert "Leo" in f[0]["label"] or "lagna" in f[0]["label"].lower()


def test_highlight_and_zoom():
    f = build([{"do": "chart", "highlight": ["Jupiter", "house:7", "sign:Leo"], "zoom": ["house:10"]}])[0]
    assert f["svg"].count("class='hl'") == 3
    x, y, w, h = f["zoom"]
    assert w < 412 and h < 450 and -6 <= x and x + w <= 406 and -44 <= y and y + h <= 406
    assert build([{"do": "chart", "highlight": ["transit:Saturn"], "layers": "natal"}])[0]["svg"].count("class='hl'") == 0   # not drawn: nothing to mark


@pytest.mark.parametrize("theme", sorted(scenes.THEMES))
def test_themes_recolour_the_drawing(theme):
    svg = build([{"do": "chart"}], theme=theme)[0]["svg"]
    assert scenes.THEMES[theme]["bg"] in svg
    if theme != "midnight":
        assert "#0b1030" not in svg


def test_planet_colour_override():
    svg = build([{"do": "chart"}], colors={"Saturn": "#123456"})[0]["svg"]
    assert "#123456" in svg and "#8da2ff" not in svg


@pytest.mark.parametrize("bad", [
    "not json", "[]", "{}", '[{"do":"explode"}]', '[{"do":"chart","transition":"spin"}]', '[{"do":"chart","highlight":["Pluto"]}]',
    '[{"do":"chart","highlight":["house:99"]}]', '[{"do":"sweep","from":"2027-05-01","to":"2027-01-01"}]',
    '[{"do":"pause"}]', '[{"do":"chart","charts":"D1,D9"}]', '[{"do":"rotate","refs":["house:13"]}]',
    '[{"do":"dasha","level":"pratyantar"}]', "[1,2]", json.dumps([{"do": "chart"}] * 25),
    json.dumps([{"do": "compare", "charts": "D1,D9,D10,D7,D12"}] * 5)])
def test_bad_scripts_fail_cleanly(bad):
    with pytest.raises(ValueError):
        scenes.build(CHART, ISO, bad)


def test_bad_options():
    for kw in ({"theme": "pink"}, {"style": "round"}, {"colors": {"Pluto": "#111111"}}, {"colors": {"Sun": "red"}}, {"colors": "{"}):
        with pytest.raises(ValueError):
            build([{"do": "chart"}], **kw)
    with pytest.raises(ValueError):
        scenes.build(CHART, ISO, "x" * (scenes.MAX_SCRIPT + 1))


def test_hostile_caption_stays_text_and_tool_reports_failures():
    f = build([{"do": "chart", "caption": "<script>alert(1)</script>" + "a" * 500}])[0]
    assert len(f["caption"]) <= 220      # the page puts captions in with textContent; length is bounded here
    out = json.loads(api_tools.show_scene(**BIRTH, script="nope"))
    assert out["status"] == "failed" and "JSON" in out["error"]
    out = json.loads(api_tools.show_scene(**BIRTH, script='[{"do":"chart"}]', speed="fast"))
    assert out["status"] == "failed"


def test_model_text_stays_small_and_the_bulk_is_page_only():
    d = json.loads(api_tools.show_scene(**BIRTH, script=json.dumps([{"do": "rotate", "refs": ["moon", "sun", "house:4"]}])))["data"]
    assert "<svg" not in d["summary"] and "<svg" not in json.dumps(d["view"]) and len(d["heavy"]["svgs"]) == 3
    assert len(json.dumps(d["view"])) < 3000


@needs_browser
def test_card_plays_steps_and_survives_hostile_svg(tmp_path):
    d = json.loads(api_tools.show_scene(**BIRTH, script=json.dumps([
        {"do": "chart", "seconds": 0.7, "caption": "one", "highlight": ["Jupiter"], "zoom": ["Jupiter"]},
        {"do": "rotate", "refs": ["house:7"], "seconds": 0.7, "transition": "flip"},
        {"do": "compare", "charts": "D9", "seconds": 0.7, "transition": "slide"}])))["data"]
    svgs = list(d["heavy"]["svgs"])
    svgs[1] = svgs[1].replace("</svg>", "<script>window.pwned=1</script><image href='x' onerror='window.pwned=2'/></svg>")
    (tmp_path / "card.html").write_text(widget.page_html(widget.CARDS["show_scene"][0]), encoding="utf-8")
    (tmp_path / "msg.json").write_text(json.dumps({"structuredContent": d["view"], "_meta": {widget.HEAVY: {"svgs": svgs}}}))
    code = f"""
import json
from playwright.sync_api import sync_playwright
msg = json.load(open({str(tmp_path / 'msg.json')!r}))
open({str(tmp_path / 'host.html')!r}, 'w').write('''<body style="margin:0"><iframe id=f src="file://{tmp_path}/card.html" style="width:360px;height:900px;border:0"></iframe><script>
const f=document.getElementById('f');addEventListener('message',e=>{{if(e.source!==f.contentWindow)return;
if(e.data.method==='ui/initialize')f.contentWindow.postMessage({{jsonrpc:'2.0',id:e.data.id,result:{{protocolVersion:'x',hostContext:{{theme:'light'}}}}}},'*');}});
window.push=m=>f.contentWindow.postMessage({{jsonrpc:'2.0',method:'ui/notifications/tool-result',params:m}},'*');</script>''')
res = {{}}
with sync_playwright() as p:
    b = p.chromium.launch(executable_path={CHROME!r}, args=['--no-sandbox'])
    pg = b.new_page(viewport={{'width': 380, 'height': 920}}); errors = []; pg.on('pageerror', lambda e: errors.append(str(e)))
    pg.goto('file://{tmp_path}/host.html'); pg.wait_for_timeout(500)
    pg.evaluate('m => push(m)', msg); pg.wait_for_timeout(400)
    fr = pg.frames[1]
    res['first'] = fr.evaluate('document.querySelector(".count").textContent')
    res['zoomed_vb_start'] = fr.evaluate('document.querySelector(".layer:last-child svg").getAttribute("viewBox")')
    pg.wait_for_timeout(2600)
    res['after_play'] = fr.evaluate('document.querySelector(".count").textContent')
    res['pwned'] = fr.evaluate('window.pwned === undefined')
    res['scripts_in_svg'] = fr.evaluate('document.querySelectorAll(".stage script, .stage image").length')
    fr.evaluate('document.querySelector(".ctl .main").click()')   # pause/replay toggle
    fr.evaluate('(()=>{{const s=document.querySelector(".scrub");s.value=0;s.dispatchEvent(new Event("input"))}})()')
    pg.wait_for_timeout(300)
    res['scrubbed'] = fr.evaluate('document.querySelector(".count").textContent')
    res['caption'] = fr.evaluate('document.querySelector(".cap").textContent')
    res['overflow'] = fr.evaluate('document.documentElement.scrollWidth - window.innerWidth')
    res['btn_h'] = fr.evaluate('Math.min(...Array.from(document.querySelectorAll(".ctl button")).map(b=>b.getBoundingClientRect().height))')
    res['errors'] = errors
    shot = {os.path.join(ROOT, 'tests', '_shots', 'show_scene_play.png')!r}
    pg.screenshot(path=shot, full_page=True); b.close()
print(json.dumps(res))
"""
    r = subprocess.run([_py_with_playwright(), "-c", code], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr[-800:]
    out = json.loads(r.stdout.strip().splitlines()[-1])
    assert out["first"] == "1 / 3" and out["after_play"] == "3 / 3", out          # it advanced on its own
    assert out["pwned"] and out["scripts_in_svg"] == 0 and not out["errors"], out
    assert out["scrubbed"] == "1 / 3" and out["caption"] == "one", out
    assert out["overflow"] <= 1 and out["btn_h"] >= 44, out
