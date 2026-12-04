"""transits.py - Layer 1/2: transit calculations relative to the natal Lagna, natal Moon and divisional lagnas.

Facts only. Every planet row carries exact longitude, sign/degree, nakshatra/pada, motion, houses from
Lagna and Moon (and from the natal divisional lagnas asked for), aspects to natal planets and natal houses,
and the next sign ingress. Times are ISO strings in the birth timezone.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from vedic_mcp import core
from vedic_mcp import dasha
from vedic_mcp import divisional as dv
from vedic_mcp import engine
from vedic_mcp import forecast

PLANETS = engine.PLANETS
J2000 = forecast.J2000
MAX_ROWS = 400


# ----------------------------------------------------------------- time helpers
def birth_tz(birth_iso: str):
    return datetime.fromisoformat(birth_iso.replace("Z", "+00:00")).tzinfo


def to_jd(dt: datetime) -> float:
    return core._jd(dt.astimezone(timezone.utc))


def from_jd(jd: float, tz) -> datetime:
    return (J2000 + timedelta(days=jd - 2451545.0)).astimezone(tz)


def when_dt(value: str, tz) -> datetime:
    """Moment from '', 'YYYY-MM-DD' (start of day in tz) or an ISO instant."""
    value = (value or "").strip()
    if not value:
        return datetime.now(tz)
    if len(value) == 10:
        return datetime.fromisoformat(value).replace(tzinfo=tz)
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=tz)


def iso(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


# ------------------------------------------------------------------ the sky now
def sky(jd: float) -> dict:
    """All nine grahas with longitude, speed and motion at a Julian day (UT)."""
    out = {}
    for n in PLANETS:
        lon, sp = forecast._lon_speed(jd, n)
        p = core._place(lon, sp)
        p["speed_deg_per_day"] = round(sp, 5)
        out[n] = p
    return out


def next_sign_change(name: str, jd0: float, horizon_days: float) -> tuple | None:
    """First future moment the planet's sign changes: (jd, from_sign_index, to_sign_index)."""
    step = 0.25 if name == "Moon" else 1.0
    key = lambda j: int(forecast._lon_speed(j, name)[0] // 30)
    prev, j = key(jd0), jd0
    while j < jd0 + horizon_days:
        nj = j + step
        k = key(nj)
        if k != prev:
            a, b = j, nj
            for _ in range(28):
                m = (a + b) / 2
                if key(m) == prev:
                    a = m
                else:
                    b = m
            return b, prev, k
        j = nj
    return None


HORIZON = {"Sun": 40, "Moon": 4, "Mercury": 120, "Venus": 120, "Mars": 700, "Jupiter": 500, "Saturn": 1100,
           "Rahu": 700, "Ketu": 700}


def natal_refs(chart: dict, factors: list[int]) -> dict:
    ls = chart["lagna"]["sign_index"]
    ms = chart["planets"]["Moon"]["sign_index"]
    divs = {}
    for n in factors:
        if n == 1:
            continue
        divs[n] = dv.amsa(chart["lagna"]["longitude"], n)["sign_index"]
    return {"lagna": ls, "moon": ms, "div_lagna": divs}


def _row(name: str, p: dict, chart: dict, refs: dict, tz, jd: float, ingress: bool = True) -> dict:
    s = p["sign_index"]
    row = {"longitude": p["longitude"], "sign": p["sign"], "degree_in_sign": p["degree_in_sign"], "dms": p["dms"],
           "nakshatra": p["nakshatra"], "pada": p["pada"], "retrograde": p["retrograde"],
           "speed_deg_per_day": p["speed_deg_per_day"],
           "house_from_lagna": (s - refs["lagna"]) % 12 + 1, "house_from_moon": (s - refs["moon"]) % 12 + 1}
    if refs["div_lagna"]:
        rel = {}
        for n, dl in refs["div_lagna"].items():
            ds = dv.amsa(p["longitude"], n)["sign_index"]
            rel[f"D{n}"] = {"transit_sign_in_varga": dv.SIGNS[ds], "house_from_natal_varga_lagna": (ds - dl) % 12 + 1}
        row["relative_to_divisional"] = rel
    # conjunction with natal planets (same sign)
    row["conjunct_natal"] = [{"planet": q, "orb_deg": round(abs((p["longitude"] - chart["planets"][q]["longitude"] + 180) % 360 - 180), 3)}
                             for q in PLANETS if chart["planets"][q]["sign_index"] == s]
    # graha drishti of this transiting planet onto natal planets and natal houses (whole signs)
    drishti_houses, drishti_planets = [], []
    for k in engine.ASPECT_HOUSES[name]:
        ts = (s + k - 1) % 12
        drishti_houses.append({"house": (ts - refs["lagna"]) % 12 + 1, "sign": dv.SIGNS[ts], "by_house_count": k})
        for q in PLANETS:
            if chart["planets"][q]["sign_index"] == ts:
                drishti_planets.append({"planet": q, "by_house_count": k,
                                        "separation_deg": round(abs((p["longitude"] - chart["planets"][q]["longitude"] + 180) % 360 - 180), 2)})
    row["aspects_natal_houses"] = drishti_houses
    row["aspects_natal_planets"] = drishti_planets
    if ingress:
        nx = next_sign_change(name, jd, HORIZON[name])
        row["next_ingress"] = ({"time": iso(from_jd(nx[0], tz)), "to_sign": dv.SIGNS[nx[2]],
                                "house_from_lagna": (nx[2] - refs["lagna"]) % 12 + 1,
                                "house_from_moon": (nx[2] - refs["moon"]) % 12 + 1,
                                "retrograde_re_entry": nx[2] == (p["sign_index"] - 1) % 12} if nx else None)
    return row


def transit_now(chart: dict, birth_iso: str, when: str = "", charts: str = "D9,D10", planets: str = "") -> dict:
    tz = birth_tz(birth_iso)
    t = when_dt(when, tz)
    jd = to_jd(t)
    names = [x.strip().title() for x in planets.split(",") if x.strip()] or PLANETS
    for n in names:
        if n not in PLANETS:
            raise ValueError(f"unknown planet '{n}'")
    factors = dv.parse_charts(charts) if charts else []
    refs = natal_refs(chart, factors)
    s = sky(jd)
    return {"as_of": iso(t), "julian_day_ut": round(jd, 6),
            "natal_reference": {"lagna": dv.SIGNS[refs["lagna"]], "moon_sign": dv.SIGNS[refs["moon"]],
                                "divisional_lagnas": {f"D{n}": dv.SIGNS[v] for n, v in refs["div_lagna"].items()}},
            "transits": {n: _row(n, s[n], chart, refs, tz, jd) for n in names}}


# ----------------------------------------------------------------- aspects table
def transit_aspects(chart: dict, birth_iso: str, when: str = "", orb: float = 5.0, planets: str = "") -> dict:
    """Aspects (graha drishti by sign plus exact conjunction orbs) from transiting to natal planets."""
    tz = birth_tz(birth_iso)
    t = when_dt(when, tz)
    jd = to_jd(t)
    refs = natal_refs(chart, [])
    names = [x.strip().title() for x in planets.split(",") if x.strip()] or PLANETS
    s = sky(jd)
    rows = []
    for a in names:
        pa = s[a]
        for q in PLANETS:
            nq = chart["planets"][q]
            sep = (nq["longitude"] - pa["longitude"]) % 360
            house_count = int(((nq["sign_index"] - pa["sign_index"]) % 12) + 1)
            kinds = []
            if house_count == 1:
                kinds.append("conjunction")
            if house_count in engine.ASPECT_HOUSES[a] and house_count != 1:
                kinds.append(f"drishti ({house_count}th)")
            if not kinds:
                continue
            ang = min(sep, 360 - sep)
            rows.append({"transit_planet": a, "natal_planet": q, "kind": kinds, "angular_separation": round(ang, 3),
                         "within_orb": bool(ang <= orb or abs(ang - 180) <= orb and house_count == 7),
                         "transit_house_from_lagna": (pa["sign_index"] - refs["lagna"]) % 12 + 1,
                         "natal_house": nq["house"], "transit_retrograde": pa["retrograde"]})
    rows.sort(key=lambda r: (not r["within_orb"], r["angular_separation"]))
    return {"as_of": iso(t), "orb_degrees": orb,
            "note": "drishti is whole-sign; within_orb adds the exact angular closeness for conjunctions/oppositions",
            "aspects": rows[:MAX_ROWS]}


# ------------------------------------------------------------------- timeline
def timeline(chart: dict, birth_iso: str, start: str, end: str, planets: str = "", include_moon: bool = False) -> dict:
    """Ingresses, stations and planet-planet conjunctions between two dates, each with natal houses."""
    tz = birth_tz(birth_iso)
    s_dt = when_dt(start, tz)
    e_dt = when_dt(end, tz) if end else s_dt + timedelta(days=365)
    if e_dt <= s_dt:
        raise ValueError("end must be after start")
    if (e_dt - s_dt).days > 3660:
        raise ValueError("window is limited to 3660 days per call; call again for the next window")
    jd0, jd1 = to_jd(s_dt), to_jd(e_dt)
    refs = natal_refs(chart, [])
    names = [x.strip().title() for x in planets.split(",") if x.strip()] or [n for n in PLANETS if n != "Moon"]
    if include_moon and "Moon" not in names:
        names.append("Moon")
    ev = []
    for n in names:
        if n not in PLANETS:
            raise ValueError(f"unknown planet '{n}'")
        step = 0.25 if n == "Moon" else 1.0
        for j, a, b in forecast._scan(jd0, jd1, step, lambda j, n=n: int(forecast._lon_speed(j, n)[0] // 30)):
            ev.append((j, {"type": "ingress", "planet": n, "from_sign": dv.SIGNS[a], "to_sign": dv.SIGNS[b],
                           "house_from_lagna": (b - refs["lagna"]) % 12 + 1, "house_from_moon": (b - refs["moon"]) % 12 + 1,
                           "retrograde": forecast._lon_speed(j, n)[1] < 0}))
        if n in ("Sun", "Moon", "Rahu", "Ketu"):
            continue
        for j, a, b in forecast._scan(jd0, jd1, 1.0, lambda j, n=n: forecast._lon_speed(j, n)[1] < 0):
            lon, _ = forecast._lon_speed(j, n)
            pl = core._place(lon)
            ev.append((j, {"type": "station_retrograde" if b else "station_direct", "planet": n,
                           "at": f"{pl['sign']} {pl['dms']}", "nakshatra": pl["nakshatra"],
                           "house_from_lagna": (pl["sign_index"] - refs["lagna"]) % 12 + 1,
                           "house_from_moon": (pl["sign_index"] - refs["moon"]) % 12 + 1}))
    # conjunctions: sign-level meetings among the slow/medium planets
    slow = [n for n in names if n in ("Mars", "Jupiter", "Saturn", "Venus", "Mercury", "Sun")]
    for i, a in enumerate(slow):
        for b in slow[i + 1:]:
            # exact conjunction = the wrapped longitude difference crossing zero
            def diff(j, a=a, b=b):
                return (forecast._lon_speed(j, a)[0] - forecast._lon_speed(j, b)[0] + 180) % 360 - 180
            step = 1.0
            j, prev = jd0, diff(jd0)
            while j < jd1:
                nj = min(j + step, jd1)
                cur = diff(nj)
                if prev * cur < 0 and abs(prev) < 20 and abs(cur) < 20:
                    lo, hi = j, nj
                    for _ in range(26):
                        m = (lo + hi) / 2
                        if diff(m) * prev > 0:
                            lo = m
                        else:
                            hi = m
                    lon, _sp = forecast._lon_speed(hi, a)
                    pl = core._place(lon)
                    ev.append((hi, {"type": "conjunction", "planets": [a, b], "in_sign": pl["sign"],
                                    "degree_in_sign": pl["degree_in_sign"],
                                    "house_from_lagna": (pl["sign_index"] - refs["lagna"]) % 12 + 1,
                                    "house_from_moon": (pl["sign_index"] - refs["moon"]) % 12 + 1}))
                prev, j = cur, nj
    ev.sort(key=lambda x: x[0])
    rows = [{"time": iso(from_jd(j, tz)), **d} for j, d in ev]
    note = None
    if len(rows) > MAX_ROWS:
        rows, note = rows[:MAX_ROWS], f"showing the first {MAX_ROWS} events; narrow the window or the planet list"
    return {"window": {"from": iso(s_dt), "to": iso(e_dt)}, "events": rows, "truncated_note": note,
            "natal_reference": {"lagna": dv.SIGNS[refs["lagna"]], "moon_sign": dv.SIGNS[refs["moon"]]}}


# ---------------------------------------------------------------- saturn cycles
def _saturn_segments(jd0: float, jd1: float, tz) -> list[dict]:
    segs, j, prev = [], jd0, int(forecast._lon_speed(jd0, "Saturn")[0] // 30)
    start = jd0
    step = 5.0
    while j < jd1:
        nj = min(j + step, jd1)
        k = int(forecast._lon_speed(nj, "Saturn")[0] // 30)
        if k != prev:
            a, b = j, nj
            for _ in range(26):
                m = (a + b) / 2
                if int(forecast._lon_speed(m, "Saturn")[0] // 30) == prev:
                    a = m
                else:
                    b = m
            segs.append({"sign_index": prev, "from": start, "to": b})
            prev, start = k, b
        j = nj
    segs.append({"sign_index": prev, "from": start, "to": jd1})
    return segs


def saturn_cycles(chart: dict, birth_iso: str, when: str = "", years_back: float = 30, years_forward: float = 35) -> dict:
    """Sade Sati / Ashtama / Kantaka phases of Saturn from the natal Moon, Saturn return, sign-by-sign path."""
    tz = birth_tz(birth_iso)
    t = when_dt(when, tz)
    jd = to_jd(t)
    if not (0 <= years_back <= 90 and 0 < years_forward <= 90):
        raise ValueError("years_back must be 0-90 and years_forward 1-90")
    jd0, jd1 = jd - 365.25 * years_back, jd + 365.25 * years_forward
    moon_sign = chart["planets"]["Moon"]["sign_index"]
    lagna = chart["lagna"]["sign_index"]
    segs = _saturn_segments(jd0, jd1, tz)
    phase_of = {11: "sade_sati_rising (12th from Moon)", 0: "sade_sati_peak (over Moon)", 1: "sade_sati_setting (2nd from Moon)",
                3: "kantaka_shani (4th from Moon)", 7: "ashtama_shani (8th from Moon)"}
    rows = []
    for sg in segs:
        h_moon = (sg["sign_index"] - moon_sign) % 12
        rows.append({"saturn_in": dv.SIGNS[sg["sign_index"]], "from": iso(from_jd(sg["from"], tz)),
                     "to": iso(from_jd(sg["to"], tz)),
                     "house_from_moon": h_moon + 1, "house_from_lagna": (sg["sign_index"] - lagna) % 12 + 1,
                     "phase": phase_of.get(h_moon)})
    now = next(r for r in rows if r["from"] <= iso(t) <= r["to"])
    cur_lon, cur_sp = forecast._lon_speed(jd, "Saturn")
    natal_sat = chart["planets"]["Saturn"]["longitude"]
    # saturn returns: when transiting Saturn crosses the natal Saturn longitude
    returns, j = [], jd0
    diff = lambda x: (forecast._lon_speed(x, "Saturn")[0] - natal_sat + 180) % 360 - 180
    prev = diff(j)
    while j < jd1:
        nj = j + 5.0
        cur = diff(nj)
        if prev * cur < 0 and abs(prev) < 30 and abs(cur) < 30:
            a, b = j, nj
            for _ in range(26):
                m = (a + b) / 2
                if diff(m) * prev > 0:
                    a = m
                else:
                    b = m
            returns.append(iso(from_jd(b, tz)))
        prev, j = cur, nj
    return {"as_of": iso(t),
            "saturn_now": {"sign": core._place(cur_lon)["sign"], "retrograde": cur_sp < 0,
                           "house_from_moon": (int(cur_lon // 30) - moon_sign) % 12 + 1,
                           "house_from_lagna": (int(cur_lon // 30) - lagna) % 12 + 1},
            "natal_moon_sign": dv.SIGNS[moon_sign], "running_phase": now["phase"] or "none",
            "current_segment": now, "saturn_conjunct_natal_saturn_crossings": returns,
            "path": rows,
            "convention": "Sade Sati = Saturn in the 12th, 1st and 2nd signs from the natal Moon sign (whole-sign); "
                          "retrograde re-entries appear as separate path rows"}


# ------------------------------------------------------------------- eclipses
def eclipse_analysis(chart: dict, birth_iso: str, start: str = "", years: float = 2.0) -> dict:
    """Solar and lunar eclipses in a window with sidereal position, natal houses and natal contacts."""
    import swisseph as swe
    tz = birth_tz(birth_iso)
    s_dt = when_dt(start, tz)
    if not 0 < years <= 20:
        raise ValueError("years must be between 0 and 20")
    jd, jd_end = to_jd(s_dt), to_jd(s_dt) + 365.25 * years
    swe.set_sid_mode(swe.SIDM_LAHIRI)
    refs = natal_refs(chart, [])
    out = []
    def contacts(lon: float) -> list:
        res = []
        for q in PLANETS:
            d = abs((lon - chart["planets"][q]["longitude"] + 180) % 360 - 180)
            if d <= 5 or chart["planets"][q]["sign_index"] == int(lon // 30) and d <= 15:
                res.append({"planet": q, "orb_deg": round(d, 2)})
        return sorted(res, key=lambda r: r["orb_deg"])
    t = jd
    while t < jd_end:
        ret, tret = swe.sol_eclipse_when_glob(t, swe.FLG_MOSEPH, 0, False)
        if tret[0] >= jd_end or tret[0] <= 0:
            break
        out.append(("Solar", tret[0], ret)); t = tret[0] + 20
    t = jd
    while t < jd_end:
        ret, tret = swe.lun_eclipse_when(t, swe.FLG_MOSEPH, 0, False)
        if tret[0] >= jd_end or tret[0] <= 0:
            break
        out.append(("Lunar", tret[0], ret)); t = tret[0] + 20
    out.sort(key=lambda x: x[1])
    rows = []
    for kind, jdm, flag in out:
        lon_sun = forecast._lon_speed(jdm, "Sun")[0]
        lon = lon_sun if kind == "Solar" else (lon_sun + 180) % 360
        pl = core._place(lon)
        typ = ("total" if flag & swe.ECL_TOTAL else "annular" if flag & swe.ECL_ANNULAR else
               "hybrid" if flag & swe.ECL_ANNULAR_TOTAL else "partial" if flag & swe.ECL_PARTIAL else
               "penumbral" if flag & swe.ECL_PENUMBRAL else "eclipse")
        rows.append({"kind": kind, "type": typ, "maximum": iso(from_jd(jdm, tz)),
                     "eclipse_point": {"sign": pl["sign"], "degree_in_sign": pl["degree_in_sign"], "dms": pl["dms"],
                                       "nakshatra": pl["nakshatra"], "pada": pl["pada"]},
                     "house_from_lagna": (pl["sign_index"] - refs["lagna"]) % 12 + 1,
                     "house_from_moon": (pl["sign_index"] - refs["moon"]) % 12 + 1,
                     "natal_contacts": contacts(lon)})
    return {"window": {"from": iso(s_dt), "to": iso(from_jd(jd_end, tz))}, "eclipses": rows,
            "note": "global eclipses (visibility at the birth place is not computed). Eclipse point = Sun longitude "
                    "(solar) or the opposite point (lunar), sidereal Lahiri."}


# ------------------------------------------------------------- transit + dasha
def transit_dasha(chart: dict, birth_iso: str, when: str = "", convention: str = engine.DEFAULT_DASHA_YEAR,
                  charts: str = "D9") -> dict:
    """Where each running dasha lord sits natally and by transit, with the facts that connect them."""
    tz = birth_tz(birth_iso)
    t = when_dt(when, tz)
    d = dasha.vimshottari(chart, birth_iso, convention=convention, depth="maha", when_iso=iso(t))
    if not d["running"]:
        raise ValueError("date is outside the computed 120-year dasha range")
    jd = to_jd(t)
    refs = natal_refs(chart, dv.parse_charts(charts) if charts else [])
    s = sky(jd)
    lords = {}
    for level in ("mahadasha", "antardasha", "pratyantar"):
        lord = d["running"][level]["lord"]
        nat = chart["planets"][lord]
        tr = _row(lord, s[lord], chart, refs, tz, jd)
        lords[level] = {
            "lord": lord, "period": {"start": d["running"][level]["start"], "end": d["running"][level]["end"]},
            "natal": {"sign": nat["sign"], "house": nat["house"], "dignity": nat["dignity"],
                      "lord_of_houses": nat["lord_of_houses"], "retrograde": nat.get("retrograde"),
                      "combust": nat.get("combust"), "nakshatra": nat["nakshatra"]},
            "transit": {k: tr[k] for k in ("sign", "degree_in_sign", "retrograde", "house_from_lagna",
                                           "house_from_moon", "aspects_natal_planets", "conjunct_natal", "next_ingress")},
            "transit_returns_to_natal_sign": s[lord]["sign_index"] == nat["sign_index"],
            "transit_over_natal_house": nat["house"] == tr["house_from_lagna"],
        }
        if "relative_to_divisional" in tr:
            lords[level]["transit"]["relative_to_divisional"] = tr["relative_to_divisional"]
    slow = {}
    for n in ("Jupiter", "Saturn", "Rahu", "Ketu"):
        r = _row(n, s[n], chart, refs, tz, jd, ingress=False)
        slow[n] = {"sign": r["sign"], "house_from_lagna": r["house_from_lagna"], "house_from_moon": r["house_from_moon"],
                   "retrograde": r["retrograde"], "aspects_natal_houses": [a["house"] for a in r["aspects_natal_houses"]]}
    return {"as_of": iso(t), "running_path": d["running"]["path"], "dasha_lords": lords, "slow_planets": slow,
            "upcoming_dasha_changes": d["upcoming_transitions"],
            "dasha_year": d["conventions"]["year"]}
