"""ambiguity.py - tells the AI where a result is convention- or input-sensitive, so it does not over-claim.

Facts only: each item says what is ambiguous, how big the effect is (measured by recomputing under the alternative),
and what the AI should do. Nothing here changes the default conventions.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from vedic_mcp import dasha
from vedic_mcp import divisional as dv
from vedic_mcp import engine

SEV = {"high": 3, "medium": 2, "low": 1}
MOON_DEG_PER_MIN = 13.176 / 1440
PADA = 360 / 108
NAK = 360 / 27


def _shift(birth_iso: str, minutes: float) -> str:
    dt = datetime.fromisoformat(birth_iso.replace("Z", "+00:00")) + timedelta(minutes=minutes)
    return dt.isoformat()


def _flip_minutes(birth_iso, lat, lon, fn, base, limit=240) -> dict:
    """Smallest birth-time error (minutes, either direction) after which fn(chart) differs from base."""
    out = {"earlier": None, "later": None}
    for sign, key in ((-1, "earlier"), (1, "later")):
        for m in range(1, limit + 1):
            try:
                c = engine.natal(_shift(birth_iso, sign * m), lat, lon)
            except Exception:
                break
            if fn(c) != base:
                out[key] = m
                break
    return out


def _fmt_flip(f: dict, limit: int) -> str:
    e, l = f["earlier"], f["later"]
    if e is None and l is None:
        return f"stable for at least +-{limit} minutes"
    parts = []
    if e: parts.append(f"{e} min earlier")
    if l: parts.append(f"{l} min later")
    return "changes if the true birth time is " + " or ".join(parts)


def _sev(minutes) -> str:
    return "high" if minutes <= 10 else "medium" if minutes <= 30 else "low"


def report(chart: dict, birth_iso: str, lat: float, lon: float, dasha_year: str = engine.DEFAULT_DASHA_YEAR) -> dict:
    items = []

    def add(id_, area, severity, what, effect, ai_guidance):
        items.append({"id": id_, "area": area, "severity": severity, "what": what, "effect": effect,
                      "ai_guidance": ai_guidance})

    # 1. birth-time sensitivity of the Lagna in several vargas
    lag_lon = chart["lagna"]["longitude"]
    LIM = 240
    for n in (1, 9, 10, 60):
        f = _flip_minutes(birth_iso, lat, lon, lambda c, n=n: dv.amsa(c["lagna"]["longitude"], n)["sign_index"],
                          dv.amsa(lag_lon, n)["sign_index"], LIM)
        mins = [x for x in f.values() if x]
        if mins and min(mins) <= 60:
            add(f"lagna_D{n}_time", f"D{n} Lagna", _sev(min(mins)),
                f"The D{n} Lagna ({dv.SIGNS[dv.amsa(lag_lon, n)['sign_index']]}) {_fmt_flip(f, LIM)}.",
                "every house placement in this chart (and houses in that varga) would shift with it",
                f"Treat D{n} house-based statements as provisional unless the birth time is verified to the minute."
                if n != 1 else "Treat all house-based statements as provisional unless the birth time is verified.")
    # 2. Moon nakshatra / pada / dasha balance
    moon = chart["planets"]["Moon"]
    in_nak = moon["longitude"] % NAK
    in_pada = moon["longitude"] % PADA
    near_nak = min(in_nak, NAK - in_nak) / MOON_DEG_PER_MIN
    near_pada = min(in_pada, PADA - in_pada) / MOON_DEG_PER_MIN
    if near_nak <= 120:
        add("moon_nakshatra_time", "Moon nakshatra / dasha lord at birth", _sev(near_nak),
            f"Moon is {min(in_nak, NAK - in_nak):.3f} deg from a nakshatra boundary (about {near_nak:.0f} minutes of birth time).",
            "the first dasha lord would change, and with it every later dasha date",
            "Dasha dates are only as good as the birth time; say so when giving them.")
    elif near_pada <= 120:
        add("moon_pada_time", "Moon pada", _sev(near_pada),
            f"Moon is about {near_pada:.0f} minutes of birth time from a pada boundary.",
            "D9 position of the Moon and the nakshatra pada change; dasha dates shift only slightly",
            "Do not rest conclusions on the Moon's navamsa sign alone.")
    first = dasha.birth_balance(moon["longitude"])
    lord = first["nakshatra_lord"]
    if lord:
        days_per_min = (MOON_DEG_PER_MIN / NAK) * dasha.YEARS[lord] * dasha.year_days(dasha_year)
        add("dasha_time_sensitivity", "Dasha dates", "high" if days_per_min * 4 >= 10 else "medium",
            f"Dasha dates move about {days_per_min:.1f} days per minute of birth-time error (first lord {lord}).",
            f"a 4-minute error shifts every mahadasha/antardasha boundary by about {days_per_min * 4:.0f} days",
            "Quote dasha dates as 'around' unless the birth time is certified; boundaries within a few weeks of today are uncertain.")
    # 3. planets near D1 sign boundaries (ayanamsha, node type)
    import swisseph as swe
    jd = chart["julian_day_ut"]
    base_ay = chart["ayanamsha_degrees"]
    variants = {"Raman": swe.SIDM_RAMAN, "Krishnamurti (KP)": swe.SIDM_KRISHNAMURTI,
                "Fagan-Bradley": swe.SIDM_FAGAN_BRADLEY, "True Chitra": swe.SIDM_TRUE_CITRA}
    ay_flips = []
    for vname, mode in variants.items():
        swe.set_sid_mode(mode)
        diff = swe.get_ayanamsa_ut(jd) - base_ay
        swe.set_sid_mode(swe.SIDM_LAHIRI)
        changed = []
        for n in engine.PLANETS + ["Lagna"]:
            p = chart["lagna"] if n == "Lagna" else chart["planets"][n]
            new = (p["longitude"] - diff) % 360
            if int(new // 30) != p["sign_index"]:
                changed.append(n)
        ay_flips.append({"ayanamsha": vname, "offset_deg_vs_lahiri": round(diff, 3), "signs_that_change": changed})
    sensitive = [a for a in ay_flips if a["signs_that_change"]]
    if sensitive:
        add("ayanamsha", "Ayanamsha", "medium",
            "Under other common ayanamshas these placements change sign: " +
            "; ".join(f"{a['ayanamsha']} ({a['offset_deg_vs_lahiri']:+.2f} deg): {', '.join(a['signs_that_change'])}" for a in sensitive) + ".",
            "readings of those planets/lagna would differ between astrologers using different ayanamshas",
            "State that results use Lahiri; for the listed bodies, say the sign is ayanamsha-dependent.")
    else:
        add("ayanamsha", "Ayanamsha", "low",
            "No planet or Lagna changes sign under Raman, KP, Fagan-Bradley or True Chitra.",
            "sign placements are robust to the ayanamsha choice (degrees, nakshatra pada and vargas may still differ)",
            "No special caveat needed for D1 signs.")
    # mean vs true node
    swe.set_sid_mode(swe.SIDM_LAHIRI)
    tn = swe.calc_ut(jd, swe.TRUE_NODE, swe.FLG_MOSEPH | swe.FLG_SIDEREAL)[0][0] % 360
    mn = chart["planets"]["Rahu"]["longitude"]
    d = (tn - mn + 180) % 360 - 180
    flips = int(tn // 30) != int(mn // 30)
    add("node_type", "Rahu/Ketu", "medium" if flips or abs(d) > 1 else "low",
        f"Mean node used. The true node differs by {d:+.2f} deg{' and would be in a different sign' if flips else ''}.",
        "nakshatra/pada and divisional signs of Rahu/Ketu can differ between mean- and true-node software",
        "When another source disagrees on Rahu/Ketu, check node type first.")
    # 4. house system / lagna edge
    deg = chart["lagna"]["degree_in_sign"]
    if deg < 3 or deg > 27:
        add("house_system", "House system", "medium",
            f"Lagna is at {deg:.2f} deg of its sign. Whole-sign houses are used; Sripati/Placidus/Equal would put some planets in another house.",
            "house numbers of planets near the Lagna sign edge differ by system",
            "Say houses are whole-sign; do not use bhava-chalit arguments.")
    # 5. dasha year convention spread
    ends = {}
    for conv in engine.DASHA_YEAR_CONVENTIONS:
        d_ = dasha.vimshottari(chart, birth_iso, convention=conv, depth="maha", when_iso=datetime.now().astimezone(
            datetime.fromisoformat(birth_iso.replace("Z", "+00:00")).tzinfo).isoformat(timespec="seconds"))
        r = d_.get("running")
        if r:
            ends[conv] = r["mahadasha"]["end"][:10]
    if ends:
        add("dasha_year", "Dasha year convention", "medium",
            "The running mahadasha ends on " + ", ".join(f"{v} ({k})" for k, v in ends.items()) + f". Default used: {dasha_year}.",
            "schools disagree on year length; dates drift by days to years over a lifetime between conventions",
            "Always name the convention with any dasha date; offer the others if asked.")
    add("dasha_date_label", "Dasha dates", "low",
        "Dates are shown in the birth timezone; exports from tools that label instants in UTC differ by up to a day.",
        "a one-day mismatch with another tool is a labelling difference, not a calculation difference",
        "Do not call a 1-day difference an error.")
    # 6. dignity / combustion edges
    edge = []
    for n, p in chart["planets"].items():
        orb = engine.COMBUST_ORB_RETRO.get(n) if p.get("retrograde") and n in engine.COMBUST_ORB_RETRO else engine.COMBUST_ORB.get(n)
        sd = p.get("sun_distance")
        if orb and sd is not None and abs(sd - orb) < 1.0:
            edge.append(f"{n} ({sd:.2f} deg from Sun vs orb {orb})")
    if edge:
        add("combustion_edge", "Combustion", "low", "Within 1 deg of the combustion orb: " + ", ".join(edge) + ".",
            "combust or not depends on the orb table the astrologer uses",
            "Say 'borderline combust' rather than asserting either way.")
    add("dignity_scope", "Dignity", "low",
        "Dignity uses exaltation/own/moolatrikona and natural friendship only; no temporary friendship, no Rahu/Ketu dignity.",
        "other schools list different dignities for the same planet (e.g. Rahu exalted in Taurus vs Gemini)",
        "Do not state Rahu/Ketu dignity as fact; name the dignity scheme when it matters.")
    # 7. vargottama / varga edge
    edge_v = []
    for n in (9, 10, 12):
        for pn, p in chart["planets"].items():
            a = dv.amsa(p["longitude"], n)
            if a["position_in_amsa"] < 0.02 or a["position_in_amsa"] > 0.98:
                edge_v.append(f"{pn} D{n}")
    if edge_v:
        add("varga_edge", "Divisional edge", "medium",
            "Within 2% of a divisional boundary: " + ", ".join(edge_v) + ".",
            "a few arc-minutes of error (ephemeris, ayanamsha) would move the planet into the neighbouring varga sign",
            "Flag these varga signs as borderline when interpreting.")
    add("birth_time_source", "Input", "medium",
        "Birth time accuracy is not known to this engine.",
        "everything above that depends on minutes assumes the supplied time is exact",
        "If the user has not said how reliable the birth time is (certificate, hospital record, memory), ask before making Lagna- or dasha-date-specific claims.")
    items.sort(key=lambda i: -SEV[i["severity"]])
    counts = {k: sum(1 for i in items if i["severity"] == k) for k in SEV}
    return {"summary": {"counts": counts,
                        "most_important": [i["id"] for i in items if i["severity"] != "low"][:5]},
            "items": items,
            "ai_guidance": [
                "Report calculated facts as facts; mark every item above as 'depends on' when it touches the answer.",
                "Never silently switch conventions; offer an alternative and say what changes.",
                "Separate calculation (this server) from interpretation (you): the interpretation of a borderline placement is weaker than that of a clear one.",
                "Hedge in proportion: high = say it is uncertain, medium = mention the dependency, low = only if asked."]}


def compact(rep: dict) -> dict:
    """High and medium items only, one line each, for attaching to other results."""
    return {"counts": rep["summary"]["counts"],
            "notes": [f"[{i['severity']}] {i['area']}: {i['what']} -> {i['ai_guidance']}" for i in rep["items"]
                      if i["severity"] != "low"],
            "full_report": "call the ambiguity_report tool for every item with effects and guidance"}
