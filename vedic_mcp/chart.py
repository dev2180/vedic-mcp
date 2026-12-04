"""chart.py - chart bundle (natal + transit), aspects, dasha, info panels, wheel SVG.

Pure functions, no web framework. Every optional layer (dasha, aspects) is computed
in its own try/except so one failing layer degrades the chart instead of killing it.
"""
from __future__ import annotations

import html
import math
from datetime import datetime, timedelta, timezone

from vedic_mcp import core

IST = timezone(timedelta(hours=5, minutes=30))
ORDER = ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu"]
ABBR = {"Sun": "Su", "Moon": "Mo", "Mars": "Ma", "Mercury": "Me", "Jupiter": "Ju",
        "Venus": "Ve", "Saturn": "Sa", "Rahu": "Ra", "Ketu": "Ke"}
SIGN_LORD = ["Mars", "Venus", "Mercury", "Moon", "Sun", "Mercury", "Venus", "Mars",
             "Jupiter", "Saturn", "Saturn", "Jupiter"]
EXALT = {"Sun": 0, "Moon": 1, "Mars": 9, "Mercury": 5, "Jupiter": 3, "Venus": 11, "Saturn": 6}
OWN = {"Sun": [4], "Moon": [3], "Mars": [0, 7], "Mercury": [2, 5], "Jupiter": [8, 11],
       "Venus": [1, 6], "Saturn": [9, 10]}
# houses (counted from the planet) that each graha aspects; 7th for all.
ASPECTS = {p: [7] for p in ORDER}
ASPECTS["Mars"] = [4, 7, 8]
ASPECTS["Jupiter"] = [5, 7, 9]
ASPECTS["Saturn"] = [3, 7, 10]
ASPECTS["Rahu"] = [5, 7, 9]   # nodal 5/9 aspects follow the common convention
ASPECTS["Ketu"] = [5, 7, 9]

DASHA_ORDER = ["Ketu", "Venus", "Sun", "Moon", "Mars", "Rahu", "Jupiter", "Saturn", "Mercury"]
DASHA_YEARS = {"Ketu": 7, "Venus": 20, "Sun": 6, "Moon": 10, "Mars": 7,
               "Rahu": 18, "Jupiter": 16, "Saturn": 19, "Mercury": 17}
YEAR = timedelta(days=365.25)


def ordinal(n: int) -> str:
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def today_str() -> str:
    return datetime.now(IST).strftime("%Y-%m-%d")


def parse_when(value: str | None) -> datetime:
    value = (value or "").strip()
    if not value:
        return datetime.now(timezone.utc)
    if len(value) == 10:
        value += "T12:00:00+05:30"   # date only -> noon IST
    return core._parse_dt(value)


def dignity(planet: str, sign: int) -> str:
    if planet in EXALT:
        if sign == EXALT[planet]:
            return "exalted"
        if sign == (EXALT[planet] + 6) % 12:
            return "debilitated"
        if sign in OWN[planet]:
            return "own sign"
    return "-"


# ---------------------------------------------------------------- dasha
def _subperiods(parent: str, start: datetime, length: timedelta):
    idx = DASHA_ORDER.index(parent)
    t = start
    for i in range(9):
        lord = DASHA_ORDER[(idx + i) % 9]
        span = length * (DASHA_YEARS[lord] / 120)
        yield lord, t, t + span
        t += span


