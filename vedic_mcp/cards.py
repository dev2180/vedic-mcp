"""cards.py - pages and data for the cards beyond the chart card (transit animation, dasha, today, strength).

Each card is one tool (api_tools.show_*) plus one page. The tool returns {"summary", "view", "heavy"?}: `summary` is the
text the model reads, `view` is small structured data the page draws, `heavy` is bulk data only the page needs (kept out
of the model's context by widget.split_tool_result). The builders below run the existing tools and reshape their answers.
"""
from __future__ import annotations

import json
import os

_HERE = os.path.dirname(os.path.abspath(__file__))
_cache: dict[str, str] = {}

FILES = {"ui://vedic/dasha-card-v1.html": "dasha_card.html", "ui://vedic/today-card-v1.html": "today_card.html",
         "ui://vedic/strength-card-v1.html": "strength_card.html",
         "ui://vedic/scene-card-v1.html": "scene_card.html"}
TRANSIT_URI = "ui://vedic/transit-card-v1.html"


def _read(name: str) -> str:
    with open(os.path.join(_HERE, name), encoding="utf-8") as fh:
        return fh.read()


def _assemble(html: str) -> str:
    return html.replace("<!--BASE-->", "<style>" + _read("card_base.css") + "</style>", 1) \
               .replace("<!--BRIDGE-->", "<script>" + _read("card_bridge.js") + "</script>", 1)


def transit_page() -> str:
    """The existing animation page, fed by the host instead of fetching its own data."""
    from vedic_mcp import anim
    fetch = 'window.__DATA__||await (await fetch("/anim/data?t="+encodeURIComponent(t||""))).json()'
    if fetch not in anim.PAGE:
        raise RuntimeError("animation page changed: update cards.transit_page")
    html = anim.PAGE.replace(fetch, "window.__DATA__||await window.__vedicData()", 1)
    html = html.replace('<link rel="icon" href="/icon.png">', "", 1)
    boot = ("<style>body{min-height:0!important}</style><script>" + _read("card_bridge.js") + "\n"
            "window.__vedicData=function(){return new Promise(function(res){var done=false;VedicBridge.on(function(x){"
            "if(done||!x.view||x.view.kind!=='transit-card'||!x.heavy){return}done=true;var d=x.heavy;"
            "['chart','mode','style','layers'].forEach(function(k){if(x.view[k])d[k]=x.view[k]});res(d)})})};</script>")
    return html.replace("</head>", boot + "</head>", 1)


def page(uri: str) -> str:
    if uri not in _cache:
        if uri == TRANSIT_URI:
            _cache[uri] = transit_page()
        elif uri in FILES:
            _cache[uri] = _assemble(_read(FILES[uri]))
        else:
            raise ValueError(f"Resource not found: {uri}")
    return _cache[uri]


# ----------------------------------------------------------------------------- data
def _data(out: str) -> dict:
    """The data of a tool's JSON envelope; a failed tool raises its own message."""
    env = json.loads(out)
    if env.get("status") == "failed":
        raise ValueError(str(env.get("error") or "the tool failed"))
    return env["data"]


def transits_payload(**kw) -> dict:
    from vedic_mcp import api_tools
    chart = (kw.pop("chart", "") or "D1").replace(" ", "")
    if "," in chart:
        raise ValueError('chart must be ONE chart such as "D9"')
    mode, style, layers = kw.pop("mode", "overlay"), kw.pop("style", "north"), kw.pop("layers", "")
    charts = ",".join(dict.fromkeys(["D1", "D9", "D10", chart]))
    if not kw.get("frames"):
        kw["frames"] = 700      # the builder then makes one frame per day (every 6 hours with the Moon), up to this cap
    d = _data(api_tools.transit_animation_data(**kw, charts=charts))
    heavy = d["animation_data"]
    w = heavy["window"]
    ev = heavy.get("events", [])
    view = {"kind": "transit-card", "chart": chart, "mode": mode, "style": style, "layers": layers,
            "window": w, "events": ev[:12]}
    names = ", ".join(heavy["planets"])
    lines = "; ".join(f"{e['t'][:10]} {e['text']}" for e in ev[:15]) or "no ingresses or stations in this window"
    text = (f"Transit animation for {w['from'][:10]} to {w['to'][:10]} ({names}), shown on the {chart} chart. "
            f"Events: {lines}. The animation is already playing for the user as a card in this chat with play, speed, "
            "scrubber and chart/style switches. Do not describe controls or redraw it; interpret the events.")
    return {"summary": text, "view": view, "heavy": heavy}


