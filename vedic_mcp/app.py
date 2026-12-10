"""Gradio entrypoint: interactive chart UI + MCP server (free Hugging Face Space)."""
import os
import inspect
from datetime import datetime, timedelta

import gradio as gr

from vedic_mcp import api_tools
from vedic_mcp import chart

# ------------------------------------------------------------- chart UI
HEAD = """
<script>
window.vsel = function (key) {
  var el = document.querySelector('#sel_box textarea, #sel_box input');
  if (!el) return;
  el.value = key + '|' + Date.now();
  el.dispatchEvent(new Event('input', {bubbles: true}));
};
</script>
"""
CSS = "#sel_box{position:absolute;left:-9999px;height:1px;overflow:hidden} #steprow{flex-wrap:nowrap !important;gap:4px} #steprow button{padding:4px 2px !important;font-size:12px !important;min-width:0 !important} #steprow>*{min-width:0 !important}"
MODES = ["Off", "Transit -> Natal", "Natal -> Natal", "Both"]


def _choices(planet_names):
    ch = [("None", "")]
    ch += [(f"Natal {n}", f"N:{n}") for n in planet_names]
    ch += [(f"Transit {n}", f"T:{n}") for n in planet_names]
    ch += [(f"House {h}", f"H:{h}") for h in range(1, 13)]
    return ch


VARGAS = ["D1", "D2", "D3", "D4", "D5", "D6", "D7", "D8", "D9", "D10", "D12", "D16", "D20", "D24", "D27", "D30", "D40", "D45", "D60"]
LAYER_CHOICES = ["Natal", "Transit", "Retrograde", "Degrees", "Nakshatra"]
STYLE_CHOICES = ["North (diamond)", "South (grid)", "Wheel"]
REF_CHOICES = ["Lagna", "Moon (Chandra lagna)", "Sun (Surya lagna)"]


def render(natal_iso, lat, lon, when, mode, sel_raw, style, varga, ref, layers):
    sel = (sel_raw or "").split("|")[0]
    try:
        b = chart.build(natal_iso, float(lat), float(lon), when)
    except Exception as exc:  # noqa: BLE001
        msg = f"<div style='padding:12px;border:1px solid #c55'>Chart unavailable: {exc}</div>"
        return msg, "_Check the birth date/time (needs a UTC offset) and place._", ""
    try:
        from vedic_mcp import chartkit
        from vedic_mcp import engine
        want = {"Natal": "natal", "Transit": "transit", "Retrograde": "retro", "Degrees": "degrees", "Nakshatra": "nakshatra"}
        lay = [want[x] for x in (layers or []) if x in want]
        sets = {"Transit -> Natal": ("transit",), "Natal -> Natal": ("natal",), "Both": ("natal", "transit")}.get(mode)
        if sets:
            lay.append("lines")
        st = {"North (diamond)": "north", "South (grid)": "south", "Wheel": "wheel"}.get(style, "north")
        rf = {"Lagna": "lagna", "Moon (Chandra lagna)": "moon", "Sun (Surya lagna)": "sun"}.get(ref, "lagna")
        nat = engine.natal(natal_iso, float(lat), float(lon))
        r = chartkit.render(nat, natal_iso, st, varga or "D1", rf, when, ",".join(lay), "", sets or ("natal", "transit"))
        svg = "<div style='max-width:560px;margin:auto'>" + r["charts"][0]["svg"] + "</div>"
    except Exception as exc:  # noqa: BLE001
        svg = f"<div>Chart drawing failed ({exc}). The tables below still work.</div>"
    return svg, chart.info_markdown(b, sel), chart.positions_markdown(b)


def shift(when, days):
    try:
        d = datetime.strptime((when or chart.today_str())[:10], "%Y-%m-%d")
    except ValueError:
        d = datetime.strptime(chart.today_str(), "%Y-%m-%d")
    return (d + timedelta(days=days)).strftime("%Y-%m-%d")


_LAUNCH_TAKES_CSS = "css" in inspect.signature(gr.Blocks.launch).parameters  # Gradio >= 6
_LAUNCH_HAS_SSR = "ssr_mode" in inspect.signature(gr.Blocks.launch).parameters
_BLOCKS_KW = {} if _LAUNCH_TAKES_CSS else {"head": HEAD, "css": CSS}
if "delete_cache" in inspect.signature(gr.Blocks.__init__).parameters:
    # Chart pictures made for MCP clients are temporary files; remove them every 10 minutes once they are 10 minutes old.
    _BLOCKS_KW["delete_cache"] = (600, 600)