def vimshottari(moon_lon: float, birth: datetime, when: datetime) -> dict:
    span = 360 / 27
    nak = int(moon_lon // span)
    frac = (moon_lon % span) / span
    lord0 = DASHA_ORDER[nak % 9]
    t = birth - YEAR * (DASHA_YEARS[lord0] * frac)
    idx = nak % 9
    md = None
    for i in range(18):
        lord = DASHA_ORDER[(idx + i) % 9]
        length = YEAR * DASHA_YEARS[lord]
        if t + length > when:
            md = (lord, t, t + length)
            break
        t += length
    if md is None:
        raise ValueError("date outside computable dasha range")
    ad = next(x for x in _subperiods(md[0], md[1], md[2] - md[1]) if x[1] <= when < x[2])
    pd = next(x for x in _subperiods(ad[0], ad[1], ad[2] - ad[1]) if x[1] <= when < x[2])
    fmt = lambda p: {"lord": p[0], "start": p[1].astimezone(IST).strftime("%Y-%m-%d"),
                     "end": p[2].astimezone(IST).strftime("%Y-%m-%d")}
    return {"system": "Vimshottari", "mahadasha": fmt(md), "antardasha": fmt(ad),
            "pratyantar": fmt(pd)}


# --------------------------------------------------------------- aspects
def _aspects(casters: dict, targets: dict, same_set: bool) -> list:
    edges = []
    for c, cp in casters.items():
        for n in ASPECTS[c]:
            tsign = (cp["sign_index"] + n - 1) % 12
            for t, tp in targets.items():
                if same_set and (t == c or {t, c} == {"Rahu", "Ketu"}):
                    continue
                if tp["sign_index"] == tsign:
                    sep = (tp["longitude"] - cp["longitude"]) % 360
                    orb = abs(((sep - (n - 1) * 30 + 180) % 360) - 180)
                    edges.append({"from": c, "to": t, "aspect": n, "orb": round(orb, 2)})
    return edges


# ---------------------------------------------------------------- bundle
def build(natal_iso: str, lat: float, lon: float, when_iso: str = "") -> dict:
    birth = core._parse_dt(natal_iso)
    when = parse_when(when_iso)
    jd_b, jd_w = core._jd(birth), core._jd(when)
    npl, tpl = core._planets(jd_b), core._planets(jd_w)
    lagna = core._lagna(jd_b, lat, lon)
    ls = lagna["sign_index"]
    core._with_houses(npl, ls)
    core._with_houses(tpl, ls)
    moon_sign = npl["Moon"]["sign_index"]
    for name, p in npl.items():
        p["dignity"] = dignity(name, p["sign_index"])
        p["rules"] = ([h for h in range(1, 13) if SIGN_LORD[(ls + h - 1) % 12] == name]
                      if name not in ("Rahu", "Ketu") else [])
    for name, p in tpl.items():
        p["dignity"] = dignity(name, p["sign_index"])
        p["house_from_moon"] = (p["sign_index"] - moon_sign) % 12 + 1
    houses = []
    for h in range(1, 13):
        s = (ls + h - 1) % 12
        houses.append({"house": h, "sign": core.SIGNS[s], "sign_index": s, "lord": SIGN_LORD[s],
                       "natal": [n for n, p in npl.items() if p["house"] == h],
                       "transit": [n for n, p in tpl.items() if p["house"] == h]})
    out = {"natal_iso": natal_iso, "when_utc": when.isoformat(), "lagna": lagna,
           "natal": npl, "transit": tpl, "houses": houses,
           "aspects": {"transit_to_natal": [], "natal_to_natal": []}, "dasha": None,
           "notes": []}
    try:
        out["aspects"]["transit_to_natal"] = _aspects(tpl, npl, False)
        out["aspects"]["natal_to_natal"] = _aspects(npl, npl, True)
    except Exception as exc:  # noqa: BLE001
        out["notes"].append(f"aspects unavailable: {exc}")
    try:
        out["dasha"] = vimshottari(npl["Moon"]["longitude"], birth, when)
    except Exception as exc:  # noqa: BLE001
        out["notes"].append(f"dasha unavailable: {exc}")
    return out


# ------------------------------------------------------------- info panel
def _occupants(b: dict, sign_index: int) -> str:
    n = [f"natal {x}" for x, p in b["natal"].items() if p["sign_index"] == sign_index]
    t = [f"transit {x}" for x, p in b["transit"].items() if p["sign_index"] == sign_index]
    return ", ".join(n + t) or "empty"


def _house_of_sign(b: dict, sign_index: int) -> int:
    return (sign_index - b["lagna"]["sign_index"]) % 12 + 1


def planet_info(b: dict, key: str) -> str:
    kind, name = key.split(":")
    p = (b["natal"] if kind == "N" else b["transit"])[name]
    label = "Natal" if kind == "N" else "Transit"
    L = [f"### {label} {name}",
         f"**{p['sign']} {p['dms']}** - {p['nakshatra']} pada {p['pada']}"
         f"{' - retrograde' if p.get('retrograde') else ''}",
         f"- House **{p['house']}** from your lagna"
         + (f", house **{p['house_from_moon']}** from natal Moon" if kind == "T" else ""),
         f"- Dignity: {p['dignity']}"]
    if kind == "N":
        L.append("- Rules houses: " + (", ".join(map(str, p["rules"])) or "n/a (node)"))
    cast = []
    for n in ASPECTS[name]:
        s = (p["sign_index"] + n - 1) % 12
        cast.append(f"{ordinal(n)} -> {core.SIGNS[s]} (H{_house_of_sign(b, s)}): {_occupants(b, s)}")
    L.append("- Aspects cast (graha drishti):")
    L += [f"  - {c}" for c in cast]
    same = [x for x, q in b["natal"].items()
            if q["sign_index"] == p["sign_index"] and not (kind == "N" and x == name)]
    if same:
        L.append(f"- Conjunct (same sign) natal: {', '.join(same)}")
    asp = b["aspects"]
    if kind == "N":
        by_n = [e["from"] for e in asp["natal_to_natal"] if e["to"] == name]
        by_t = [f"{e['from']} (orb {e['orb']}°)" for e in asp["transit_to_natal"] if e["to"] == name]
        L.append(f"- Aspected by natal: {', '.join(by_n) or 'none'}")
        L.append(f"- Aspected by transit: {', '.join(by_t) or 'none'}")
    else:
        hits = [f"{e['to']} ({ordinal(e['aspect'])}, orb {e['orb']}°)"
                for e in asp["transit_to_natal"] if e["from"] == name]
        L.append(f"- Hits natal planets: {', '.join(hits) or 'none'}")
    d = b.get("dasha")
    if d:
        runs = [lvl for lvl in ("mahadasha", "antardasha", "pratyantar") if d[lvl]["lord"] == name]
        if runs:
            L.append(f"- Running now in Vimshottari as: {', '.join(runs)}")
    return "\n".join(L)


def house_info(b: dict, h: int) -> str:
    H = b["houses"][h - 1]
    lord = H["lord"]
    lp = b["natal"][lord]
    s = H["sign_index"]
    rec = []
    for src, label in (("natal", "natal"), ("transit", "transit")):
        for x, q in b[src].items():
            for n in ASPECTS[x]:
                if (q["sign_index"] + n - 1) % 12 == s:
                    rec.append(f"{label} {x} ({ordinal(n)})")
    return "\n".join([
        f"### House {h} - {H['sign']}",
        f"- Lord: **{lord}**, natal {lp['sign']} in house {lp['house']} ({lp['dignity']})",
        f"- Natal occupants: {', '.join(H['natal']) or 'none'}",
        f"- Transit occupants now: {', '.join(H['transit']) or 'none'}",
        f"- Aspects received: {', '.join(rec) or 'none'}",
    ])


def dasha_line(b: dict) -> str:
    d = b.get("dasha")
    if not d:
        return "Dasha: unavailable"
    m, a, p = d["mahadasha"], d["antardasha"], d["pratyantar"]
    return (f"**Vimshottari now:** {m['lord']} MD ({m['start']} to {m['end']}) - "
            f"{a['lord']} AD ({a['start']} to {a['end']}) - "
            f"{p['lord']} PD (until {p['end']})")


def info_markdown(b: dict, key: str) -> str:
    try:
        if key.startswith("H:"):
            body = house_info(b, int(key[2:]))
        elif key[:2] in ("N:", "T:"):
            body = planet_info(b, key)
        else:
            body = "_Tap a planet or a house on the wheel (or pick one in the list) to see details._"
    except Exception as exc:  # noqa: BLE001
        body = f"_Details unavailable for {key}: {exc}_"
    return f"{dasha_line(b)}\n\n{body}"


def positions_markdown(b: dict) -> str:
    rows = ["| Planet | Natal | H | Dignity | Transit now | H | H from Moon |", "|---|---|---|---|---|---|---|"]
    for n in ORDER:
        a, t = b["natal"][n], b["transit"][n]
        r1 = "R" if a.get("retrograde") else ""
        r2 = "R" if t.get("retrograde") else ""
        rows.append(f"| {n} | {a['sign'][:3]} {a['dms']} {r1} | {a['house']} | {a['dignity']} | "
                    f"{t['sign'][:3]} {t['dms']} {r2} | {t['house']} | {t['house_from_moon']} |")
    return (f"Lagna: **{b['lagna']['sign']} {b['lagna']['dms']}** ({b['lagna']['nakshatra']} "
            f"pada {b['lagna']['pada']})\n\n" + "\n".join(rows))


# ------------------------------------------------------------------ SVG
CX = CY = 260
R_OUT, R_SIGN, R_T, R_N, R_ASP = 250, 212, 183, 133, 98


def _pt(r: float, a: float) -> tuple[float, float]:
    rad = math.radians(a)
    return CX + r * math.cos(rad), CY - r * math.sin(rad)


def _wedge(r1, r2, a1, a2) -> str:
    x1, y1 = _pt(r2, a1)
    x2, y2 = _pt(r2, a2)
    x3, y3 = _pt(r1, a2)
    x4, y4 = _pt(r1, a1)
    return (f"M{x1:.1f},{y1:.1f} A{r2},{r2} 0 0 0 {x2:.1f},{y2:.1f} "
            f"L{x3:.1f},{y3:.1f} A{r1},{r1} 0 0 1 {x4:.1f},{y4:.1f} Z")


def _spread(rel: dict, sep: float) -> dict:
    names = sorted(rel, key=lambda n: rel[n])
    ang = {n: rel[n] for n in names}
    if len(names) < 2:
        return ang
    for _ in range(120):
        moved = False
        for i, n in enumerate(names):
            m = names[(i + 1) % len(names)]
            gap = (ang[m] - ang[n]) % 360
            if gap < sep:
                push = (sep - gap) / 2 + 0.01
                ang[n] -= push
                ang[m] += push
                moved = True
        if not moved:
            break
    return ang


def wheel_svg(b: dict, mode: str = "Transit -> Natal", sel: str = "") -> str:
    ls = b["lagna"]["sign_index"]
    esc = html.escape
    o = [f'<svg viewBox="0 0 520 520" xmlns="http://www.w3.org/2000/svg" '
         f'style="width:100%;max-width:560px;height:auto;display:block;margin:auto;'
         f'font-family:system-ui,sans-serif;touch-action:manipulation">',
         '<rect width="520" height="520" rx="18" fill="#0f1226"/>']
    # house / sign sectors
    for h in range(1, 13):
        a1 = 180 + (h - 1) * 30
        s = (ls + h - 1) % 12
        fill = "#1b1f3f" if h % 2 else "#151833"
        if sel == f"H:{h}":
            fill = "#3b4a99"
        mid = a1 + 15
        tx, ty = _pt((R_OUT + R_SIGN) / 2, mid)
        title = esc(f"House {h} - {core.SIGNS[s]} (lord {SIGN_LORD[s]})")
        o.append(f'<g onclick="window.vsel?.(\'H:{h}\')" style="cursor:pointer">'
                 f'<title>{title}</title>'
                 f'<path d="{_wedge(R_ASP - 20, R_OUT, a1, a1 + 30)}" fill="{fill}" '
                 f'stroke="#3a3f73" stroke-width="1"/>'
                 f'<text x="{tx:.1f}" y="{ty:.1f}" fill="#aab2ff" font-size="11" '
                 f'text-anchor="middle" dominant-baseline="middle">{h} {core.SIGNS[s][:3]}</text></g>')
    for r in (R_SIGN, (R_T + R_N) / 2, R_ASP):
        o.append(f'<circle cx="{CX}" cy="{CY}" r="{r}" fill="none" stroke="#3a3f73" stroke-width="1"/>')
    # ascendant tick
    ax, ay = _pt(R_OUT + 2, 180 + b["lagna"]["degree_in_sign"])
    bx, by = _pt(R_ASP, 180 + b["lagna"]["degree_in_sign"])
    o.append(f'<line x1="{ax:.1f}" y1="{ay:.1f}" x2="{bx:.1f}" y2="{by:.1f}" stroke="#ffd966" '
             f'stroke-width="1.5" stroke-dasharray="4 3"/>')
    lx, ly = _pt(R_OUT - 8, 180 + b["lagna"]["degree_in_sign"] + 3.5)
    o.append(f'<text x="{lx:.1f}" y="{ly:.1f}" fill="#ffd966" font-size="9" text-anchor="middle">ASC</text>')

    def rel(p):
        return (p["longitude"] - ls * 30) % 360

    natal_ang = {n: 180 + rel(p) for n, p in b["natal"].items()}
    trans_ang = {n: 180 + rel(p) for n, p in b["transit"].items()}
    # aspect lines (true longitudes on the inner circle)
    edges = []
    if mode in ("Transit -> Natal", "Both"):
        edges += [("T", e, "#ff7a59", "") for e in b["aspects"]["transit_to_natal"]]
    if mode in ("Natal -> Natal", "Both"):
        edges += [("N", e, "#7aa2ff", "5 4") for e in b["aspects"]["natal_to_natal"]]
    skind, sname = (sel[:1], sel[2:]) if sel[:2] in ("N:", "T:") else ("", "")
    for src, e, col, dash in edges:
        x1, y1 = _pt(R_ASP, trans_ang[e["from"]] if src == "T" else natal_ang[e["from"]])
        x2, y2 = _pt(R_ASP, natal_ang[e["to"]])
        hit = (skind == src and sname == e["from"]) or (skind == "N" and sname == e["to"])
        op = "0.95" if hit else ("0.25" if sel and skind else "0.6")
        w = "2.4" if hit else "1.3"
        tip = esc(f"{'Transit' if src == 'T' else 'Natal'} {e['from']} {ordinal(e['aspect'])} aspect "
                  f"on natal {e['to']} (orb {e['orb']}°)")
        o.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{col}" '
                 f'stroke-width="{w}" stroke-opacity="{op}" stroke-dasharray="{dash}">'
                 f'<title>{tip}</title></line>'
                 f'<circle cx="{x2:.1f}" cy="{y2:.1f}" r="2.6" fill="{col}" fill-opacity="{op}"/>')

    def markers(planets, true_ang, r, kind, fill, txt, sep):
        disp = _spread({n: true_ang[n] - 180 for n in planets}, sep)
        for n, p in planets.items():
            a = 180 + disp[n]
            tx0, ty0 = _pt(r + 14, true_ang[n])
            tx1, ty1 = _pt(r + 20, true_ang[n])
            o.append(f'<line x1="{tx0:.1f}" y1="{ty0:.1f}" x2="{tx1:.1f}" y2="{ty1:.1f}" '
                     f'stroke="{fill}" stroke-width="1.5"/>')
            x, y = _pt(r, a)
            on = sel == f"{kind}:{n}"
            ring = '#ffffff' if on else '#0f1226'
            rw = 3 if on else 1.5
            title = esc(f"{'Transit' if kind == 'T' else 'Natal'} {n}: {p['sign']} {p['dms']}, "
                        f"house {p['house']}, {p['nakshatra']} {p['pada']}"
                        f"{', retrograde' if p.get('retrograde') else ''}")
            retro = (f'<text x="{x + 9:.1f}" y="{y - 8:.1f}" fill="{fill}" font-size="9" '
                     f'font-weight="700">R</text>') if p.get("retrograde") else ""
            o.append(f'<g onclick="window.vsel?.(\'{kind}:{n}\')" style="cursor:pointer">'
                     f'<title>{title}</title>'
                     f'<circle cx="{x:.1f}" cy="{y:.1f}" r="14" fill="{fill}" stroke="{ring}" '
                     f'stroke-width="{rw}"/>'
                     f'<text x="{x:.1f}" y="{y:.1f}" fill="{txt}" font-size="12" font-weight="700" '
                     f'text-anchor="middle" dominant-baseline="central">{ABBR[n]}</text>{retro}</g>')

    markers(b["natal"], natal_ang, R_N, "N", "#3b6fd8", "#ffffff", 12.5)
    markers(b["transit"], trans_ang, R_T, "T", "#e0a030", "#1a1a1a", 9.5)
    when = b["when_utc"][:10]
    o.append(f'<text x="{CX}" y="{CY - 8}" fill="#cfd4ff" font-size="13" text-anchor="middle">'
             f'Lagna {b["lagna"]["sign"][:3]}</text>'
             f'<text x="{CX}" y="{CY + 10}" fill="#8b92d6" font-size="11" text-anchor="middle">'
             f'transits {when}</text>')
    o.append("</svg>")
    legend = ('<div style="text-align:center;font-size:12px;opacity:.8;margin-top:6px">'
              '<span style="color:#3b6fd8">&#9679;</span> natal (inner) &nbsp; '
              '<span style="color:#e0a030">&#9679;</span> transit (outer) &nbsp; '
              '<span style="color:#ff7a59">&#9473;</span> transit aspect &nbsp; '
              '<span style="color:#7aa2ff">&#9548;</span> natal aspect</div>')
    return "".join(o) + legend
