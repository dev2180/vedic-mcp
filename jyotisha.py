"""jyotisha.py - Layer 3 orchestration: turns engine results into the tool payloads.

Each function returns a plain dict with a `meta` block (conventions, warnings) and the data.
Interpretation is deliberately absent: classical facts and structured results only.
"""
from __future__ import annotations

import account
import divisional as dv
import engine


def _chart(natal_iso, lat, lon, token, request):
    iso, la, lo, source = account.resolve_birth(natal_iso, lat, lon, token, request)
    return engine.natal(iso, la, lo), iso, la, lo, source


def divisional_charts(natal_iso="", lat=0.0, lon=0.0, charts="D1,D9,D10", token="", request=None) -> dict:
    chart, iso, la, lo, source = _chart(natal_iso, lat, lon, token, request)
    factors = dv.parse_charts(charts)
    divs = engine.divisional(chart, factors)
    return {"meta": engine.meta(iso, la, lo), "birth_source": source,
            "conventions": dv.CONVENTIONS,
            "d1_lagna": {"sign": chart["lagna"]["sign"], "dms": chart["lagna"]["dms"]},
            "charts": divs, "comparison": engine.comparison(divs)}


def planet_across_charts(planet: str, natal_iso="", lat=0.0, lon=0.0, charts="D1,D9,D10,D20,D60",
                         token="", request=None) -> dict:
    chart, iso, la, lo, source = _chart(natal_iso, lat, lon, token, request)
    return {"meta": engine.meta(iso, la, lo), "birth_source": source,
            **engine.cross_chart(chart, planet, dv.parse_charts(charts))}
