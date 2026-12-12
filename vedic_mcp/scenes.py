"""scenes.py - a scripted chart show: the AI writes a short list of steps, the server draws every frame, the card plays them.

Why: the AI should direct the rendering (what to show, in which order, what to highlight, how to move between views) without
drawing anything itself. Every frame is a chart the server already drew and checked (chartkit.render); this module only
expands steps into frames, adds highlights, applies a colour theme and sets how each frame is introduced.

Steps (a JSON list; each is an object with "do" and optional fields):
  chart    one chart:                charts, reference, layers, planets, when, lines
  rotate   same chart from each of:  refs ["lagna","moon","house:7","bhavat:7","Jupiter"]        -> one frame per ref
  compare  same view in each chart:  charts ["D1","D9","D10"]                                    -> one frame per chart
  sweep    planets moving:           from, to (dates), frames 2-12                               -> one frame per date
  dasha    periods one by one:       level "maha" or "antar", frames 2-12 (chart shows the sky at each period's start)
  reveal   build up the picture:     natal first, then transits, then aspect lines              -> 2-3 frames
  pause    hold the previous frame:  caption, seconds
Fields on any step: caption (text), seconds (0.6-20), transition (fade|slide|flip|zoom|none), highlight (list of
"Jupiter", "transit:Saturn", "house:7", "sign:Leo"), zoom (same tokens as highlight; the first one is zoomed to),
style (north|south|wheel).
"""
from __future__ import annotations

import datetime as _dt
import json
import re

from vedic_mcp import chartkit, layouts, transits

MAX_FRAMES = 24
MAX_SCRIPT = 12_000
TRANSITIONS = ("fade", "slide", "flip", "zoom", "none")
THEMES = {
    # name: (page background, accent, text, muted, cell tint list)
    "midnight": {"bg": "#0b1030", "gold": "#e8c872", "ink": "#e9ecff", "muted": "#8d94bf", "cell": "255,255,255"},
    "parchment": {"bg": "#f6ecd2", "gold": "#8a5a00", "ink": "#2b2113", "muted": "#7a6a4a", "cell": "60,40,0"},
    "mono": {"bg": "#ffffff", "gold": "#111111", "ink": "#111111", "muted": "#555555", "cell": "0,0,0"},
    "neon": {"bg": "#05060f", "gold": "#00e5ff", "ink": "#f4f6ff", "muted": "#7a86c8", "cell": "255,255,255"},
}
_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


# ---------------------------------------------------------------------------------------------- input
def parse_script(script) -> list[dict]:
    if isinstance(script, str):
        if len(script) > MAX_SCRIPT:
            raise ValueError(f"script is too long (limit {MAX_SCRIPT} characters)")
        try:
            script = json.loads(script)
        except ValueError as exc:
            raise ValueError(f"script must be JSON: a list of steps like [{{\"do\":\"chart\"}}] ({exc})") from exc
    if isinstance(script, dict):
        script = script.get("steps", [])
    if not isinstance(script, list) or not script:
        raise ValueError('script must be a non-empty list of steps, e.g. [{"do":"chart"},{"do":"rotate","refs":["house:7"]}]')
    if len(script) > 20:
        raise ValueError("at most 20 steps")
    if not all(isinstance(s, dict) for s in script):
        raise ValueError("every step must be an object with a \"do\" field")
    return script


def parse_colors(colors) -> dict:
    if not colors:
        return {}
    if isinstance(colors, str):
        try:
            colors = json.loads(colors)
        except ValueError as exc:
            raise ValueError('colors must be JSON like {"Saturn":"#8da2ff"}') from exc
    out = {}
    for k, v in (colors or {}).items():
        if k not in chartkit.COLORS:
            raise ValueError(f"colors: unknown planet '{k}'")
        if not isinstance(v, str) or not _HEX.match(v):
            raise ValueError(f"colors: {k} must be a #rrggbb colour")
        out[k] = v
    return out


def _text(x, limit=220) -> str:
    return " ".join(str(x or "").split())[:limit]


def _seconds(x, default=3.0) -> float:
    try:
        v = float(x if x not in (None, "") else default)
    except (TypeError, ValueError) as exc:
        raise ValueError("seconds must be a number") from exc
    return round(min(20.0, max(0.6, v)), 2)


def _tokens(x) -> list[str]:
    if x in (None, "", []):
        return []
    if isinstance(x, str):
        x = [t for t in re.split(r"[,\s]+", x) if t]
    if not isinstance(x, list) or len(x) > 12:
        raise ValueError("highlight and zoom take a short list such as [\"Jupiter\",\"house:7\"]")
    return [str(t).strip() for t in x]


# ---------------------------------------------------------------------------------------------- drawing helpers
def _theme_svg(svg: str, theme: str, colors: dict) -> str:
    t = THEMES[theme]
    for p, new in colors.items():
        svg = svg.replace(chartkit.COLORS[p], new)
    d = THEMES["midnight"]
    if theme != "midnight":
        svg = svg.replace(d["bg"], t["bg"]).replace(d["gold"], t["gold"]).replace(d["ink"], t["ink"]).replace(d["muted"], t["muted"])
        g = d["gold"]
        r, gg, b = int(g[1:3], 16), int(g[3:5], 16), int(g[5:7], 16)
        h = t["gold"]
        r2, g2, b2 = int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16)
        svg = svg.replace(f"rgba({r},{gg},{b}", f"rgba({r2},{g2},{b2}")
        svg = svg.replace("rgba(255,255,255,", f"rgba({t['cell']},")
    return svg