with gr.Blocks(title="Vedic MCP", **_BLOCKS_KW) as demo:
    with gr.Tabs():
        with gr.Tab("Chart"):
            gr.Markdown("## Vedic chart\nDiamond by default; switch style, divisional chart and layers below. "
                        "Natal planets are plain text, transit planets are bold.")
            with gr.Row():
                natal = gr.Textbox(label="Birth (with UTC offset)", value="2000-01-01T06:30:00+05:30")
                lat = gr.Number(label="Latitude", value=28.6139)
                lon = gr.Number(label="Longitude", value=77.2090)
            when = gr.Textbox(label="Transit date (YYYY-MM-DD)", value="")
            with gr.Row(elem_id="steprow"):
                buttons = [(gr.Button(lbl, size="sm", min_width=48), d) for lbl, d in
                           [("-30d", -30), ("-7d", -7), ("-1d", -1), ("+1d", 1), ("+7d", 7), ("+30d", 30)]]
                today_btn = gr.Button("Today", size="sm", variant="primary", min_width=60)
            with gr.Row():
                style = gr.Radio(STYLE_CHOICES, value=STYLE_CHOICES[0], label="Style")
                varga = gr.Dropdown(VARGAS, value="D1", label="Divisional chart", filterable=False)
                ref = gr.Dropdown(REF_CHOICES, value=REF_CHOICES[0], label="Reference", filterable=False)
            layers = gr.CheckboxGroup(LAYER_CHOICES, value=["Natal", "Transit", "Retrograde"], label="Show")
            mode = gr.Radio(MODES, value="Off", label="Aspect lines (off keeps the chart readable)")
            inspect = gr.Dropdown(_choices(chart.ORDER), value="", label="Inspect a planet or house")
            sel = gr.Textbox(elem_id="sel_box", label="sel", value="", container=False)
            wheel = gr.HTML()
            info = gr.Markdown()
            with gr.Accordion("Positions table (text fallback)", open=False):
                table = gr.Markdown()

            ins = [natal, lat, lon, when, mode, sel, style, varga, ref, layers]
            outs = [wheel, info, table]
            for btn, days in buttons:
                btn.click(lambda w, d=days: shift(w, d), when, when, api_name=False).then(
                    render, ins, outs, api_name=False)
            today_btn.click(lambda: chart.today_str(), None, when, api_name=False).then(
                render, ins, outs, api_name=False)
            for comp in (natal, lat, lon, when):
                comp.submit(render, ins, outs, api_name=False)
            for comp in (mode, style, varga, ref, layers):
                comp.change(render, ins, outs, api_name=False)
            sel.change(render, ins, outs, api_name=False)
            inspect.change(lambda v: v, inspect, sel, api_name=False)
            demo.load(lambda: chart.today_str(), None, when, api_name=False).then(
                render, ins, outs, api_name=False)

        with gr.Tab("API tools"):
            api_tools.build()

        with gr.Tab("Account"):
            try:
                from vedic_mcp import account
                account.ui()
            except Exception as exc:  # noqa: BLE001 - the account tab must never break the app
                gr.Markdown(f"Account features unavailable: {exc}")


def _asset(name: str) -> str | None:
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), name)
    return path if os.path.exists(path) else None


def main(local: bool = False, host: str | None = None, port: int | None = None) -> None:
    """Start the server. local=True is the pip-installed mode: no sign-in, no database, links point at this machine."""
    _kw = {"css": CSS, "head": HEAD} if _LAUNCH_TAKES_CSS else {}
    # Spaces default to SSR, where a Node front-end answers unknown paths (/auth/...) before Python sees them.
    if _LAUNCH_HAS_SSR:
        _kw["ssr_mode"] = False
    if _asset("icon.png"):
        _kw["favicon_path"] = _asset("icon.png")
    if host:
        _kw["server_name"] = host
    if port:
        _kw["server_port"] = port
    try:  # titles + read-only/destructive hints on every tool (Gradio cannot set them itself)
        from vedic_mcp import toolmeta
        if not toolmeta.install():
            print("tool annotations not installed: unsupported Gradio")
    except Exception as exc:  # noqa: BLE001
        print(f"tool annotations not installed: {exc}")
    demo.launch(mcp_server=True, prevent_thread_lock=True, **_kw)
    if not local:
        try:  # sign-in pages; if this fails the rest of the app keeps running
            from vedic_mcp import account
            account.attach(demo.app)
        except Exception as exc:  # noqa: BLE001
            print(f"account routes not attached: {exc}")
        try:  # connector sign-in (OAuth) and the /mcp gate; the public /gradio_api/mcp/ stays untouched
            from vedic_mcp import oauth
            oauth.attach(demo.app)
        except Exception as exc:  # noqa: BLE001
            print(f"oauth routes not attached: {exc}")
    try:
        from vedic_mcp import anim
        anim.attach(demo.app)
    except Exception as exc:  # noqa: BLE001
        print(f"animation routes not attached: {exc}")
    demo.block_thread()


if __name__ == "__main__":
    main()
