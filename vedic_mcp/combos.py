"""combos.py - chart-specific combinations (yogas), dasha outlook, transit triggers, one-call outlook.

Every rule is explicit and reported with a 'why' so an AI (or you) can check the logic.
Traditions differ on some yogas; treat results as indicators, not verdicts.
Whole-sign houses, Lahiri, mean node, graha drishti as in chart.py.
"""
from __future__ import annotations

from vedic_mcp import chart
from vedic_mcp import core
from vedic_mcp import forecast

KENDRA = (1, 4, 7, 10)
TRIKONA = (1, 5, 9)
DUSTHANA = (6, 8, 12)
REAL = ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"]
CLASSICAL = ["Mars", "Mercury", "Jupiter", "Venus", "Saturn"]
MAHAPURUSHA = {"Mars": "Ruchaka", "Mercury": "Bhadra", "Jupiter": "Hamsa", "Venus": "Malavya", "Saturn": "Sasha"}
VIPARITA = {6: "Harsha", 8: "Sarala", 12: "Vimala"}
# classical gochar (transit-from-Moon) favourable houses
GOCHAR_GOOD = {"Jupiter": (2, 5, 7, 9, 11), "Saturn": (3, 6, 11)}


def _lord(ls: int, h: int) -> str:
    return chart.SIGN_LORD[(ls + h - 1) % 12]


def _aspects_sign(p: dict, name: str, target_sign: int) -> bool:
    return any((p["sign_index"] + n - 1) % 12 == target_sign for n in chart.ASPECTS[name])


def _relation(npl: dict, a: str, b: str) -> str | None:
    """Strong link between two grahas: conjunction, exchange, mutual aspect (else None)."""
    pa, pb = npl[a], npl[b]
    if pa["sign_index"] == pb["sign_index"]:
        return "conjunction"
    if (chart.SIGN_LORD[pa["sign_index"]] == b and chart.SIGN_LORD[pb["sign_index"]] == a):
        return "exchange (parivartana)"
    if _aspects_sign(pa, a, pb["sign_index"]) and _aspects_sign(pb, b, pa["sign_index"]):
        return "mutual aspect"
    return None


