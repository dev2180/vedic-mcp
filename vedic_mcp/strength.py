"""strength.py - Shadbala, Ishta/Kashta Phala, Bhava-free planetary strength facts (Layer 1).

Classical Parashari formulas (BPHS ch. 27), seven planets Sun..Saturn, results in virupas (60 virupas = 1 rupa).
Every component is returned so an AI can show its working. Conventions that differ between software are listed in
`conventions`; nothing here is an interpretation.
"""
from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone

import swisseph as swe

from vedic_mcp import core
from vedic_mcp import divisional as dv
from vedic_mcp import engine
from vedic_mcp import transits

REAL = ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"]
REQUIRED = {"Sun": 5.0, "Moon": 6.0, "Mars": 5.0, "Mercury": 7.0, "Jupiter": 6.5, "Venus": 5.5, "Saturn": 5.0}  # rupas
NAISARGIKA = {"Sun": 60.0, "Moon": 51.43, "Venus": 42.85, "Jupiter": 34.28, "Mercury": 25.71, "Mars": 17.14, "Saturn": 8.57}
BENEFICS = ("Jupiter", "Venus", "Mercury", "Moon")
MALEFICS = ("Sun", "Mars", "Saturn")
VARA_LORD = ["Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Sun"]      # Monday=0
CHALDEAN = ["Saturn", "Jupiter", "Mars", "Sun", "Venus", "Mercury", "Moon"]
SAPTA = (1, 2, 3, 7, 9, 12, 30)
# Standish mean heliocentric longitudes (deg) at J2000 and per Julian century
MEAN_L = {"Mercury": (252.25032350, 149472.67411175), "Venus": (181.97909950, 58517.81538729),
          "Earth": (100.46457166, 35999.37244981), "Mars": (355.44656795, 19140.30268499),
          "Jupiter": (34.39644051, 3034.74612775), "Saturn": (49.95424423, 1222.49362201)}
PLANET_IDS = {"Sun": swe.SUN, "Moon": swe.MOON, "Mars": swe.MARS, "Mercury": swe.MERCURY, "Jupiter": swe.JUPITER,
              "Venus": swe.VENUS, "Saturn": swe.SATURN}
CONVENTIONS = {
    "formulas": "Parashari (BPHS) Shadbala; required minimums Sun 5, Moon 6, Mars 5, Mercury 7, Jupiter 6.5, Venus 5.5, Saturn 5 rupas",
    "dig_bala": "uses the Lagna and the Placidus Midheaven (sidereal) as the 1st and 10th cusps; 7th and 4th are their opposites",
    "kala_bala": "sunrise/sunset from Swiss Ephemeris (upper limb, standard refraction); vara is sunrise-based; abda and masa lords are the "
                 "weekday lords of the last Mesha sankranti and the last sankranti into the current sign",
    "cheshta_bala": "Sun = ayana bala, Moon = paksha bala; Mars..Saturn from the cheshta kendra using Standish mean longitudes",
    "drik_bala": "aspect strength by angular separation with 60-virupa special aspects (Mars 4/8, Jupiter 5/9, Saturn 3/10); "
                 "benefics Jupiter, Venus, Mercury and the waxing Moon, malefics Sun, Mars, Saturn, waning Moon",
    "yuddha_bala": "not computed (planetary war); a warning is given when two of Mars..Saturn are within 1 degree",
    "known_variation": "other software differs in cheshta and drik details and some do not wrap angles above 180 degrees "
                       "(for example PyJHora 5.0.6 computes dig bala as |cusp - longitude|/3, which can exceed the 60-virupa maximum), "
                       "so totals and ratios can differ noticeably from this textbook implementation",
}


# ---------------------------------------------------------------- helpers
def _ang(a: float) -> float:
    return a % 360


def _diff(a: float, b: float) -> float:
    """Smallest angle between two longitudes (0..180)."""
    d = abs(_ang(a) - _ang(b)) % 360
    return 360 - d if d > 180 else d