def dasha_payload(natal_datetime_iso="", natal_latitude=0.0, natal_longitude=0.0, when_iso="", token="", request=None) -> dict:
    from vedic_mcp import api_tools
    base = dict(natal_datetime_iso=natal_datetime_iso, natal_latitude=natal_latitude, natal_longitude=natal_longitude,
                token=token, request=request)
    d = _data(api_tools.vimshottari_dasha(**base, depth="maha", when_iso=when_iso))
    run = d["running"]
    maha = run["mahadasha"]
    w = _data(api_tools.vimshottari_dasha(**base, depth="antar", when_iso=when_iso,
                                          from_date=maha["start_date"], to_date=maha["end_date"]))
    keep = ("lord", "start", "end", "start_date", "end_date")
    pick = lambda rows: [{k: r[k] for k in keep} for r in rows]  # noqa: E731
    antars = [r for r in w["periods"]["rows"] if r.get("level") == "antardasha" and str(r.get("path", "")).startswith(maha["lord"] + "-")]
    view = {"kind": "dasha-card", "as_of": d["as_of"], "year": d["conventions"]["year"]["name"],
            "tz": d["conventions"]["dates_in_timezone"], "mahadashas": pick(d["mahadashas"]), "antars": pick(antars),
            "running": {"path": run["path"], "mahadasha": {k: maha[k] for k in keep},
                        "antardasha": {k: run["antardasha"][k] for k in keep} if run.get("antardasha") else None,
                        "pratyantar": {k: run["pratyantar"][k] for k in keep} if run.get("pratyantar") else None}}
    up = d.get("upcoming_transitions") or {}
    nxt = "; ".join(f"{x['path']} from {x['starts'][:10]}" for x in (up.get("antardasha") or [])[:3])
    text = (f"Vimshottari dasha as of {d['as_of'][:10]}: running {run['path']} (mahadasha {maha['start_date']} to {maha['end_date']}). "
            f"Mahadashas: " + "; ".join(f"{m['lord']} {m['start_date'][:4]}-{m['end_date'][:4]}" for m in view["mahadashas"]) + ". "
            + (f"Next changes: {nxt}. " if nxt else "")
            + "The timeline is already drawn for the user as a card in this chat; do not redraw it.")
    return {"summary": text, "view": view}


def today_payload(natal_datetime_iso="", natal_latitude=0.0, natal_longitude=0.0, when_iso="", latitude=28.6139,
                  longitude=77.2090, place="New Delhi", token="", request=None) -> dict:
    from vedic_mcp import api_tools
    p = _data(api_tools.panchanga(when_iso=when_iso, latitude=latitude, longitude=longitude))["panchanga"]
    t = _data(api_tools.transit_now(natal_datetime_iso=natal_datetime_iso, natal_latitude=natal_latitude,
                                    natal_longitude=natal_longitude, when_iso=p["at_time"]["as_of"], charts="D9",
                                    token=token, request=request))
    at = p["at_time"]
    pan = {"date": p["date_local"], "vara": p["vara"], "place": place, "sunrise": p["sunrise"], "sunset": p["sunset"],
           "tithi": at["tithi"], "paksha": at["paksha"], "nakshatra": at["nakshatra"], "yoga": at["yoga"], "karana": at["karana"],
           "tithi_ends": at["tithi_ends"], "nakshatra_ends": at["nakshatra_ends"], "yoga_ends": at["yoga_ends"],
           "karana_ends": at["karana_ends"], "rahu_kaala": p["inauspicious_periods"]["rahu_kaala"],
           "yamaganda": p["inauspicious_periods"]["yamaganda"], "gulika": p["inauspicious_periods"]["gulika_kaala"],
           "abhijit": p["abhijit_muhurta"]}
    rows, houses = [], {}
    for name, x in t["transits"].items():
        rows.append({"planet": name, "sign": x["sign"], "degree": round(x["degree_in_sign"], 2), "nakshatra": x["nakshatra"],
                     "pada": x["pada"], "house": x["house_from_lagna"], "retrograde": bool(x["retrograde"])})
        houses.setdefault(str(x["house_from_lagna"]), []).append(name)
    ref = t["natal_reference"]
    view = {"kind": "today-card", "as_of": at["as_of"], "panchanga": pan, "lagna": ref["lagna"], "moon_sign": ref["moon_sign"],
            "planets": rows, "houses": houses}
    text = (f"{p['vara']} {p['date_local']} at {place}: {at['tithi']} ({at['paksha']}), nakshatra {at['nakshatra']} until "
            f"{at['nakshatra_ends'][11:16]}, yoga {at['yoga']}, karana {at['karana']}. Rahu kaala "
            f"{pan['rahu_kaala']['from'][11:16]}-{pan['rahu_kaala']['to'][11:16]}. Transiting planets against the birth chart "
            f"(lagna {ref['lagna']}): " + "; ".join(f"{r['planet']} {r['sign']} house {r['house']}{' R' if r['retrograde'] else ''}" for r in rows)
            + ". The panel is already shown to the user as a card in this chat; do not repeat it as a table.")
    return {"summary": text, "view": view}


