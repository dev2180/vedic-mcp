"""engine.py - Layer 1, the calculation engine. Astronomy and classical arithmetic only.

No interpretation lives here. Every public result carries a `meta` block (see meta()) that states
the Swiss Ephemeris version, ayanamsha, node type, house system, dasha-year convention, timezone,
birth coordinates and the calculation timestamp, so nothing is ever silently assumed.
"""
from __future__ import annotations

import copy
import functools
from datetime import datetime, timedelta, timezone

from vedic_mcp import core
from vedic_mcp import divisional as dv

SCHEMA = "vedic-mcp/1.0"
PLANETS = ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu"]
SIGN_LORD = ["Mars", "Venus", "Mercury", "Moon", "Sun", "Mercury", "Venus", "Mars",
             "Jupiter", "Saturn", "Saturn", "Jupiter"]
EXALT = {"Sun": (0, 10.0), "Moon": (1, 3.0), "Mars": (9, 28.0), "Mercury": (5, 15.0),
         "Jupiter": (3, 5.0), "Venus": (11, 27.0), "Saturn": (6, 20.0)}
OWN = {"Sun": [4], "Moon": [3], "Mars": [0, 7], "Mercury": [2, 5], "Jupiter": [8, 11],
       "Venus": [1, 6], "Saturn": [9, 10]}
MOOLATRIKONA = {"Sun": (4, 0, 20), "Moon": (1, 4, 20), "Mars": (0, 0, 12), "Mercury": (5, 16, 20),
                "Jupiter": (8, 0, 10), "Venus": (6, 0, 15), "Saturn": (10, 0, 20)}
FRIENDS = {"Sun": ("Moon", "Mars", "Jupiter"), "Moon": ("Sun", "Mercury"), "Mars": ("Sun", "Moon", "Jupiter"),
           "Mercury": ("Sun", "Venus"), "Jupiter": ("Sun", "Moon", "Mars"), "Venus": ("Mercury", "Saturn"),
           "Saturn": ("Mercury", "Venus")}
ENEMIES = {"Sun": ("Venus", "Saturn"), "Moon": (), "Mars": ("Mercury",), "Mercury": ("Moon",),
           "Jupiter": ("Mercury", "Venus"), "Venus": ("Sun", "Moon"), "Saturn": ("Sun", "Moon", "Mars")}
# graha drishti: houses counted from the planet (7th for all). Nodal 5/9 follows the common convention.
ASPECT_HOUSES = {p: [7] for p in PLANETS}
ASPECT_HOUSES.update({"Mars": [4, 7, 8], "Jupiter": [5, 7, 9], "Saturn": [3, 7, 10],
                      "Rahu": [5, 7, 9], "Ketu": [5, 7, 9]})
COMBUST_ORB = {"Moon": 12.0, "Mars": 17.0, "Mercury": 14.0, "Jupiter": 11.0, "Venus": 10.0, "Saturn": 15.0}
COMBUST_ORB_RETRO = {"Mercury": 12.0, "Venus": 8.0}
CAZIMI_ORB = 17 / 60  # 17 arc-minutes
DASHA_YEAR_CONVENTIONS = {"julian_365.25": 365.25, "savana_360": 360.0,
                          "sidereal_365.25636": 365.25636, "gregorian_365.2425": 365.2425}
DEFAULT_DASHA_YEAR = "julian_365.25"


def swe_version() -> str:
    try:
        import swisseph as swe
        return str(swe.version)
    except Exception:  # noqa: BLE001
        return "unavailable"


def meta(birth_iso: str | None = None, lat: float | None = None, lon: float | None = None,
         dasha_year: str = DEFAULT_DASHA_YEAR, extra_warnings: list | None = None) -> dict:
    """The transparency block attached to every result."""
    m = {
        "schema": SCHEMA,
        "swiss_ephemeris_version": swe_version(),
        "ephemeris": "Moshier (built into pyswisseph; no .se1 files). Planets about 1 arcsec, Moon about 3 arcsec",
        "ayanamsha": "Lahiri (Chitrapaksha)",
        "nodes": "mean",
        "house_system": "whole-sign",
        "dasha_year": {"name": dasha_year, "days": DASHA_YEAR_CONVENTIONS[dasha_year]},
        "divisional_scheme": dv.CONVENTIONS["scheme"],
        "calculated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "warnings": list(extra_warnings or []),
    }
    if birth_iso is not None:
        dt = datetime.fromisoformat(birth_iso.replace("Z", "+00:00"))
        m["birth"] = {"datetime": birth_iso, "timezone_offset": dt.strftime("%z")[:3] + ":" + dt.strftime("%z")[3:],
                      "latitude": lat, "longitude": lon}
    return m


