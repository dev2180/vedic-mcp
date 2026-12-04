"""jyotisha.py - Layer 3 orchestration: turns engine results into the tool payloads.

Each function returns a plain dict with a `meta` block (conventions, warnings) and the data.
Interpretation is deliberately absent: classical facts and structured results only.
"""
from __future__ import annotations

import account
import ambiguity
import anim
import dasha as dasha_engine
import divisional as dv
import engine
import snapshot as snap
import transits


def _chart(natal_iso, lat, lon, token, request):
    iso, la, lo, source = account.resolve_birth(natal_iso, lat, lon, token, request)
    return engine.natal(iso, la, lo), iso, la, lo, source


def divisional_charts(natal_iso="", lat=0.0, lon=0.0, charts="D1,D9,D10", token="", request=None) -> dict:
    chart, iso, la, lo, source = _chart(natal_iso, lat, lon, token, request)
    factors = dv.parse_charts(charts)
    divs = engine.divisional(chart, factors)
    return {"meta": engine.meta(iso, la, lo), "birth_source": source,
            "ambiguity_notes": ambiguity.compact(ambiguity.report(chart, iso, la, lo)),
            "conventions": dv.CONVENTIONS,
            "d1_lagna": {"sign": chart["lagna"]["sign"], "dms": chart["lagna"]["dms"]},
            "charts": divs, "comparison": engine.comparison(divs)}


def planet_across_charts(planet: str, natal_iso="", lat=0.0, lon=0.0, charts="D1,D9,D10,D20,D60",
                         token="", request=None) -> dict:
    chart, iso, la, lo, source = _chart(natal_iso, lat, lon, token, request)
    return {"meta": engine.meta(iso, la, lo), "birth_source": source,
            **engine.cross_chart(chart, planet, dv.parse_charts(charts))}


def _wrap(iso, la, lo, source, data, convention=engine.DEFAULT_DASHA_YEAR):
    chart = engine.natal(iso, la, lo)
    return {"meta": engine.meta(iso, la, lo, dasha_year=convention), "birth_source": source,
            "ambiguity_notes": ambiguity.compact(ambiguity.report(chart, iso, la, lo, convention)), **data}


def vimshottari_dasha(natal_iso="", lat=0.0, lon=0.0, depth="antar", from_date="", to_date="", when_iso="",
                      year_convention=engine.DEFAULT_DASHA_YEAR, token="", request=None) -> dict:
    chart, iso, la, lo, source = _chart(natal_iso, lat, lon, token, request)
    d = dasha_engine.vimshottari(chart, iso, year_convention, depth, from_date, to_date, when_iso)
    return _wrap(iso, la, lo, source, d, year_convention)


def transit_now(natal_iso="", lat=0.0, lon=0.0, when_iso="", charts="D9,D10", planets="", token="", request=None) -> dict:
    chart, iso, la, lo, source = _chart(natal_iso, lat, lon, token, request)
    out = _wrap(iso, la, lo, source, transits.transit_now(chart, iso, when_iso, charts, planets))
    out.update(_anim(iso, la, lo, when_iso, "", planets or "Sun,Mars,Mercury,Jupiter,Venus,Saturn,Rahu,Ketu", 120))
    return out


def transit_timeline(natal_iso="", lat=0.0, lon=0.0, start_date="", end_date="", planets="", include_moon=False,
                     token="", request=None) -> dict:
    chart, iso, la, lo, source = _chart(natal_iso, lat, lon, token, request)
    out = _wrap(iso, la, lo, source, transits.timeline(chart, iso, start_date, end_date, planets, include_moon))
    out.update(_anim(iso, la, lo, start_date, end_date, planets, 365))
    return out


def moon_transit(natal_iso="", lat=0.0, lon=0.0, start_date="", days=30, token="", request=None) -> dict:
    import forecast
    chart, iso, la, lo, source = _chart(natal_iso, lat, lon, token, request)
    out = _wrap(iso, la, lo, source, {"moon": forecast.moon_forecast(iso, la, lo, start_date, int(days))})
    out.update(_anim(iso, la, lo, start_date, "", "Moon,Sun", min(int(days), 90)))
    return out


def transit_aspects(natal_iso="", lat=0.0, lon=0.0, when_iso="", orb=5.0, planets="", token="", request=None) -> dict:
    chart, iso, la, lo, source = _chart(natal_iso, lat, lon, token, request)
    out = _wrap(iso, la, lo, source, transits.transit_aspects(chart, iso, when_iso, float(orb), planets))
    out.update(_anim(iso, la, lo, when_iso, "", planets, 120))
    return out