def _relation(p: str, lord: str, chart: dict) -> str:
    """Compound (panchadha) friendship of p towards lord, using D1 positions for the temporary part."""
    nat = "friend" if lord in engine.FRIENDS[p] else "enemy" if lord in engine.ENEMIES[p] else "neutral"
    ps, ls = chart["planets"][p]["sign_index"], chart["planets"][lord]["sign_index"]
    tmp = "friend" if ((ls - ps) % 12 + 1) in (2, 3, 4, 10, 11, 12) else "enemy"
    table = {("friend", "friend"): "adhimitra", ("friend", "enemy"): "sama", ("neutral", "friend"): "mitra",
             ("neutral", "enemy"): "shatru", ("enemy", "friend"): "sama", ("enemy", "enemy"): "adhishatru"}
    return table[(nat, tmp)]


SAPTA_POINTS = {"moolatrikona": 45.0, "own": 30.0, "adhimitra": 22.5, "mitra": 15.0, "sama": 7.5, "shatru": 3.75,
                "adhishatru": 1.875}


def _in_moola(p: str, sign: int, deg: float) -> bool:
    s, a, b = engine.MOOLATRIKONA[p]
    return sign == s and a <= deg < b


def _times(jd_birth: float, lat: float, lon: float, tz) -> dict:
    """Sunrise/sunset around the birth moment and the sunrise-based weekday."""
    local = transits.from_jd(jd_birth, tz)
    midnight = local.replace(hour=0, minute=0, second=0, microsecond=0)

    def event(start_dt: datetime, kind: int) -> float:
        jd0 = transits.to_jd(start_dt)
        res, tret = swe.rise_trans(jd0, swe.SUN, kind, (lon, lat, 0.0), 1013.25, 15.0, swe.FLG_MOSEPH)
        if res != 0:
            raise ValueError("sun does not rise/set at this latitude on this date; Kala bala needs sunrise")
        return tret[0]

    rise_today = event(midnight, swe.CALC_RISE)
    if jd_birth < rise_today:                       # before sunrise: the Vedic day began yesterday
        day_start = midnight - timedelta(days=1)
        rise = event(day_start, swe.CALC_RISE)
    else:
        day_start = midnight
        rise = rise_today
    sunset = event(transits.from_jd(rise, tz), swe.CALC_SET)
    next_rise = event(transits.from_jd(rise, tz) + timedelta(hours=14), swe.CALC_RISE)
    if next_rise <= sunset:
        next_rise = event(transits.from_jd(sunset, tz), swe.CALC_RISE)
    return {"rise": rise, "set": sunset, "next_rise": next_rise, "vara_date": day_start.date(),
            "weekday": day_start.weekday()}