# --------------------------------------------------------------- validation
def check_birth(birth_iso: str, lat: float, lon: float) -> tuple[str, float, float]:
    if not birth_iso or not str(birth_iso).strip():
        raise ValueError("birth datetime is required (or sign in and use save_profile)")
    core._parse_dt(birth_iso)  # raises a clear error if the UTC offset is missing
    lat, lon = float(lat), float(lon)
    if not -90 <= lat <= 90:
        raise ValueError("latitude must be between -90 and 90")
    if not -180 <= lon <= 180:
        raise ValueError("longitude must be between -180 and 180")
    return birth_iso.strip(), lat, lon


# ------------------------------------------------------------------ dignity
def dignity(planet: str, sign: int, degree: float | None = None) -> str | None:
    """Sign-level dignity; moolatrikona only when the degree is known (D1)."""
    if planet not in EXALT:
        return None  # Rahu/Ketu dignity is convention-dependent, so it is not guessed
    if sign == EXALT[planet][0]:
        return "exalted"
    if sign == (EXALT[planet][0] + 6) % 12:
        return "debilitated"
    mt = MOOLATRIKONA[planet]
    if degree is not None and sign == mt[0] and mt[1] <= degree < mt[2]:
        return "moolatrikona"
    if sign in OWN[planet]:
        return "own"
    lord = SIGN_LORD[sign]
    if lord in FRIENDS[planet]:
        return "friend"
    if lord in ENEMIES[planet]:
        return "enemy"
    return "neutral"


def _combustion(planets: dict) -> None:
    sun = planets["Sun"]["longitude"]
    for name, p in planets.items():
        if name not in COMBUST_ORB:
            p["combust"] = False
            continue
        dist = abs((p["longitude"] - sun + 180) % 360 - 180)
        orb = COMBUST_ORB_RETRO.get(name, COMBUST_ORB[name]) if p.get("retrograde") else COMBUST_ORB[name]
        p["sun_distance"] = round(dist, 4)
        p["combust"] = dist <= orb
        p["cazimi"] = dist <= CAZIMI_ORB


# -------------------------------------------------------------- natal chart
@functools.lru_cache(maxsize=256)
def _natal_cached(birth_iso: str, lat: float, lon: float) -> dict:
    dt = core._parse_dt(birth_iso)
    jd = core._jd(dt)
    planets = core._planets(jd)
    lagna = core._lagna(jd, lat, lon)
    ls = lagna["sign_index"]
    for name, p in planets.items():
        p["house"] = (p["sign_index"] - ls) % 12 + 1
        p["dignity"] = dignity(name, p["sign_index"], p["degree_in_sign"])
        p["lord_of_houses"] = [h + 1 for h in range(12) if SIGN_LORD[(ls + h) % 12] == name]
    _combustion(planets)
    houses = []
    for h in range(12):
        sign = (ls + h) % 12
        lord = SIGN_LORD[sign]
        houses.append({"house": h + 1, "sign": core.SIGNS[sign], "sign_index": sign, "lord": lord,
                       "lord_in_house": planets[lord]["house"],
                       "occupants": [n for n in PLANETS if planets[n]["house"] == h + 1]})
    return {"julian_day_ut": round(jd, 6), "lagna": lagna, "planets": planets, "houses": houses,
            "ayanamsha_degrees": _ayanamsha(jd)}


def _ayanamsha(jd: float) -> float:
    import swisseph as swe
    swe.set_sid_mode(swe.SIDM_LAHIRI)
    return round(swe.get_ayanamsa_ut(jd), 6)


def natal(birth_iso: str, lat: float, lon: float) -> dict:
    """Cached D1 chart (a private copy: safe to modify)."""
    birth_iso, lat, lon = check_birth(birth_iso, lat, lon)
    return copy.deepcopy(_natal_cached(birth_iso, lat, lon))