def transit_dasha(natal_iso="", lat=0.0, lon=0.0, when_iso="", year_convention=engine.DEFAULT_DASHA_YEAR,
                  charts="D9", token="", request=None) -> dict:
    chart, iso, la, lo, source = _chart(natal_iso, lat, lon, token, request)
    out = _wrap(iso, la, lo, source, transits.transit_dasha(chart, iso, when_iso, year_convention, charts), year_convention)
    out.update(_anim(iso, la, lo, when_iso, "", "", 365))
    return out


def saturn_cycles(natal_iso="", lat=0.0, lon=0.0, when_iso="", years_back=30.0, years_forward=35.0,
                  token="", request=None) -> dict:
    chart, iso, la, lo, source = _chart(natal_iso, lat, lon, token, request)
    out = _wrap(iso, la, lo, source, transits.saturn_cycles(chart, iso, when_iso, float(years_back), float(years_forward)))
    out.update(_anim(iso, la, lo, when_iso, "", "Saturn", int(float(years_forward) * 365.25 if float(years_forward) < 10 else 3650)))
    return out


def eclipse_analysis(natal_iso="", lat=0.0, lon=0.0, start_date="", years=2.0, token="", request=None) -> dict:
    chart, iso, la, lo, source = _chart(natal_iso, lat, lon, token, request)
    out = _wrap(iso, la, lo, source, transits.eclipse_analysis(chart, iso, start_date, float(years)))
    out.update(_anim(iso, la, lo, start_date, "", "Sun,Rahu,Ketu", int(float(years) * 365.25)))
    return out


def ambiguity_report(natal_iso="", lat=0.0, lon=0.0, year_convention=engine.DEFAULT_DASHA_YEAR, token="", request=None) -> dict:
    chart, iso, la, lo, source = _chart(natal_iso, lat, lon, token, request)
    return {"meta": engine.meta(iso, la, lo, dasha_year=year_convention), "birth_source": source,
            **ambiguity.report(chart, iso, la, lo, year_convention)}


def jyotisha_snapshot(natal_iso="", lat=0.0, lon=0.0, sections="", when_iso="", charts="D9,D10",
                      year_convention=engine.DEFAULT_DASHA_YEAR, token="", request=None) -> dict:
    chart, iso, la, lo, source = _chart(natal_iso, lat, lon, token, request)
    return {"meta": engine.meta(iso, la, lo, dasha_year=year_convention), "birth_source": source,
            **snap.build(chart, iso, la, lo, sections, when_iso, charts, year_convention)}


def jyotisha_context(natal_iso="", lat=0.0, lon=0.0, when_iso="", year_convention=engine.DEFAULT_DASHA_YEAR,
                     token="", request=None) -> dict:
    chart, iso, la, lo, source = _chart(natal_iso, lat, lon, token, request)
    return {"birth_source": source, **snap.context(chart, iso, la, lo, when_iso, year_convention)}


def _anim(iso, la, lo, start="", end="", planets="", days=120, chart="", mode=""):
    try:
        return {"animation": anim.link(iso, la, lo, start, end, planets, days, chart, mode)}
    except Exception as ex:  # noqa: BLE001 - an animation problem must never break the data result
        return {"animation": {"unavailable": str(ex)}}


def transit_animation(natal_iso="", lat=0.0, lon=0.0, start_date="", end_date="", planets="", varga="", mode="", token="", request=None) -> dict:
    chart, iso, la, lo, source = _chart(natal_iso, lat, lon, token, request)
    return {"birth_source": source, **_anim(iso, la, lo, start_date, end_date, planets, 120, varga, mode),
            "meta": engine.meta(iso, la, lo)}


def transit_animation_data(natal_iso="", lat=0.0, lon=0.0, start_date="", end_date="", planets="", charts="D1,D9,D10",
                           frames=120, token="", request=None) -> dict:
    chart, iso, la, lo, source = _chart(natal_iso, lat, lon, token, request)
    d = anim.bundle(iso, la, lo, start_date, end_date, planets, charts, int(frames))
    return {"meta": engine.meta(iso, la, lo), "birth_source": source, "frames": len(d["times"]),
            "animation_data": d, "layout": anim.LAYOUT, "guide": anim.GUIDE}


