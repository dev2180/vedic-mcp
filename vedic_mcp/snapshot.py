"""snapshot.py - Layer 3: assembled, versioned bundles. Pure assembly of engine/dasha/transits output; no new astronomy
except the small panchanga section. `context` is the token-minimal form for an AI to read first."""
from __future__ import annotations

import copy
from datetime import timedelta
from functools import lru_cache

from vedic_mcp import ambiguity
from vedic_mcp import dasha
from vedic_mcp import divisional as dv
from vedic_mcp import engine
from vedic_mcp import forecast
from vedic_mcp import transits

SECTIONS = ["natal", "positions", "aspects", "dignity", "retro_combust", "houses", "divisional", "dasha", "transits",
            "upcoming", "panchanga", "ambiguity"]
DEFAULT_SECTIONS = ["natal", "dasha", "transits", "ambiguity"]
VARA = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
VARA_LORD = ["Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Sun"]
YOGA = ["Vishkambha", "Priti", "Ayushman", "Saubhagya", "Shobhana", "Atiganda", "Sukarma", "Dhriti", "Shula", "Ganda",
        "Vriddhi", "Dhruva", "Vyaghata", "Harshana", "Vajra", "Siddhi", "Vyatipata", "Variyana", "Parigha", "Shiva",
        "Siddha", "Sadhya", "Shubha", "Shukla", "Brahma", "Indra", "Vaidhriti"]
MOVABLE = ["Bava", "Balava", "Kaulava", "Taitila", "Gara", "Vanija", "Vishti"]
FIXED = ["Shakuni", "Chatushpada", "Naga", "Kimstughna"]
NAKS = None


def parse_sections(spec: str) -> list[str]:
    spec = (spec or "").strip().lower()
    if not spec:
        return list(DEFAULT_SECTIONS)
    if spec == "all":
        return list(SECTIONS)
    out = []
    for s in (x.strip() for x in spec.split(",") if x.strip()):
        if s not in SECTIONS:
            raise ValueError(f"unknown section '{s}'; choose from: {', '.join(SECTIONS)} or 'all'")
        if s not in out:
            out.append(s)
    return out


