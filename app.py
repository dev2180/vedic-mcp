"""Gradio entrypoint: interactive chart UI + MCP server (free Hugging Face Space)."""
import os
import inspect
from datetime import datetime, timedelta

import gradio as gr

import api_tools
import chart

# ZeroGPU Spaces refuse to start unless a @spaces.GPU function is registered.
# This app is CPU-only, so this no-op is never called and uses no GPU quota.
try:
    import spaces

    @spaces.GPU
    def _zerogpu_placeholder() -> int:
        return 0
except ImportError:  # running locally or on CPU hardware
    pass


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
MODES = ["Transit -> Natal", "Natal -> Natal", "Both", "Off"]


def _choices(planet_names):
    ch = [("None", "")]
    ch += [(f"Natal {n}", f"N:{n}") for n in planet_names]
    ch += [(f"Transit {n}", f"T:{n}") for n in planet_names]
    ch += [(f"House {h}", f"H:{h}") for h in range(1, 13)]
    return ch


def render(natal_iso, lat, lon, when, mode, sel_raw):
    sel = (sel_raw or "").split("|")[0]
    try:
        b = chart.build(natal_iso, float(lat), float(lon), when)
    except Exception as exc:  # noqa: BLE001
        msg = f"<div style='padding:12px;border:1px solid #c55'>Chart unavailable: {exc}</div>"
        return msg, "_Check the birth date/time (needs a UTC offset) and place._", ""
    try:
        svg = chart.wheel_svg(b, mode, sel)
    except Exception as exc:  # noqa: BLE001
        svg = f"<div>Wheel drawing failed ({exc}). The tables below still work.</div>"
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

with gr.Blocks(title="Vedic MCP", **_BLOCKS_KW) as demo:
    with gr.Tabs():
        with gr.Tab("Chart"):
            gr.Markdown("## Vedic chart + transit wheel\nTap a planet or house on the wheel for details. "
                        "Inner ring = natal, outer ring = transits.")
            with gr.Row():
                natal = gr.Textbox(label="Birth (with UTC offset)", value="2004-03-22T20:50:00+05:30")
                lat = gr.Number(label="Latitude", value=28.9845)
                lon = gr.Number(label="Longitude", value=77.7064)
            when = gr.Textbox(label="Transit date (YYYY-MM-DD)", value="")
            with gr.Row(elem_id="steprow"):
                buttons = [(gr.Button(lbl, size="sm", min_width=48), d) for lbl, d in
                           [("-30d", -30), ("-7d", -7), ("-1d", -1), ("+1d", 1), ("+7d", 7), ("+30d", 30)]]
                today_btn = gr.Button("Today", size="sm", variant="primary", min_width=60)
            mode = gr.Radio(MODES, value="Transit -> Natal", label="Aspect lines")
            inspect = gr.Dropdown(_choices(chart.ORDER), value="", label="Inspect (or tap the wheel)")
            sel = gr.Textbox(elem_id="sel_box", label="sel", value="", container=False)
            wheel = gr.HTML()
            info = gr.Markdown()
            with gr.Accordion("Positions table (text fallback)", open=False):
                table = gr.Markdown()

            ins = [natal, lat, lon, when, mode, sel]
            outs = [wheel, info, table]
            for btn, days in buttons:
                btn.click(lambda w, d=days: shift(w, d), when, when, api_name=False).then(
                    render, ins, outs, api_name=False)
            today_btn.click(lambda: chart.today_str(), None, when, api_name=False).then(
                render, ins, outs, api_name=False)
            for comp in (natal, lat, lon, when):
                comp.submit(render, ins, outs, api_name=False)
            mode.change(render, ins, outs, api_name=False)
            sel.change(render, ins, outs, api_name=False)
            inspect.change(lambda v: v, inspect, sel, api_name=False)
            demo.load(lambda: chart.today_str(), None, when, api_name=False).then(
                render, ins, outs, api_name=False)

        with gr.Tab("API tools"):
            api_tools.build()

        with gr.Tab("Account"):
            try:
                import account
                account.ui()
            except Exception as exc:  # noqa: BLE001 - the account tab must never break the app
                gr.Markdown(f"Account features unavailable: {exc}")


if __name__ == "__main__":
    _kw = {"css": CSS, "head": HEAD} if _LAUNCH_TAKES_CSS else {}
    # Spaces default to SSR, where a Node front-end answers unknown paths (/auth/...) before Python sees them.
    if _LAUNCH_HAS_SSR:
        _kw["ssr_mode"] = False
    if os.path.exists("icon.png"):
        _kw["favicon_path"] = "icon.png"
    demo.launch(mcp_server=True, prevent_thread_lock=True, **_kw)
    try:  # sign-in pages; if this fails the rest of the app keeps running
        import account
        account.attach(demo.app)
    except Exception as exc:  # noqa: BLE001
        print(f"account routes not attached: {exc}")
    try:  # connector sign-in (OAuth) and the /mcp gate; the public /gradio_api/mcp/ stays untouched
        import oauth
        oauth.attach(demo.app)
    except Exception as exc:  # noqa: BLE001
        print(f"oauth routes not attached: {exc}")
    try:
        import anim
        anim.attach(demo.app)
    except Exception as exc:  # noqa: BLE001
        print(f"animation routes not attached: {exc}")
    demo.block_thread()