def _cell_for(token: str, c: dict, style: str):
    """Cell key for a highlight token in one drawn chart, or None."""
    base = c["reference_sign_index"]
    k, _, v = token.partition(":")
    if token in chartkit.ORDER or k.lower() == "natal":
        who, name = "natal", (v or token)
    elif k.lower() == "transit":
        who, name = "transit", v
    elif k.lower() == "house" and v.isdigit() and 1 <= int(v) <= 12:
        return layouts.cell_key(style, base, (base + int(v) - 1) % 12)
    elif k.lower() == "sign":
        names = [s.lower() for s in layouts.SIGNS]
        if v.lower() not in names:
            raise ValueError(f"highlight: unknown sign '{v}'")
        return layouts.cell_key(style, base, names.index(v.lower()))
    else:
        raise ValueError(f"highlight: '{token}' is not a planet, transit:<planet>, house:N or sign:<name>")
    name = next((p for p in chartkit.ORDER if p.lower() == name.lower()), None)
    if not name:
        raise ValueError(f"highlight: unknown planet in '{token}'")
    for r in c["placements"]:
        if r["planet"] == name and r["set"] == who:
            return layouts.cell_key(style, base, r["sign_index"])
    return None   # not drawn in this frame (layer off): nothing to mark


def _decorate(svg: str, c: dict, style: str, highlight: list, zoom: list, theme: str):
    g = layouts.geometry(style)["cells"]
    accent = THEMES[theme]["gold"]
    marks = []
    for tok in highlight:
        key = _cell_for(tok, c, style)
        if key in g:
            marks.append(f"<path class='hl' d='{g[key]['d']}' fill='{accent}' fill-opacity='.2' stroke='{accent}' "
                         f"stroke-width='3.2' stroke-linejoin='round'/>")
    if marks:
        svg = svg[:svg.rindex("</svg>")] + "".join(marks) + "</svg>"
    box = None
    if zoom:
        key = _cell_for(zoom[0], c, style)
        if key in g:
            x, y = g[key]["text_at"]
            w, h = 190, 200
            box = [round(min(max(x - w / 2, -6), 406 - w)), round(min(max(y - h / 2, -44), 406 - h)), w, h]
    return svg, box


# ---------------------------------------------------------------------------------------------- expansion
class _Ctx:
    def __init__(self, chart, iso, style, theme, colors):
        self.chart, self.iso, self.style, self.theme, self.colors = chart, iso, style, theme, colors
        self.frames: list[dict] = []


def _draw(ctx: _Ctx, step: dict, *, charts="D1", reference="lagna", layers=None, when="", style=None, caption="", label=""):
    style = style or step.get("style") or ctx.style
    lay = layers if layers is not None else step.get("layers") or "natal,transit,retro"
    lay = ",".join(lay) if isinstance(lay, list) else str(lay)
    sets = ("natal", "transit")
    lines = step.get("lines")
    if lines:
        if lines not in ("natal", "transit", "both"):
            raise ValueError('lines must be "natal", "transit" or "both"')
        lay += ",lines"
        sets = {"natal": ("natal",), "transit": ("transit",), "both": ("natal", "transit")}[lines]
    r = chartkit.render(ctx.chart, ctx.iso, style, charts, reference, when, lay, step.get("planets", "") or "", sets)
    c = r["charts"][0]
    svg, box = _decorate(c["svg"], c, style, _tokens(step.get("highlight")), _tokens(step.get("zoom")), ctx.theme)
    tr = step.get("transition", "fade")
    if tr not in TRANSITIONS:
        raise ValueError(f"transition must be one of {', '.join(TRANSITIONS)}")
    ctx.frames.append({"svg": _theme_svg(svg, ctx.theme, ctx.colors), "caption": _text(caption or step.get("caption")),
                       "label": _text(label or f"{c['chart']} · house 1 = {c['reference_sign']}", 80),
                       "seconds": _seconds(step.get("seconds")), "transition": tr, "zoom": box,
                       "chart": c["chart"], "reference": r["reference"], "style": style, "when": r.get("transit_moment")})


def _n(step, default, lo, hi):
    try:
        v = int(step.get("frames", default))
    except (TypeError, ValueError) as exc:
        raise ValueError("frames must be a whole number") from exc
    return min(hi, max(lo, v))