def natal_combos(b: dict) -> list:
    npl, ls = b["natal"], b["lagna"]["sign_index"]
    ms = npl["Moon"]["sign_index"]
    out = []

    def add(name, planets, why, kind="combo"):
        out.append({"name": name, "kind": kind, "planets": planets,
                    "houses": sorted({npl[p]["house"] for p in planets if p in npl}), "why": why})

    # Pancha Mahapurusha
    for p in CLASSICAL:
        q = npl[p]
        if q["dignity"] in ("own sign", "exalted") and q["house"] in KENDRA:
            add(f"{MAHAPURUSHA[p]} Yoga (Pancha Mahapurusha)", [p],
                f"{p} is {q['dignity']} in {q['sign']}, house {q['house']} (a kendra)")
    # Gajakesari
    if (npl["Jupiter"]["sign_index"] - ms) % 12 + 1 in KENDRA:
        add("Gajakesari Yoga", ["Jupiter", "Moon"],
            f"Jupiter is in a kendra ({(npl['Jupiter']['sign_index'] - ms) % 12 + 1}th) from the Moon")
    # Budhaditya
    if npl["Sun"]["sign_index"] == npl["Mercury"]["sign_index"]:
        orb = abs(npl["Sun"]["longitude"] - npl["Mercury"]["longitude"])
        add("Budhaditya Yoga", ["Sun", "Mercury"],
            f"Sun and Mercury share {npl['Sun']['sign']} (separation {orb:.1f} deg"
            f"{', Mercury likely combust' if orb < 14 else ''})")
    # Chandra-Mangala
    if npl["Moon"]["sign_index"] == npl["Mars"]["sign_index"] or _relation(npl, "Moon", "Mars") == "mutual aspect":
        add("Chandra-Mangala Yoga", ["Moon", "Mars"], "Moon and Mars conjoin or mutually aspect")
    # Yogakaraka / Raja yoga
    kl = {h: _lord(ls, h) for h in KENDRA}
    tl = {h: _lord(ls, h) for h in TRIKONA}
    for p in CLASSICAL:
        ks = [h for h in KENDRA if kl[h] == p and h != 1]
        ts = [h for h in TRIKONA if tl[h] == p and h != 1]
        if ks and ts:
            add("Yogakaraka", [p], f"{p} rules kendra {ks} and trikona {ts}", "raja")
    seen = set()
    for hk, k in kl.items():
        for ht, t in tl.items():
            if k == t or frozenset((k, t)) in seen or k in ("Rahu", "Ketu") or t in ("Rahu", "Ketu"):
                continue
            rel = _relation(npl, k, t)
            if rel:
                seen.add(frozenset((k, t)))
                add("Raja Yoga", [k, t], f"{k} (lord of {hk}) and {t} (lord of {ht}) in {rel}", "raja")
    # Dhana yoga
    pairs = [(1, 2), (1, 11), (2, 11), (2, 5), (5, 9), (9, 11), (2, 9)]
    seen = set()
    for h1, h2 in pairs:
        a, c = _lord(ls, h1), _lord(ls, h2)
        if a == c or frozenset((a, c)) in seen:
            continue
        rel = _relation(npl, a, c)
        if rel:
            seen.add(frozenset((a, c)))
            add("Dhana Yoga", [a, c], f"lords of {h1} ({a}) and {h2} ({c}) in {rel}", "wealth")
    # Viparita Raja
    for h in DUSTHANA:
        lord = _lord(ls, h)
        if npl[lord]["house"] in DUSTHANA and lord not in ("Rahu", "Ketu"):
            add(f"{VIPARITA[h]} Viparita Raja Yoga", [lord],
                f"{lord} (lord of {h}) sits in house {npl[lord]['house']} (a dusthana)", "raja")
    # Neecha bhanga
    for p in CLASSICAL + ["Sun", "Moon"]:
        if npl[p]["dignity"] != "debilitated":
            continue
        sign = npl[p]["sign_index"]
        helpers = {chart.SIGN_LORD[sign]}
        if p in chart.EXALT:
            helpers.add(chart.SIGN_LORD[chart.EXALT[p]])
        for hp in helpers:
            if hp == p:
                continue
            hh, hm = npl[hp]["house"], (npl[hp]["sign_index"] - ms) % 12 + 1
            if hh in KENDRA or hm in KENDRA:
                add("Neecha Bhanga (cancellation of debilitation)", [p, hp],
                    f"{p} is debilitated; {hp} (dispositor/exaltation lord) is in house {hh} from lagna "
                    f"and {hm} from Moon (kendra)", "raja")
    # Parivartana (exchange) between any two grahas
    for i, a in enumerate(REAL):
        for c in REAL[i + 1:]:
            if chart.SIGN_LORD[npl[a]["sign_index"]] == c and chart.SIGN_LORD[npl[c]["sign_index"]] == a:
                hs = (npl[a]["house"], npl[c]["house"])
                kind = "dainya" if any(h in DUSTHANA for h in hs) else ("khala" if 3 in hs else "maha")
                add(f"Parivartana Yoga ({kind})", [a, c],
                    f"{a} in {npl[a]['sign']} (H{hs[0]}) and {c} in {npl[c]['sign']} (H{hs[1]}) exchange signs")
    # Moon-based: Sunapha / Anapha / Durudhara / Kemadruma
    two = [n for n in REAL if n not in ("Sun", "Moon") and (npl[n]["sign_index"] - ms) % 12 == 1]
    twelve = [n for n in REAL if n not in ("Sun", "Moon") and (npl[n]["sign_index"] - ms) % 12 == 11]
    with_moon = [n for n in REAL if n not in ("Sun", "Moon") and npl[n]["sign_index"] == ms]
    if two and twelve:
        add("Durudhara Yoga", two + twelve + ["Moon"], "grahas (not Sun) in both 2nd and 12th from the Moon")
    elif two:
        add("Sunapha Yoga", two + ["Moon"], "grahas (not Sun) in the 2nd from the Moon")
    elif twelve:
        add("Anapha Yoga", twelve + ["Moon"], "grahas (not Sun) in the 12th from the Moon")
    elif not with_moon:
        add("Kemadruma (flag)", ["Moon"],
            "no graha (except Sun/nodes) in 2nd, 12th or with the Moon; classically cancelled if a graha is "
            "in a kendra from lagna or the Moon is aspected", "caution")
    # Kala Sarpa (all 7 grahas on one side of the Rahu-Ketu axis)
    r, k = npl["Rahu"]["longitude"], npl["Ketu"]["longitude"]
    side = lambda x: ((x - r) % 360) < 180
    if len({side(npl[n]["longitude"]) for n in REAL}) == 1:
        add("Kala Sarpa (flag)", REAL, "all seven grahas lie on one side of the Rahu-Ketu axis", "caution")
    # Stelliums
    by_sign = {}
    for n in REAL + ["Rahu", "Ketu"]:
        by_sign.setdefault(npl[n]["sign_index"], []).append(n)
    for sgn, ps in by_sign.items():
        if len(ps) >= 3:
            add(f"Stellium in {core.SIGNS[sgn]}", ps, f"{len(ps)} grahas in house {(sgn - ls) % 12 + 1}", "cluster")
    return out