def _last_sankranti(jd: float, sign_filter: int | None = None) -> float:
    """Julian day of the last time the sidereal Sun entered a sign (or a given sign) before jd."""
    from vedic_mcp import forecast
    cur = int(forecast._lon_speed(jd, "Sun")[0] // 30)
    target = cur if sign_filter is None else sign_filter
    j = jd
    while int(forecast._lon_speed(j, "Sun")[0] // 30) != (target - 1) % 12:
        j -= 1.0
        if jd - j > 400:
            break
    a, b = j, j + 1.0
    for _ in range(28):
        m = (a + b) / 2
        if int(forecast._lon_speed(m, "Sun")[0] // 30) == (target - 1) % 12:
            a = m
        else:
            b = m
    return b


def _weekday_lord(jd: float, tz) -> str:
    return VARA_LORD[transits.from_jd(jd, tz).weekday()]


# ------------------------------------------------------------- components
def sthana(chart: dict) -> dict:
    out = {}
    P = chart["planets"]
    for n in REAL:
        p = P[n]
        # uchcha
        ex_s, ex_d = engine.EXALT[n]
        deb = _ang(ex_s * 30 + ex_d + 180)
        d = _diff(p["longitude"], deb)
        uchcha = d / 3
        # saptavargaja
        det = {}
        for v in SAPTA:
            vs = dv.amsa(p["longitude"], v)["sign_index"] if v != 1 else p["sign_index"]
            lord = engine.SIGN_LORD[vs]
            if lord == n:
                kind = "moolatrikona" if v == 1 and _in_moola(n, vs, p["degree_in_sign"]) else "own"
            else:
                kind = _relation(n, lord, chart)
            det[f"D{v}"] = {"sign": dv.SIGNS[vs], "state": kind, "virupas": SAPTA_POINTS[kind]}
        sapta = sum(x["virupas"] for x in det.values())
        # ojayugma
        rasi_even = p["sign_index"] % 2 == 1
        nav = dv.amsa(p["longitude"], 9)["sign_index"]
        nav_even = nav % 2 == 1
        if n in ("Moon", "Venus"):
            oj = (15 if rasi_even else 0) + (15 if nav_even else 0)
        else:
            oj = (15 if not rasi_even else 0) + (15 if not nav_even else 0)
        # kendradi
        h = p["house"]
        ken = 60 if h in (1, 4, 7, 10) else 30 if h in (2, 5, 8, 11) else 15
        # drekkana
        dk = int(p["degree_in_sign"] // 10)  # 0,1,2
        dre = 15 if ((n in ("Sun", "Mars", "Jupiter") and dk == 0) or (n in ("Mercury", "Saturn") and dk == 1)
                     or (n in ("Moon", "Venus") and dk == 2)) else 0
        out[n] = {"uchcha": round(uchcha, 2), "saptavargaja": round(sapta, 2), "saptavargaja_detail": det,
                  "ojayugma": oj, "kendradi": ken, "drekkana": dre,
                  "total": round(uchcha + sapta + oj + ken + dre, 2)}
    return out


def dig(chart: dict, birth_iso: str, lat: float, lon: float) -> dict:
    jd = chart["julian_day_ut"]
    swe.set_sid_mode(swe.SIDM_LAHIRI)
    try:
        _, ascmc = swe.houses_ex(jd, lat, lon, b"P", swe.FLG_SIDEREAL | swe.FLG_MOSEPH)
    except swe.Error:                       # Placidus is undefined beyond the polar circles; Asc/MC are the same in Porphyry
        _, ascmc = swe.houses_ex(jd, lat, lon, b"O", swe.FLG_SIDEREAL | swe.FLG_MOSEPH)
    asc, mc = ascmc[0], ascmc[1]
    strong = {"Jupiter": asc, "Mercury": asc, "Sun": mc, "Mars": mc, "Saturn": _ang(asc + 180),
              "Moon": _ang(mc + 180), "Venus": _ang(mc + 180)}
    out = {}
    for n in REAL:
        weak = _ang(strong[n] + 180)
        out[n] = {"virupas": round(_diff(chart["planets"][n]["longitude"], weak) / 3, 2),
                  "strong_point_longitude": round(strong[n], 3)}
    return out


def _decl(jd: float, n: str) -> float:
    return swe.calc_ut(jd, PLANET_IDS[n], swe.FLG_MOSEPH | swe.FLG_EQUATORIAL)[0][1]


def kala(chart: dict, birth_iso: str, lat: float, lon: float) -> dict:
    jd = chart["julian_day_ut"]
    tz = transits.birth_tz(birth_iso)
    t = _times(jd, lat, lon, tz)
    P = chart["planets"]
    day_len = t["set"] - t["rise"]
    night_len = t["next_rise"] - t["set"]
    is_day = jd < t["set"]
    noon = (t["rise"] + t["set"]) / 2
    h_from_noon = abs(((jd - noon) * 24 + 12) % 24 - 12)
    noon_strong = 60 * (12 - h_from_noon) / 12
    elong = _ang(P["Moon"]["longitude"] - P["Sun"]["longitude"])
    x = 360 - elong if elong > 180 else elong
    waxing = elong < 180
    paksha_benefic = x / 3
    # tribhaga
    if is_day:
        third = min(2, int((jd - t["rise"]) / (day_len / 3)))
        tri_lord = ["Mercury", "Sun", "Saturn"][third]
    else:
        third = min(2, int((jd - t["set"]) / (night_len / 3)))
        tri_lord = ["Moon", "Venus", "Mars"][third]
    vara_lord = VARA_LORD[t["weekday"]]
    if is_day:
        hour_no = min(11, int((jd - t["rise"]) / (day_len / 12)))
    else:
        hour_no = 12 + min(11, int((jd - t["set"]) / (night_len / 12)))
    hora_lord = CHALDEAN[(CHALDEAN.index(vara_lord) + hour_no) % 7]
    mesha = _last_sankranti(jd, 0)
    masa = _last_sankranti(jd)
    abda_lord = _weekday_lord(mesha, tz)
    masa_lord = _weekday_lord(masa, tz)
    out = {}
    for n in REAL:
        dec = _decl(jd, n)
        if n in ("Sun", "Mars", "Jupiter", "Venus"):
            ayana = 60 * (23.45 + dec) / 46.9
        elif n in ("Moon", "Saturn"):
            ayana = 60 * (23.45 - dec) / 46.9
        else:
            ayana = 60 * (23.45 + abs(dec)) / 46.9
        ayana = max(0.0, min(60.0 * 1.0, ayana))
        if n == "Sun":
            ayana *= 2
        natho = 60.0 if n == "Mercury" else (noon_strong if n in ("Sun", "Jupiter", "Venus") else 60 - noon_strong)
        if n in ("Sun", "Mars", "Saturn"):
            pak = 60 - paksha_benefic
        else:
            pak = paksha_benefic
        if n == "Moon":
            pak *= 2
        tri = 60.0 if (n == "Jupiter" or n == tri_lord) else 0.0
        comp = {"nathonnatha": natho, "paksha": pak, "tribhaga": tri,
                "abda": 15.0 if n == abda_lord else 0.0, "masa": 30.0 if n == masa_lord else 0.0,
                "vara": 45.0 if n == vara_lord else 0.0, "hora": 60.0 if n == hora_lord else 0.0, "ayana": ayana}
        out[n] = {"components": {k: round(v, 2) for k, v in comp.items()}, "total": round(sum(comp.values()), 2),
                  "declination_deg": round(dec, 3)}
    info = {"sunrise": transits.iso(transits.from_jd(t["rise"], tz)), "sunset": transits.iso(transits.from_jd(t["set"], tz)),
            "is_day_birth": is_day, "vara_lord": vara_lord, "hora_lord": hora_lord, "tribhaga_lord": tri_lord,
            "abda_lord": abda_lord, "masa_lord": masa_lord, "moon_waxing": waxing, "paksha_value_virupas": round(paksha_benefic, 2)}
    return {"planets": out, "context": info}


def _mean_long(name: str, jd: float) -> float:
    T = (jd - 2451545.0) / 36525.0
    a, r = MEAN_L[name]
    return _ang(a + r * T)


def cheshta(chart: dict, kala_data: dict) -> dict:
    jd = chart["julian_day_ut"]
    ay = chart["ayanamsha_degrees"]
    P = chart["planets"]
    mean_sun = _ang(_mean_long("Earth", jd) + 180)
    out = {}
    for n in REAL:
        if n == "Sun":
            v = kala_data["planets"]["Sun"]["components"]["ayana"]
            out[n] = {"virupas": v, "basis": "ayana bala"}
            continue
        if n == "Moon":
            v = kala_data["planets"]["Moon"]["components"]["paksha"]
            out[n] = {"virupas": v, "basis": "paksha bala"}
            continue
        true_t = _ang(P[n]["longitude"] + ay)
        if n in ("Mercury", "Venus"):
            sheeghra, madhya = _mean_long(n, jd), mean_sun
        else:
            sheeghra, madhya = mean_sun, _mean_long(n, jd)
        # average of true and mean positions on the circle
        dm = ((true_t - madhya + 180) % 360) - 180
        mid = _ang(madhya + dm / 2)
        kendra = _diff(sheeghra, mid)
        out[n] = {"virupas": round(kendra / 3, 2), "cheshta_kendra_deg": round(kendra, 3), "basis": "cheshta kendra"}
    return out


def _drishti_value(d: float) -> float:
    if d < 30: return 0.0
    if d < 60: return (d - 30) / 2
    if d < 90: return (d - 60) + 15
    if d < 120: return (120 - d) / 2 + 30
    if d < 150: return 150 - d
    if d < 180: return (d - 150) * 2
    if d < 300: return (300 - d) / 2
    return 0.0


def _aspect(a: str, d: float) -> float:
    v = _drishti_value(d)
    if a == "Mars" and (90 <= d < 120 or 210 <= d < 240): return 60.0
    if a == "Jupiter" and (120 <= d < 150 or 240 <= d < 270): return 60.0
    if a == "Saturn" and (60 <= d < 90 or 270 <= d < 300): return 60.0
    return v


def drik(chart: dict) -> dict:
    P = chart["planets"]
    elong = _ang(P["Moon"]["longitude"] - P["Sun"]["longitude"])
    benef = set(BENEFICS) if elong < 180 else {"Jupiter", "Venus", "Mercury"}
    out = {}
    for t in REAL:
        tot, det = 0.0, []
        for a in REAL:
            if a == t:
                continue
            d = _ang(P[t]["longitude"] - P[a]["longitude"])
            val = _aspect(a, d)
            sign = 1 if a in benef else -1
            tot += sign * val
            if val:
                det.append({"from": a, "kind": "benefic" if sign > 0 else "malefic", "virupas": round(val, 2)})
        out[t] = {"virupas": round(tot / 4, 2), "aspects": det}
    return out


def yuddha_warning(chart: dict) -> list:
    names = ["Mars", "Mercury", "Jupiter", "Venus", "Saturn"]
    P = chart["planets"]
    return [f"{a} and {b} are within 1 degree (planetary war); Yuddha bala is not computed"
            for i, a in enumerate(names) for b in names[i + 1:] if _diff(P[a]["longitude"], P[b]["longitude"]) < 1.0]


# --------------------------------------------------------------- bundles
def shadbala(chart: dict, birth_iso: str, lat: float, lon: float) -> dict:
    st = sthana(chart)
    dg = dig(chart, birth_iso, lat, lon)
    kl = kala(chart, birth_iso, lat, lon)
    ch = cheshta(chart, kl)
    dk = drik(chart)
    rows = {}
    for n in REAL:
        parts = {"sthana": st[n]["total"], "dig": dg[n]["virupas"], "kala": kl["planets"][n]["total"],
                 "cheshta": ch[n]["virupas"], "naisargika": NAISARGIKA[n], "drik": dk[n]["virupas"]}
        total = sum(parts.values())
        rows[n] = {"components_virupas": {k: round(v, 2) for k, v in parts.items()},
                   "total_virupas": round(total, 2), "total_rupas": round(total / 60, 2),
                   "required_rupas": REQUIRED[n], "ratio": round(total / 60 / REQUIRED[n], 2),
                   "meets_minimum": total / 60 >= REQUIRED[n],
                   "sthana_detail": {k: st[n][k] for k in ("uchcha", "saptavargaja", "ojayugma", "kendradi", "drekkana")},
                   "saptavargaja_detail": st[n]["saptavargaja_detail"],
                   "kala_detail": kl["planets"][n]["components"], "cheshta_basis": ch[n]["basis"],
                   "drik_aspects": dk[n]["aspects"]}
    order = sorted(REAL, key=lambda n: -rows[n]["ratio"])
    for i, n in enumerate(order):
        rows[n]["rank_by_ratio"] = i + 1
    ik = ishta_kashta(st, ch)
    for n in REAL:
        rows[n]["ishta_phala"], rows[n]["kashta_phala"] = ik[n]["ishta"], ik[n]["kashta"]
    return {"planets": rows, "strongest": order[0], "weakest": order[-1], "order_by_ratio": order,
            "kala_context": kl["context"], "conventions": CONVENTIONS, "warnings": yuddha_warning(chart)}


def ishta_kashta(st: dict, ch: dict) -> dict:
    out = {}
    for n in REAL:
        u = min(60.0, st[n]["uchcha"])
        c = min(60.0, ch[n]["virupas"])
        ishta = math.sqrt(u * c)
        kashta = math.sqrt((60 - u) * (60 - c))
        out[n] = {"ishta": round(ishta, 2), "kashta": round(kashta, 2), "uchcha_bala": round(u, 2), "cheshta_bala": round(c, 2),
                  "net": "ishta greater" if ishta > kashta else "kashta greater" if kashta > ishta else "equal"}
    return out
