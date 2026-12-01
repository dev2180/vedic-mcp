"""jyotisha.py - Layer 3 orchestration: turns engine results into the tool payloads.

Each function returns a plain dict with a `meta` block (conventions, warnings) and the data.
Interpretation is deliberately absent: classical facts and structured results only.
"""
from __future__ import annotations

import account
import ambiguity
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
    return _wrap(iso, la, lo, source, transits.transit_now(chart, iso, when_iso, charts, planets))


def transit_timeline(natal_iso="", lat=0.0, lon=0.0, start_date="", end_date="", planets="", include_moon=False,
                     token="", request=None) -> dict:
    chart, iso, la, lo, source = _chart(natal_iso, lat, lon, token, request)
    return _wrap(iso, la, lo, source, transits.timeline(chart, iso, start_date, end_date, planets, include_moon))


def moon_transit(natal_iso="", lat=0.0, lon=0.0, start_date="", days=30, token="", request=None) -> dict:
    import forecast
    chart, iso, la, lo, source = _chart(natal_iso, lat, lon, token, request)
    return _wrap(iso, la, lo, source, {"moon": forecast.moon_forecast(iso, la, lo, start_date, int(days))})


def transit_aspects(natal_iso="", lat=0.0, lon=0.0, when_iso="", orb=5.0, planets="", token="", request=None) -> dict:
    chart, iso, la, lo, source = _chart(natal_iso, lat, lon, token, request)
    return _wrap(iso, la, lo, source, transits.transit_aspects(chart, iso, when_iso, float(orb), planets))


def transit_dasha(natal_iso="", lat=0.0, lon=0.0, when_iso="", year_convention=engine.DEFAULT_DASHA_YEAR,
                  charts="D9", token="", request=None) -> dict:
    chart, iso, la, lo, source = _chart(natal_iso, lat, lon, token, request)
    return _wrap(iso, la, lo, source, transits.transit_dasha(chart, iso, when_iso, year_convention, charts), year_convention)


def saturn_cycles(natal_iso="", lat=0.0, lon=0.0, when_iso="", years_back=30.0, years_forward=35.0,
                  token="", request=None) -> dict:
    chart, iso, la, lo, source = _chart(natal_iso, lat, lon, token, request)
    return _wrap(iso, la, lo, source, transits.saturn_cycles(chart, iso, when_iso, float(years_back), float(years_forward)))


def eclipse_analysis(natal_iso="", lat=0.0, lon=0.0, start_date="", years=2.0, token="", request=None) -> dict:
    chart, iso, la, lo, source = _chart(natal_iso, lat, lon, token, request)
    return _wrap(iso, la, lo, source, transits.eclipse_analysis(chart, iso, start_date, float(years)))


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