# ----------------------------------------------------------- dasha outlook
def _lord_facts(b: dict, name: str, combos: list) -> dict:
    p = b["natal"][name]
    return {"lord": name, "natal_sign": p["sign"], "natal_house": p["house"], "dignity": p["dignity"],
            "rules_houses": p.get("rules", []), "retrograde": bool(p.get("retrograde")),
            "in_combos": sorted({c["name"] for c in combos if name in c["planets"]})}


def dasha_outlook(natal_iso: str, lat: float, lon: float, start_date: str = "", years: float = 10) -> dict:
    b = chart.build(natal_iso, lat, lon, "")
    combos = natal_combos(b)
    tl = forecast.dasha_timeline(natal_iso, start_date, years)
    cache = {}

    def facts(n):
        if n not in cache:
            cache[n] = _lord_facts(b, n, combos)
        return cache[n]

    for md in tl["periods"]:
        md["mahadasha_lord_facts"] = facts(md["mahadasha"])
        mp = b["natal"][md["mahadasha"]]["sign_index"]
        for ad in md["antardashas"]:
            ap = b["natal"][ad["lord"]]["sign_index"]
            h = (ap - mp) % 12 + 1
            ad["lord_facts"] = facts(ad["lord"])
            ad["ad_lord_from_md_lord"] = (chart.ordinal(h) + (" (6/8 - friction, effort)" if h in (6, 8) else
                                                      " (2/12)" if h in (2, 12) else
                                                      " (kendra/trikona - supportive)" if h in (1, 4, 5, 7, 9, 10) else ""))
    tl["natal_combos_involving_lords"] = sorted({c["name"] for c in combos
                                                  if any(p in c["planets"] for p in cache)})
    return tl


