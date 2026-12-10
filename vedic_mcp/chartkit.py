"""chartkit.py - turn a birth chart (and optionally a transit moment) into drawable charts in any style.

render() returns, for each requested divisional chart: the placements as plain data, and a clean SVG.
Aspect lines are a layer that is OFF unless asked for, and can be limited to chosen planets.
"""
from __future__ import annotations

from vedic_mcp import chartcheck
from vedic_mcp import core
from vedic_mcp import divisional as dv
from vedic_mcp import engine
from vedic_mcp import forecast
from vedic_mcp import layouts
from vedic_mcp import transits
from vedic_mcp.chart import ABBR, ASPECTS

COLORS = {"Sun": "#ffc857", "Moon": "#e8eaf6", "Mars": "#ff6b5a", "Mercury": "#7ee0a6", "Jupiter": "#f2c14e",
          "Venus": "#ff9ecb", "Saturn": "#8da2ff", "Rahu": "#b68cff", "Ketu": "#c9a27a"}
ORDER = ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu"]
LAYERS = ("natal", "transit", "retro", "degrees", "nakshatra", "lines")
MAX_CHARTS = 19
NAK_SPAN = 360 / 27


def nak(lon: float) -> tuple[str, int]:
    lon %= 360
    return core.NAKSHATRAS[int(lon // NAK_SPAN)], int((lon % NAK_SPAN) // (NAK_SPAN / 4)) + 1


def _layers(text: str) -> set:
    got = {x.strip().lower() for x in (text or "").split(",") if x.strip()}
    bad = got - set(LAYERS)
    if bad:
        raise ValueError(f"unknown layer {sorted(bad)}; choose from {', '.join(LAYERS)}")
    return got


def _planets(text: str) -> list:
    names = [x.strip().title() for x in (text or "").split(",") if x.strip()] or list(ORDER)
    for n in names:
        if n not in ORDER:
            raise ValueError(f"unknown planet '{n}'")
    return names


def render(chart: dict, birth_iso: str, style: str = "north", charts: str = "D1", reference: str = "lagna",
           when_iso: str = "", layers: str = "natal,transit,retro", planets: str = "",
           line_sets: tuple = ("natal", "transit")) -> dict:
    if style not in layouts.STYLES:
        raise ValueError(f"style must be one of {', '.join(layouts.STYLES)}")
    if reference not in ("lagna", "moon", "sun"):
        raise ValueError("reference must be lagna, moon or sun")
    L, names = _layers(layers), _planets(planets)
    nums = dv.parse_charts(charts or "D1")[:MAX_CHARTS]
    chartcheck.check_input(chart)  # refuse to draw from broken numbers
    N = chart["planets"]
    tz = transits.birth_tz(birth_iso)
    show_transit = "transit" in L
    tr = {}
    when_txt = ""
    if show_transit:
        when = transits.when_dt(when_iso, tz)
        jd = transits.to_jd(when)
        when_txt = transits.iso(when)[:16].replace("T", " ")
        for n in names:
            lo, sp = forecast._lon_speed(jd, n)
            tr[n] = {"longitude": lo % 360, "retrograde": bool(sp < 0 and n not in ("Rahu", "Ketu"))}
    out = []
    for n_v in nums:
        def sign(lon):
            return dv.amsa(lon, n_v)["sign_index"]
        lag_real = sign(chart["lagna"]["longitude"])
        base = {"lagna": lag_real, "moon": sign(N["Moon"]["longitude"]), "sun": sign(N["Sun"]["longitude"])}[reference]
        rows, items = [], {}

        def add(who, p, lon, retro):
            s = sign(lon)
            txt = ABBR[p]
            if "degrees" in L and n_v == 1:
                txt += f" {lon % 30:.0f}°"
            if "nakshatra" in L:
                nm, pd = nak(lon)
                txt += f" {nm[:3]}{pd}"
            is_tr = who == "transit"
            items.setdefault(s, []).append({"t": txt, "c": COLORS[p], "b": is_tr, "r": bool(retro and "retro" in L)})
            rows.append({"set": who, "planet": p, "sign_index": s, "sign": layouts.SIGNS[s],
                         "house": layouts.house_of_sign(base, s), "longitude": round(lon, 3),
                         "nakshatra": nak(lon)[0], "pada": nak(lon)[1], "retrograde": bool(retro)})
        if "natal" in L:
            for p in names:
                add("natal", p, N[p]["longitude"], bool(N[p].get("retrograde")))
        for p, v in tr.items():
            add("transit", p, v["longitude"], v["retrograde"])
        lines = []
        if "lines" in L:
            for r in (x for x in rows if x["set"] in line_sets):
                for k in ASPECTS[r["planet"]]:
                    t = (r["sign_index"] + k - 1) % 12
                    if t != r["sign_index"]:
                        lines.append({"from": r["sign_index"], "to": t, "c": COLORS[r["planet"]], "planet": r["planet"],
                                      "set": r["set"], "aspect": k})
        title = f"{n_v and ('D' + str(n_v))} {dv.NAMES[n_v]}"
        ref = {"lagna": "Lagna", "moon": "Chandra lagna", "sun": "Surya lagna"}[reference]
        sub = f"{ref} {layouts.SIGNS[base]}" + (f" · transits {when_txt}" if show_transit else "")
        svg = layouts.svg(style, base, items, title=title, subtitle=sub, lines=lines)
        chartcheck.verify(style, base, n_v, rows, svg)  # mapping, cells and the finished drawing; raises if anything disagrees
        out.append({"chart": f"D{n_v}", "name": dv.NAMES[n_v], "reference_sign": layouts.SIGNS[base],
                    "reference_sign_index": base, "placements": rows, "aspect_lines": lines, "svg": svg,
                    "checks": "passed"})
    return {"style": style, "reference": reference, "layers": sorted(L), "planets": names,
            "transit_moment": when_txt or None, "charts": out,
            "how_to_use": ("Show each `svg` exactly as returned (it passed the server's layout checks). Do NOT redraw "
                           "the chart yourself; a hand-drawn chart skips those checks. Lines (aspects) are only drawn when the 'lines' layer is on; limit them with `planets`.")}


def guide() -> dict:
    return {"styles": layouts.all_geometry(),
            "sign_names": layouts.SIGNS,
            "aspect_rules": {p: ASPECTS[p] for p in ORDER},
            "aspect_rule_note": "houses counted from the planet's own sign, inclusive (7 = opposite); target sign = (sign + n - 1) % 12",
            "nakshatras": core.NAKSHATRAS,
            "nakshatra_rule": "nakshatra index = floor(longitude / 13.3333); pada = floor((longitude mod 13.3333) / 3.3333) + 1",
            "colors": COLORS,
            "layers": {"natal": "birth planets", "transit": "planets at a chosen moment (bold)", "retro": "mark retrograde with a small R",
                       "degrees": "degree within sign (D1 only)", "nakshatra": "nakshatra (3 letters) and pada",
                       "lines": "drishti lines from each shown planet to the signs it aspects; off by default"},
            "references": {"lagna": "normal chart", "moon": "Chandra lagna (Moon's sign as house 1)", "sun": "Surya lagna"},
            "styles_not_included": "East Indian / Bengali: its cell arrangement differs between traditions, so it is not guessed."}