def _expand(ctx: _Ctx, step: dict, i: int) -> None:
    do = str(step.get("do", "")).lower()
    charts = str(step.get("charts") or step.get("chart") or "D1").replace(" ", "")
    ref = step.get("reference", "lagna")
    when = str(step.get("when", "") or "")
    if do == "chart":
        if "," in charts:
            raise ValueError("chart takes one chart; use compare for several")
        _draw(ctx, step, charts=charts, reference=ref, when=when)
    elif do == "rotate":
        refs = step.get("refs") or ["lagna", "moon", "sun"]
        if isinstance(refs, str):
            refs = [x for x in re.split(r"[,\s]+", refs) if x]
        if not isinstance(refs, list) or not 1 <= len(refs) <= 12:
            raise ValueError("rotate needs refs: 1 to 12 of lagna, moon, sun, a planet, house:N, bhavat:N")
        for r in refs:
            canon, kind, n = chartkit.parse_reference(str(r))
            names = {"lagna": "Lagna", "moon": "Chandra lagna", "sun": "Surya lagna"}
            what = names.get(canon) or (f"{canon} as lagna" if kind == "planet" else
                                        f"house {n} as lagna" if kind == "house" else
                                        f"bhavat bhavam of house {n} (house {(2 * n - 2) % 12 + 1})")
            _draw(ctx, step, charts=charts, reference=canon, when=when, caption=step.get("caption") or what, label=what)
    elif do == "compare":
        lst = [c for c in charts.split(",") if c]
        if not 1 <= len(lst) <= 12:
            raise ValueError("compare needs 1 to 12 charts such as \"D1,D9,D10\"")
        for c in lst:
            _draw(ctx, step, charts=c, reference=ref, when=when)
    elif do == "sweep":
        tz = transits.birth_tz(ctx.iso)
        a, b = transits.when_dt(str(step.get("from", "") or ""), tz), transits.when_dt(str(step.get("to", "") or ""), tz)
        if b <= a:
            raise ValueError("sweep needs from earlier than to")
        n = _n(step, 6, 2, 12)
        for k in range(n):
            t = a + (b - a) * k / (n - 1)
            _draw(ctx, step, charts=charts, reference=ref, when=transits.iso(t),
                  caption=step.get("caption") or f"Sky on {transits.iso(t)[:10]}", label=f"{transits.iso(t)[:10]} transits")
    elif do == "dasha":
        lvl = str(step.get("level", "antar")).lower()
        rows = _dasha_rows(ctx, lvl)
        n = _n(step, 6, 2, 12)
        for r in rows[:n]:
            _draw(ctx, step, charts=charts, reference=ref, when=r["start"],
                  caption=step.get("caption") or f"{r['path']}: {r['start_date']} to {r['end_date']}",
                  label=f"{r['path']} dasha")
    elif do == "reveal":
        stages = [("natal,retro", "Birth chart"), ("natal,transit,retro", "Add today's sky"), ("natal,transit,retro,lines", "Add aspect lines")]
        for lay, cap in stages[: 2 if step.get("lines") is None and not step.get("aspects") else 3]:
            s = dict(step)
            if "lines" in lay:
                s["lines"] = step.get("lines") or "transit"
                lay = lay.replace(",lines", "")
            _draw(ctx, s, charts=charts, reference=ref, when=when, layers=lay, caption=step.get("caption") or cap, label=cap)
    elif do == "pause":
        if not ctx.frames:
            raise ValueError("pause needs a frame before it")
        f = dict(ctx.frames[-1])
        f.update({"caption": _text(step.get("caption")) or f["caption"], "seconds": _seconds(step.get("seconds")), "transition": "none"})
        ctx.frames.append(f)
    else:
        raise ValueError(f"step {i + 1}: do must be chart, rotate, compare, sweep, dasha, reveal or pause (got '{do}')")


def _dasha_rows(ctx: _Ctx, level: str) -> list[dict]:
    from vedic_mcp import dasha as dasha_engine
    from vedic_mcp import engine
    d = dasha_engine.vimshottari(ctx.chart, ctx.iso, engine.DEFAULT_DASHA_YEAR, "maha", "", "", "")
    maha = d["running"]["mahadasha"]
    if level == "maha":
        rows = [dict(r, path=r["lord"]) for r in d["mahadashas"] if r["end"] >= maha["start"]]
    elif level == "antar":
        w = dasha_engine.vimshottari(ctx.chart, ctx.iso, engine.DEFAULT_DASHA_YEAR, "antar",
                                     maha["start_date"], maha["end_date"], "")
        rows = [dict(r) for r in w["periods"]["rows"]
                if r.get("level") == "antardasha" and str(r.get("path", "")).startswith(maha["lord"] + "-")]
    else:
        raise ValueError('level must be "maha" or "antar"')
    return rows


def build(chart, iso, script, style="north", theme="midnight", colors=None) -> list[dict]:
    if theme not in THEMES:
        raise ValueError(f"theme must be one of {', '.join(THEMES)}")
    if style not in layouts.STYLES:
        raise ValueError(f"style must be one of {', '.join(layouts.STYLES)}")
    ctx = _Ctx(chart, iso, style, theme, parse_colors(colors))
    for i, step in enumerate(parse_script(script)):
        _expand(ctx, step, i)
        if len(ctx.frames) > MAX_FRAMES:
            raise ValueError(f"the script makes more than {MAX_FRAMES} frames; shorten it or use fewer frames per step")
    return ctx.frames