def aspects(chart: dict) -> dict:
    """Graha drishti by whole signs. Returns per planet the houses and grahas it aspects and receives."""
    planets, ls = chart["planets"], chart["lagna"]["sign_index"]
    out = {n: {"aspects_houses": [], "aspects_planets": [], "aspected_by": []} for n in PLANETS}
    for a in PLANETS:
        for k in ASPECT_HOUSES[a]:
            target_sign = (planets[a]["sign_index"] + k - 1) % 12
            out[a]["aspects_houses"].append((target_sign - ls) % 12 + 1)
            for b in PLANETS:
                if b != a and planets[b]["sign_index"] == target_sign:
                    out[a]["aspects_planets"].append({"planet": b, "by_house_count": k})
                    out[b]["aspected_by"].append({"planet": a, "by_house_count": k})
    return out


# -------------------------------------------------------- divisional charts
def _vargottama(d1_sign: int, d9_sign: int) -> bool:
    return d1_sign == d9_sign


def divisional(chart: dict, factors: list[int]) -> dict:
    """Build Dn charts from a natal chart: divisional lagna, planets with sign/house/dignity."""
    out = {}
    for n in factors:
        la = dv.amsa(chart["lagna"]["longitude"], n)
        ls = la["sign_index"]
        pl = {}
        for name in PLANETS:
            p = chart["planets"][name]
            a = dv.amsa(p["longitude"], n)
            s = a["sign_index"]
            row = {"sign": dv.SIGNS[s], "sign_index": s, "house": (s - ls) % 12 + 1, "amsa": a["amsa"],
                   "position_in_amsa": a["position_in_amsa"], "dignity": dignity(name, s),
                   "same_sign_as_d1": s == p["sign_index"]}
            if "ruler" in a:
                row["amsa_ruler"] = a["ruler"]
            if n in (1, 9):
                dl = dv.div_longitude(p["longitude"], n)
                nak = core._place(dl)
                row["nakshatra"], row["pada"] = nak["nakshatra"], nak["pada"]
            pl[name] = row
        out[f"D{n}"] = {
            "name": dv.NAMES[n], "topic": dv.TOPIC[n],
            "lagna": {"sign": dv.SIGNS[ls], "sign_index": ls, "amsa": la["amsa"]},
            "planets": pl,
            "houses": [{"house": h + 1, "sign": dv.SIGNS[(ls + h) % 12],
                        "occupants": [x for x in PLANETS if pl[x]["house"] == h + 1]} for h in range(12)],
        }
    return out


def cross_chart(chart: dict, planet: str, factors: list[int]) -> dict:
    """One graha across several vargas, with dignity and sign comparisons against D1."""
    planet = planet.strip().capitalize()
    if planet not in PLANETS:
        raise ValueError(f"unknown planet '{planet}'; use one of: " + ", ".join(PLANETS))
    divs = divisional(chart, factors)
    p1 = chart["planets"][planet]
    rows, dignities = [], []
    for key, d in divs.items():
        p = d["planets"][planet]
        rows.append({"chart": key, "sign": p["sign"], "house": p["house"], "dignity": p["dignity"],
                     "same_sign_as_d1": p["same_sign_as_d1"]})
        dignities.append(p["dignity"])
    strong = {"exalted", "moolatrikona", "own"}
    return {"planet": planet, "d1": {"sign": p1["sign"], "house": p1["house"], "dignity": p1["dignity"],
                                     "longitude": p1["longitude"], "retrograde": p1.get("retrograde")},
            "across_charts": rows,
            "summary": {"charts_in_own_or_exalted": [r["chart"] for r in rows if r["dignity"] in strong],
                        "charts_debilitated": [r["chart"] for r in rows if r["dignity"] == "debilitated"],
                        "charts_with_d1_sign": [r["chart"] for r in rows if r["same_sign_as_d1"]],
                        "vargottama_d9": any(r["chart"] == "D9" and r["same_sign_as_d1"] for r in rows)}}


def comparison(divs: dict) -> dict:
    """Planet-by-planet sign across the built charts, for quick cross-chart reading."""
    return {n: {k: d["planets"][n]["sign"] for k, d in divs.items()} for n in PLANETS}
