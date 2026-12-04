"""forecast.py - future transit maths: Moon timeline, ingresses/stations, snapshots, dashas.

Pure functions returning plain dicts (the MCP layer wraps them in the status envelope).
All times are reported in IST. Sidereal Lahiri, mean node, Moshier ephemeris (same as core).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from vedic_mcp import chart
from vedic_mcp import core

IST = chart.IST
MAX_EVENTS = 500
J2000 = datetime(2000, 1, 1, 12, tzinfo=timezone.utc)
NAK_SPAN = 360 / 27
TITHIS = ["Pratipada", "Dwitiya", "Tritiya", "Chaturthi", "Panchami", "Shashthi", "Saptami",
          "Ashtami", "Navami", "Dashami", "Ekadashi", "Dwadashi", "Trayodashi", "Chaturdashi"]
DEFAULT_PLANETS = ["Sun", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu"]


# ------------------------------------------------------------ helpers
def _start(value: str) -> datetime:
    """Start of the given IST day (or now when empty). Accepts YYYY-MM-DD or ISO with offset."""
    value = (value or "").strip()
    if not value:
        return datetime.now(IST).replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
    if len(value) == 10:
        value += "T00:00:00+05:30"
    return core._parse_dt(value)


def _jd_to_ist(jd: float) -> datetime:
    return (J2000 + timedelta(days=jd - 2451545.0)).astimezone(IST)


def _fmt(jd: float) -> str:
    return _jd_to_ist(jd).strftime("%Y-%m-%d %H:%M")


def _lon_speed(jd: float, name: str) -> tuple[float, float]:
    import swisseph as swe
    swe.set_sid_mode(swe.SIDM_LAHIRI)
    if name == "Ketu":
        lon, sp = _lon_speed(jd, "Rahu")
        return (lon + 180) % 360, sp
    pos, _ = swe.calc_ut(jd, getattr(swe, core.PLANET_IDS[name]),
                         swe.FLG_MOSEPH | swe.FLG_SIDEREAL | swe.FLG_SPEED)
    sp = -abs(pos[3]) if name == "Rahu" else pos[3]
    return pos[0] % 360, sp


def _scan(jd0: float, jd1: float, step: float, key) -> list:
    """Find every change of key(jd) in [jd0, jd1]; refine each to ~1 second by bisection."""
    out, j, prev = [], jd0, key(jd0)
    while j < jd1:
        nj = min(j + step, jd1)
        k = key(nj)
        if k != prev:
            a, b = j, nj
            for _ in range(26):
                m = (a + b) / 2
                if key(m) == prev:
                    a = m
                else:
                    b = m
            out.append((b, prev, k))
            prev = k
        j = nj
    return out


def _natal(natal_iso: str, lat: float, lon: float) -> dict:
    birth = core._parse_dt(natal_iso)
    jd = core._jd(birth)
    pl = core._planets(jd)
    lg = core._lagna(jd, lat, lon)
    return {"birth": birth, "lagna": lg["sign_index"], "moon_sign": pl["Moon"]["sign_index"],
            "moon_lon": pl["Moon"]["longitude"]}


def _h(sign: int, ref: int) -> int:
    return (sign - ref) % 12 + 1


def _tithi_name(t: int) -> str:
    n = t % 15
    name = ("Purnima" if t == 14 else "Amavasya") if n == 14 else TITHIS[n]
    return f"{'Shukla' if t < 15 else 'Krishna'} {name}"


def _window(start_date: str, days: int, max_days: int) -> tuple[datetime, float, float, int]:
    days = int(days)
    if days < 1:
        raise ValueError("days must be >= 1")
    if days > max_days:
        raise ValueError(f"days is limited to {max_days} for this tool; call it again for the next window")
    s = _start(start_date)
    jd0 = core._jd(s)
    return s, jd0, jd0 + days, days


# --------------------------------------------------------------- Moon
def moon_forecast(natal_iso: str, lat: float, lon: float, start_date: str = "", days: int = 30) -> dict:
    s, jd0, jd1, days = _window(start_date, days, 366)
    nat = _natal(natal_iso, lat, lon)

    def moon(j):
        return _lon_speed(j, "Moon")[0]

    def sun(j):
        return _lon_speed(j, "Sun")[0]

    step = 1 / 24
    ev = []
    for j, a, b in _scan(jd0, jd1, step, lambda j: int(moon(j) // 30)):
        ev.append((j, {"type": "moon_sign_ingress", "to_sign": core.SIGNS[b],
                       "house_from_lagna": _h(b, nat["lagna"]),
                       "house_from_natal_moon": _h(b, nat["moon_sign"])}))
    for j, a, b in _scan(jd0, jd1, step, lambda j: int(moon(j) // NAK_SPAN)):
        ev.append((j, {"type": "moon_nakshatra_change", "nakshatra": core.NAKSHATRAS[b],
                       "nakshatra_lord": chart.DASHA_ORDER[b % 9],
                       "moon_sign": core.SIGNS[int(moon(j) // 30)]}))
    for j, a, b in _scan(jd0, jd1, step, lambda j: int(((moon(j) - sun(j)) % 360) // 12)):
        d = {"type": "tithi_change", "tithi": _tithi_name(b)}
        if b == 0:
            d["note"] = "NEW MOON (Amavasya ends)"
        elif b == 15:
            d["note"] = "FULL MOON (Purnima ends)"
        ev.append((j, d))
    ev.sort(key=lambda x: x[0])
    truncated = len(ev) > MAX_EVENTS
    events = [{"time_ist": _fmt(j), **d} for j, d in ev[:MAX_EVENTS]]

    # Moon sign stays: contiguous stretches, easiest for answering "where is the Moon on date X"
    sign_changes = [(j, d) for j, d in ev if d["type"] == "moon_sign_ingress"]
    cur = int(moon(jd0) // 30)
    stays, t0 = [], jd0
    for j, d in sign_changes:
        stays.append((t0, j, cur))
        t0, cur = j, core.SIGNS.index(d["to_sign"])
    stays.append((t0, jd1, cur))
    sign_stays = [{"sign": core.SIGNS[sg], "from_ist": _fmt(a), "to_ist": _fmt(b),
                   "house_from_lagna": _h(sg, nat["lagna"]),
                   "house_from_natal_moon": _h(sg, nat["moon_sign"])} for a, b, sg in stays]
    now = core._place(moon(jd0))
    return {"window_ist": f"{_fmt(jd0)} to {_fmt(jd1)}", "days": days,
            "moon_at_start": {"sign": now["sign"], "dms": now["dms"], "nakshatra": now["nakshatra"],
                              "pada": now["pada"], "house_from_lagna": _h(now["sign_index"], nat["lagna"])},
            "sign_stays": sign_stays, "events": events, "truncated": truncated,
            "note": "Times in IST. Houses are whole-sign from your natal lagna and from your natal Moon."}


# ---------------------------------------------------- slow planets etc.
def transit_events(natal_iso: str, lat: float, lon: float, start_date: str = "", days: int = 365,
                   planets: str = "") -> dict:
    s, jd0, jd1, days = _window(start_date, days, 3660)
    nat = _natal(natal_iso, lat, lon)
    names = [p.strip().title() for p in planets.split(",") if p.strip()] or DEFAULT_PLANETS
    skipped = [n for n in names if n not in core.PLANET_IDS and n != "Ketu" or n == "Moon"]
    names = [n for n in names if n not in skipped]
    ev = []
    for name in names:
        for j, a, b in _scan(jd0, jd1, 1.0, lambda j, n=name: int(_lon_speed(j, n)[0] // 30)):
            ev.append((j, {"planet": name, "type": "sign_ingress", "to_sign": core.SIGNS[b],
                           "from_sign": core.SIGNS[a], "house_from_lagna": _h(b, nat["lagna"]),
                           "house_from_natal_moon": _h(b, nat["moon_sign"]),
                           "retrograde": _lon_speed(j, name)[1] < 0}))
        if name in ("Rahu", "Ketu"):
            continue
        for j, a, b in _scan(jd0, jd1, 1.0, lambda j, n=name: _lon_speed(j, n)[1] < 0):
            lon_now = core._place(_lon_speed(j, name)[0])
            ev.append((j, {"planet": name, "type": "station_retrograde" if b else "station_direct",
                           "at": f"{lon_now['sign']} {lon_now['dms']}",
                           "house_from_lagna": _h(lon_now["sign_index"], nat["lagna"])}))
    ev.sort(key=lambda x: x[0])
    return {"window_ist": f"{_fmt(jd0)} to {_fmt(jd1)}", "days": days, "planets": names,
            "skipped": skipped, "events": [{"time_ist": _fmt(j), **d} for j, d in ev[:MAX_EVENTS]],
            "truncated": len(ev) > MAX_EVENTS,
            "note": "Moon is excluded here; use moon_forecast. Times in IST."}


def transit_series(natal_iso: str, lat: float, lon: float, start_date: str = "", days: int = 90,
                   step_days: int = 7) -> dict:
    step_days = max(1, int(step_days))
    s, jd0, _, days = _window(start_date, days, 3660)
    if days / step_days > 400:
        raise ValueError("too many rows (max 400): raise step_days or shorten days")
    nat = _natal(natal_iso, lat, lon)
    rows = []
    for i in range(0, days + 1, step_days):
        jd = jd0 + i + 0.5 - 5.5 / 24  # 12:00 IST of each sampled day
        row = {"date": _jd_to_ist(jd).strftime("%Y-%m-%d")}
        for name in chart.ORDER:
            lon_, sp = _lon_speed(jd, name)
            p = core._place(lon_)
            txt = f"{p['sign'][:3]} {p['degree_in_sign']:.1f} H{_h(p['sign_index'], nat['lagna'])}"
            if name == "Moon":
                txt += f" {p['nakshatra']}"
            if sp < 0 and name not in ("Rahu", "Ketu"):
                txt += " R"
            row[name] = txt
        rows.append(row)
    return {"legend": "Sign degree-in-sign House-from-natal-lagna [nakshatra for Moon] [R=retrograde]; "
                      "sampled at 12:00 IST", "rows": rows}


# ------------------------------------------------------------- dashas
def dasha_timeline(natal_iso: str, start_date: str = "", years: float = 5) -> dict:
    years = float(years)
    if not 0 < years <= 120:
        raise ValueError("years must be between 0 and 120")
    s = _start(start_date)
    e = s + chart.YEAR * years
    birth = core._parse_dt(natal_iso)
    moon_lon = core._planets(core._jd(birth))["Moon"]["longitude"]
    idx = int(moon_lon // NAK_SPAN) % 9
    frac = (moon_lon % NAK_SPAN) / NAK_SPAN
    t = birth - chart.YEAR * (chart.DASHA_YEARS[chart.DASHA_ORDER[idx]] * frac)
    ist = lambda d: d.astimezone(IST).strftime("%Y-%m-%d")
    out = []
    for i in range(27):
        lord = chart.DASHA_ORDER[(idx + i) % 9]
        length = chart.YEAR * chart.DASHA_YEARS[lord]
        t0, t1 = t, t + length
        t = t1
        if t1 <= s:
            continue
        if t0 >= e:
            break
        md = {"mahadasha": lord, "start": ist(t0), "end": ist(t1), "antardashas": []}
        for l2, a0, a1 in chart._subperiods(lord, t0, length):
            if a1 <= s or a0 >= e:
                continue
            ad = {"lord": l2, "start": ist(a0), "end": ist(a1)}
            if years <= 1:
                ad["pratyantars"] = [{"lord": l3, "start": ist(p0), "end": ist(p1)}
                                     for l3, p0, p1 in chart._subperiods(l2, a0, a1 - a0)
                                     if p1 > s and p0 < e]
            md["antardashas"].append(ad)
        out.append(md)
    return {"system": "Vimshottari", "window": f"{ist(s)} to {ist(e)}", "periods": out,
            "note": "365.25-day years. Pratyantar level is included when years <= 1."}