# -------------------------------------------------------- transit triggers
def _stays(name: str, jd0: float, jd1: float, nat: dict) -> list:
    sg = lambda j: int(forecast._lon_speed(j, name)[0] // 30)
    cur, t0, out = sg(jd0), jd0, []
    for j, a, bb in forecast._scan(jd0, jd1, 1.0, sg):
        out.append((t0, j, cur))
        t0, cur = j, bb
    out.append((t0, jd1, cur))
    res = []
    for a, c, s in out:
        hm = forecast._h(s, nat["moon_sign"])
        d = {"planet": name, "sign": core.SIGNS[s], "from_ist": forecast._fmt(a), "to_ist": forecast._fmt(c),
             "house_from_lagna": forecast._h(s, nat["lagna"]), "house_from_natal_moon": hm}
        if name == "Saturn":
            d["note"] = {12: "Sade Sati phase 1 (rising)", 1: "Sade Sati phase 2 (peak, over natal Moon)",
                         2: "Sade Sati phase 3 (setting)", 8: "Ashtama Shani (8th from Moon)",
                         4: "Ardhashtama Shani (4th from Moon)"}.get(hm, "")
        if name in GOCHAR_GOOD:
            d["classical_gochar_from_moon"] = "favourable" if hm in GOCHAR_GOOD[name] else "not favourable"
        res.append(d)
    return res


def transit_triggers(natal_iso: str, lat: float, lon: float, start_date: str = "", days: int = 365,
                     planets: str = "") -> dict:
    s, jd0, jd1, days = forecast._window(start_date, days, 3660)
    b = chart.build(natal_iso, lat, lon, "")
    nat = forecast._natal(natal_iso, lat, lon)
    names = [p.strip().title() for p in planets.split(",") if p.strip()] or ["Saturn", "Jupiter", "Rahu", "Ketu", "Mars"]
    names = [n for n in names if n in core.PLANET_IDS or n == "Ketu"]
    points = {n: p["longitude"] for n, p in b["natal"].items()}
    points["Lagna"] = b["lagna"]["longitude"]
    ev = []
    for tn in names:
        for pn, pl in points.items():
            if tn == "Ketu" and pn == "Ketu":
                continue
            diff = lambda j, tn=tn, pl=pl: ((forecast._lon_speed(j, tn)[0] - pl + 180) % 360) - 180
            for j, a, bb in forecast._scan(jd0, jd1, 1.0, lambda j, d=diff: d(j) >= 0):
                if abs(diff(j)) < 2:
                    ev.append((j, {"transit_planet": tn, "type": "conjunct_natal", "natal_point": pn,
                                   "at": f"{core._place(forecast._lon_speed(j, tn)[0])['sign']} "
                                         f"{core._place(forecast._lon_speed(j, tn)[0])['dms']}",
                                   "retrograde_at_hit": forecast._lon_speed(j, tn)[1] < 0}))
    ev.sort(key=lambda x: x[0])
    stays = []
    for n in ("Saturn", "Jupiter", "Rahu", "Ketu"):
        if not planets or n in names:
            stays += _stays(n, jd0, jd1, nat)
    return {"window_ist": f"{forecast._fmt(jd0)} to {forecast._fmt(jd1)}", "days": days,
            "slow_planet_stays": stays,
            "exact_conjunctions_with_natal_points": [{"time_ist": forecast._fmt(j), **d} for j, d in ev[:forecast.MAX_EVENTS]],
            "note": "A conjunction can occur up to 3 times when the planet turns retrograde. Times in IST."}


# ------------------------------------------------------------ one-call outlook
def outlook(natal_iso: str, lat: float, lon: float, start_date: str = "", months: int = 12) -> dict:
    months = max(1, min(int(months), 120))
    parts, errors = {}, {}
    b = None
    try:
        b = chart.build(natal_iso, lat, lon, "")
    except Exception as exc:  # noqa: BLE001
        errors["chart"] = f"{type(exc).__name__}: {exc}"
    steps = {
        "natal_combos": lambda: natal_combos(b),
        "dasha": lambda: dasha_outlook(natal_iso, lat, lon, start_date, months / 12),
        "slow_transits_and_triggers": lambda: transit_triggers(natal_iso, lat, lon, start_date, months * 30),
        "next_30_days_moon": lambda: forecast.moon_forecast(natal_iso, lat, lon, start_date, 30)["sign_stays"],
    }
    for key, fn in steps.items():
        try:
            parts[key] = fn()
        except Exception as exc:  # noqa: BLE001
            errors[key] = f"{type(exc).__name__}: {exc}"
    out = {"window_months": months, **parts}
    if errors:
        out["_degraded"] = True
        out["errors"] = errors
    return out