def strength_payload(natal_datetime_iso="", natal_latitude=0.0, natal_longitude=0.0, token="", request=None) -> dict:
    from vedic_mcp import api_tools
    kw = dict(natal_datetime_iso=natal_datetime_iso, natal_latitude=natal_latitude, natal_longitude=natal_longitude,
              token=token, request=request)
    s = _data(api_tools.shadbala(**kw))
    a = _data(api_tools.ashtakavarga(**kw))["ashtakavarga"]
    t = _data(api_tools.transit_now(**kw, charts="D9"))
    lagna = t["natal_reference"]["lagna"]
    shad = [{"planet": n, "rupas": v["total_rupas"], "required": v["required_rupas"], "ratio": v["ratio"],
             "meets": bool(v["meets_minimum"]), "components": v["components_virupas"]} for n, v in s["planets"].items()]
    shad.sort(key=lambda r: -r["ratio"])
    by_sign = a["sav"]["by_sign"]
    sav = [{"sign": k, "points": v, "lagna": k == lagna} for k, v in by_sign.items()]
    bav = [{"planet": n, "points": [v["bindus_by_sign"][k] for k in by_sign]} for n, v in a["bav"].items()]
    view = {"kind": "strength-card", "shadbala": shad, "sav": sav, "sav_average": a["sav"]["average_per_sign"], "bav": bav,
            "strongest": _name(s.get("strongest")), "weakest": _name(s.get("weakest"))}
    text = ("Shadbala (rupas/required, ratio): " + "; ".join(f"{r['planet']} {r['rupas']}/{r['required']} ({r['ratio']})" for r in shad)
            + f". Sarvashtakavarga by sign: " + ", ".join(f"{r['sign']} {r['points']}" for r in sav) + f" (average {view['sav_average']}). "
            "The bars are already drawn for the user as a card in this chat; do not redraw them.")
    return {"summary": text, "view": view}


def _name(x) -> str:
    if isinstance(x, dict):
        return str(x.get("planet") or x.get("name") or next(iter(x.values()), ""))
    if isinstance(x, list):
        return ", ".join(_name(i) for i in x)
    return str(x)


def scene_payload(natal_datetime_iso="", natal_latitude=0.0, natal_longitude=0.0, script="", style="north", theme="midnight",
                  colors="", speed=1.0, token="", request=None) -> dict:
    from vedic_mcp import account, engine, scenes
    iso, la, lo, _src = account.resolve_birth(natal_datetime_iso, natal_latitude, natal_longitude, token, request)
    frames = scenes.build(engine.natal(iso, la, lo), iso, script, style, theme, colors)
    try:
        sp = min(4.0, max(0.25, float(speed or 1.0)))
    except (TypeError, ValueError) as exc:
        raise ValueError("speed must be a number such as 1 or 1.5") from exc
    meta = [{k: f[k] for k in ("label", "caption", "seconds", "transition", "zoom")} for f in frames]
    view = {"kind": "scene-card", "theme": theme, "speed": sp, "frames": meta}
    text = (f"A {len(frames)}-frame chart sequence ({theme} theme, {style} style) is already playing for the user as a card in "
            "this chat, with play/pause, step, scrubber and speed controls. Frames: "
            + "; ".join(f"{i + 1}. {f['label']}" + (f" - {f['caption']}" if f["caption"] and f["caption"] != f["label"] else "")
                        for i, f in enumerate(frames))
            + ". Do not redraw it or describe the controls; interpret what the frames show.")
    return {"summary": text, "view": view, "heavy": {"svgs": [f["svg"] for f in frames]}}