def transit_animation_html(natal_iso="", lat=0.0, lon=0.0, start_date="", end_date="", planets="", charts="D1,D9,D10",
                           frames=120, varga="", mode="", token="", request=None) -> dict:
    chart, iso, la, lo, source = _chart(natal_iso, lat, lon, token, request)
    d = anim.bundle(iso, la, lo, start_date, end_date, planets, charts, int(frames))
    html = anim.page_html(d, varga, mode)
    return {"meta": engine.meta(iso, la, lo), "birth_source": source, "frames": len(d["times"]), "html_bytes": len(html),
            "html": html,
            "ai_instruction": ("Put the value of `html` verbatim into an HTML artifact, canvas or widget so the user sees the "
                               "animation play in the chat. It is self-contained (no network). If the client cannot run HTML, "
                               "say so and use transit_animation for a link or transit_animation_data to describe it.")}


# ------------------------------------------------------------------ Phase 1/2 tools
import ashtakavarga as _av
import p2 as _p2
import strength as _st
import yogas as _yg
import transits as _tr


def _natal_tool(fn, natal_iso, lat, lon, token, request, key=None):
    chart, iso, la, lo, source = _chart(natal_iso, lat, lon, token, request)
    return _wrap(iso, la, lo, source, {key or "result": fn(chart, iso, la, lo)})


def shadbala(natal_iso="", lat=0.0, lon=0.0, token="", request=None) -> dict:
    chart, iso, la, lo, source = _chart(natal_iso, lat, lon, token, request)
    return _wrap(iso, la, lo, source, _st.shadbala(chart, iso, la, lo))


def ashtakavarga(natal_iso="", lat=0.0, lon=0.0, token="", request=None) -> dict:
    return _natal_tool(lambda c, i, a, o: _av.compute(c), natal_iso, lat, lon, token, request, "ashtakavarga")


def yoga_analysis(natal_iso="", lat=0.0, lon=0.0, token="", request=None) -> dict:
    return _natal_tool(lambda c, i, a, o: _yg.analyze(c), natal_iso, lat, lon, token, request, "yogas")


def arudha_analysis(natal_iso="", lat=0.0, lon=0.0, token="", request=None) -> dict:
    return _natal_tool(lambda c, i, a, o: _p2.arudha(c), natal_iso, lat, lon, token, request, "arudha")


def nakshatra_analysis(natal_iso="", lat=0.0, lon=0.0, token="", request=None) -> dict:
    return _natal_tool(lambda c, i, a, o: _p2.nakshatra_analysis(c), natal_iso, lat, lon, token, request, "nakshatra")


def spiritual_analysis(natal_iso="", lat=0.0, lon=0.0, token="", request=None) -> dict:
    return _natal_tool(lambda c, i, a, o: _p2.spiritual(c), natal_iso, lat, lon, token, request, "spiritual")


def upaya_analysis(natal_iso="", lat=0.0, lon=0.0, token="", request=None) -> dict:
    def f(c, iso, a, o):
        try:
            run = dasha_engine.vimshottari(c, iso, engine.DEFAULT_DASHA_YEAR, "antar", None, None, "", False)["running"]
            lords = [run[k]["lord"] for k in ("mahadasha", "antardasha") if k in run]
        except Exception:
            lords = []
        return _p2.upaya(c, lords)
    return _natal_tool(f, natal_iso, lat, lon, token, request, "upaya")


def panchanga(when_iso="", lat=28.6139, lon=77.2090, tz_offset="+05:30", request=None) -> dict:
    return {"panchanga": _p2.panchanga_full(lat, lon, "2000-01-01T00:00:00" + tz_offset, when_iso),
            "meta": {"schema": "vedic-mcp/1.0", "layer": "calculation (no interpretation)"}}


def muhurta(activity="general", start_date="", days=7, lat=28.6139, lon=77.2090, tz_offset="+05:30", request=None) -> dict:
    return {"muhurta": _p2.muhurta(activity, lat, lon, "2000-01-01T00:00:00" + tz_offset, start_date, int(days)),
            "meta": {"schema": "vedic-mcp/1.0", "layer": "calculation + traditional rules (labelled)"}}


def prashna(question_iso="", lat=28.6139, lon=77.2090, topic="general", tz_offset="+05:30", request=None) -> dict:
    q = question_iso or _tr.iso(_tr.when_dt("", _tr.birth_tz("2000-01-01T00:00:00" + tz_offset)))
    return {"prashna": _p2.prashna(q, lat, lon, topic), "meta": {"schema": "vedic-mcp/1.0", "layer": "calculation"}}