def panchanga(birth_iso: str, when: str = "") -> dict:
    tz = transits.birth_tz(birth_iso)
    t = transits.when_dt(when, tz)
    jd = transits.to_jd(t)
    sun, _ = forecast._lon_speed(jd, "Sun")
    moon, _ = forecast._lon_speed(jd, "Moon")
    diff = (moon - sun) % 360
    ti = int(diff // 12)                   # 0..29
    kar = int(diff // 6)                   # 0..59
    karana = ("Kimstughna" if kar == 0 else MOVABLE[(kar - 1) % 7] if 1 <= kar <= 56 else FIXED[kar - 57])
    yi = int(((sun + moon) % 360) // (360 / 27))
    from vedic_mcp import core
    mp = core._place(moon)
    return {"as_of": transits.iso(t), "tithi": forecast._tithi_name(ti), "tithi_number": ti + 1,
            "paksha": "Shukla" if ti < 15 else "Krishna", "moon_sun_elongation_deg": round(diff, 3),
            "nakshatra": mp["nakshatra"], "pada": mp["pada"], "yoga": YOGA[yi], "karana": karana,
            "vara": VARA[t.weekday()], "vara_lord": VARA_LORD[t.weekday()],
            "notes": ["vara is the civil weekday in the birth timezone; sunrise-based vara and sunrise/sunset are not computed here",
                      "tithi/yoga/karana are instantaneous values at as_of, sidereal Lahiri"]}


@lru_cache(maxsize=128)
def _transit_cached(birth_iso, lat, lon, when_min, charts):
    chart = engine.natal(birth_iso, lat, lon)
    return transits.transit_now(chart, birth_iso, when_min, charts, "")


def _upcoming(chart, birth_iso, t, convention, n=25):
    tz = transits.birth_tz(birth_iso)
    end = (t + timedelta(days=365)).isoformat()
    tl = transits.timeline(chart, birth_iso, t.isoformat(), end, "Mars,Jupiter,Saturn,Rahu")
    d = dasha.vimshottari(chart, birth_iso, convention=convention, depth="maha", when_iso=t.isoformat(), transitions=4)
    ec = transits.eclipse_analysis(chart, birth_iso, t.isoformat(), 1.0)
    ev = [{"time": e["time"], "kind": e["type"], "detail": {k: v for k, v in e.items() if k not in ("time", "type")}}
          for e in tl["events"]]
    ev += [{"time": e["maximum"], "kind": f"{e['kind'].lower()}_eclipse",
            "detail": {"type": e["type"], "house_from_lagna": e["house_from_lagna"], "house_from_moon": e["house_from_moon"],
                       "natal_contacts": e["natal_contacts"]}} for e in ec["eclipses"]]
    ev += [{"time": u["starts"], "kind": f"{lvl}_change", "detail": {"new_period": u["path"]}}
           for lvl, lst in d["upcoming_transitions"].items() for u in lst[:2]]
    ev = [e for e in ev if e["time"]]
    ev.sort(key=lambda e: e["time"])
    return {"window": {"from": transits.iso(t), "to": end[:10]}, "events": ev[:n],
            "truncated": len(ev) > n}


def build(chart: dict, birth_iso: str, lat: float, lon: float, sections: str = "", when: str = "",
          charts: str = "D9,D10", convention: str = engine.DEFAULT_DASHA_YEAR) -> dict:
    names = parse_sections(sections)
    tz = transits.birth_tz(birth_iso)
    t = transits.when_dt(when, tz)
    t_iso = t.isoformat(timespec="minutes")
    out = {}
    P = chart["planets"]
    if "natal" in names:
        out["natal"] = {"lagna": {k: chart["lagna"][k] for k in ("sign", "dms", "nakshatra", "pada", "longitude")},
                        "moon": {k: P["Moon"][k] for k in ("sign", "dms", "nakshatra", "pada", "house")},
                        "sun_sign": P["Sun"]["sign"], "ayanamsha_degrees": chart["ayanamsha_degrees"]}
    if "positions" in names:
        out["positions"] = {n: {k: P[n][k] for k in ("longitude", "sign", "degree_in_sign", "dms", "nakshatra", "pada", "house", "retrograde")}
                            for n in engine.PLANETS}
    if "aspects" in names:
        out["aspects"] = engine.aspects(chart)
    if "dignity" in names:
        out["dignity"] = {n: {"dignity": P[n].get("dignity"), "sign": P[n]["sign"]} for n in engine.PLANETS}
    if "retro_combust" in names:
        out["retro_combust"] = {n: {"retrograde": P[n]["retrograde"], "combust": P[n].get("combust"), "cazimi": P[n].get("cazimi"),
                                    "sun_distance": P[n].get("sun_distance")} for n in engine.PLANETS}
    if "houses" in names:
        out["houses"] = chart["houses"]
    if "divisional" in names:
        facs = dv.parse_charts(charts or "D9,D10")
        divs = engine.divisional(chart, facs)
        out["divisional"] = {"charts": divs, "comparison": engine.comparison(divs)}
    if "dasha" in names:
        d = dasha.vimshottari(chart, birth_iso, convention=convention, depth="maha", when_iso=t.isoformat(), transitions=4)
        out["dasha"] = {"conventions": d["conventions"], "birth_balance": d["birth_balance"], "running": d["running"],
                        "upcoming_transitions": d["upcoming_transitions"]}
    if "transits" in names:
        out["transits"] = copy.deepcopy(_transit_cached(birth_iso, lat, lon, t_iso, charts or "D9,D10"))
    if "upcoming" in names:
        out["upcoming"] = _upcoming(chart, birth_iso, t, convention)
    if "panchanga" in names:
        out["panchanga"] = panchanga(birth_iso, t.isoformat())
    if "ambiguity" in names:
        out["ambiguity"] = ambiguity.compact(ambiguity.report(chart, birth_iso, lat, lon, convention))
    return {"schema": engine.SCHEMA + "/snapshot", "sections_returned": names, "as_of": transits.iso(t), **out}


# ------------------------------------------------------------------ context
def _short(p: dict, name: str) -> str:
    tags = []
    if p["retrograde"] and name not in ("Rahu", "Ketu"):
        tags.append("R")
    if p.get("combust"):
        tags.append("combust")
    if p.get("dignity") and p["dignity"] != "neutral":
        tags.append(p["dignity"])
    return f"{name[:2] if name not in ('Mars','Mercury') else name[:2]} {p['sign'][:3]} {p['degree_in_sign']:.1f} H{p['house']} {p['nakshatra']}-{p['pada']}" + (" " + ",".join(tags) if tags else "")


def context(chart: dict, birth_iso: str, lat: float, lon: float, when: str = "",
            convention: str = engine.DEFAULT_DASHA_YEAR) -> dict:
    """Token-minimal bundle: enough for an AI to start interpreting, with pointers to the full tools."""
    tz = transits.birth_tz(birth_iso)
    t = transits.when_dt(when, tz)
    P = chart["planets"]
    d = dasha.vimshottari(chart, birth_iso, convention=convention, depth="maha", when_iso=t.isoformat(), transitions=3)
    tr = transits.transit_now(chart, birth_iso, t.isoformat(), "", "Jupiter,Saturn,Rahu,Ketu,Mars")["transits"]
    sc = transits.saturn_cycles(chart, birth_iso, t.isoformat(), 0, 8)
    amb = ambiguity.report(chart, birth_iso, lat, lon, convention)
    r = d["running"]
    div = engine.divisional(chart, [9, 10])
    return {
        "schema": engine.SCHEMA + "/context", "as_of": transits.iso(t),
        "conventions": "Swiss Eph (Moshier), Lahiri, mean nodes, whole-sign, dasha year " + convention + "; birth " + birth_iso,
        "lagna": f"{chart['lagna']['sign']} {chart['lagna']['degree_in_sign']:.1f} {chart['lagna']['nakshatra']}-{chart['lagna']['pada']}",
        "planets": [_short(P[n], n) for n in engine.PLANETS],
        "lagna_lord": f"{chart['houses'][0]['lord']} in H{chart['houses'][0]['lord_in_house']}",
        "d9": {"lagna": div["D9"]["lagna"]["sign"], "planets": {n: div["D9"]["planets"][n]["sign"][:3] for n in engine.PLANETS}},
        "d10": {"lagna": div["D10"]["lagna"]["sign"], "planets": {n: div["D10"]["planets"][n]["sign"][:3] for n in engine.PLANETS}},
        "dasha": {"running": r["path"], "maha_ends": r["mahadasha"]["end"][:10], "antar_ends": r["antardasha"]["end"][:10],
                  "pratyantar_ends": r["pratyantar"]["end"][:10], "next": sorted((f"{u['starts'][:10]} {u['path']}" for lvl in ("mahadasha", "antardasha", "pratyantar") for u in d["upcoming_transitions"][lvl][:2]))[:4]},
        "transit_slow": {n: f"{x['sign'][:3]} {x['degree_in_sign']:.1f} H{x['house_from_lagna']} fromMoon H{x['house_from_moon']}{' R' if x['retrograde'] else ''}" for n, x in tr.items()},
        "saturn": {"phase": sc["running_phase"], "from_moon_house": sc["saturn_now"]["house_from_moon"]},
        "ambiguity": [f"{i['id']}: {i['what']}" for i in amb["items"] if i["severity"] == "high"] or ["none high"],
        "ai_notes": ["facts only; interpretation is yours", "state conventions when giving dates",
                     "hedge Lagna/varga/dasha-date claims where ambiguity lists them",
                     "full detail: jyotisha_snapshot sections, divisional_charts, vimshottari_dasha, transit_* tools, ambiguity_report"]}
