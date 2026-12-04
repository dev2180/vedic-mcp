"""p2.py - Phase 2 modules: arudha, nakshatra, spiritual, upaya (traditional), full panchanga, muhurta, prashna.

Calculation is separated from tradition: every table that is a classical rule of thumb (remedies, muhurta
preferences, nakshatra attributes) is labelled `tradition`, and nothing here predicts outcomes.
"""
from __future__ import annotations

from datetime import datetime, timedelta

import swisseph as swe

from vedic_mcp import core
from vedic_mcp import divisional as dv
from vedic_mcp import engine
from vedic_mcp import forecast
from vedic_mcp import snapshot
from vedic_mcp import transits

REAL = ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"]
SIGNS = dv.SIGNS

# ---------------------------------------------------------------- arudha
def arudha(chart: dict) -> dict:
    ls = chart["lagna"]["sign_index"]
    H = {h["house"]: h for h in chart["houses"]}
    out = {}
    for n in range(1, 13):
        sign = (ls + n - 1) % 12
        lord = engine.SIGN_LORD[sign]
        lord_sign = chart["planets"][lord]["sign_index"]
        dist = (lord_sign - sign) % 12 + 1          # lord counted from the house
        a = (lord_sign + dist - 1) % 12
        rule = f"lord {lord} is {dist} signs from the house; count the same distance from the lord"
        if (a - sign) % 12 in (0, 6):              # lands in the house itself or its 7th
            a = (a + 9) % 12                        # take the 10th from it
            rule += "; lands in the house or its 7th, so the 10th from that sign is used (exception)"
        out[f"A{n}"] = {"name": {1: "Arudha Lagna (AL)", 7: "Dara Pada (A7)", 12: "Upapada Lagna (UL)", 10: "Rajya Pada (A10)",
                                 11: "Labha Pada (A11)", 2: "Dhana Pada (A2)"}.get(n, f"Pada of house {n}"),
                        "sign": SIGNS[a], "house_from_lagna": (a - ls) % 12 + 1, "occupants": [
                            p for p in REAL + ["Rahu", "Ketu"] if chart["planets"][p]["sign_index"] == a],
                        "derivation": rule}
    al = (SIGNS.index(out["A1"]["sign"]))
    for k, v in out.items():
        v["from_arudha_lagna"] = (SIGNS.index(v["sign"]) - al) % 12 + 1
    return {"arudhas": out, "conventions": {"method": "Parashari: lord's distance from the house, repeated from the lord; "
                                                      "exception when the result is the house or its 7th",
                                            "Upapada": "A12; Dara Pada is A7",
                                            "scope": "rasi chart only"}}


# ---------------------------------------------------------------- nakshatra
# (lord, deity, gana, yoni animal, symbol) - traditional attributes
NAK = {
    "Ashwini": ("Ketu", "Ashwini Kumaras", "Deva", "Horse", "horse's head"), "Bharani": ("Venus", "Yama", "Manushya", "Elephant", "yoni"),
    "Krittika": ("Sun", "Agni", "Rakshasa", "Sheep", "razor/flame"), "Rohini": ("Moon", "Brahma", "Manushya", "Serpent", "chariot"),
    "Mrigashira": ("Mars", "Soma", "Deva", "Serpent", "deer's head"), "Ardra": ("Rahu", "Rudra", "Manushya", "Dog", "teardrop"),
    "Punarvasu": ("Jupiter", "Aditi", "Deva", "Cat", "quiver"), "Pushya": ("Saturn", "Brihaspati", "Deva", "Sheep", "flower/udder"),
    "Ashlesha": ("Mercury", "Nagas", "Rakshasa", "Cat", "coiled serpent"), "Magha": ("Ketu", "Pitris", "Rakshasa", "Rat", "throne"),
    "Purva Phalguni": ("Venus", "Bhaga", "Manushya", "Rat", "front of a bed"), "Uttara Phalguni": ("Sun", "Aryaman", "Manushya", "Cow", "back of a bed"),
    "Hasta": ("Moon", "Savitar", "Deva", "Buffalo", "hand"), "Chitra": ("Mars", "Tvashtar", "Rakshasa", "Tiger", "pearl"),
    "Swati": ("Rahu", "Vayu", "Deva", "Buffalo", "young shoot"), "Vishakha": ("Jupiter", "Indra-Agni", "Rakshasa", "Tiger", "triumphal arch"),
    "Anuradha": ("Saturn", "Mitra", "Deva", "Deer", "lotus"), "Jyeshtha": ("Mercury", "Indra", "Rakshasa", "Deer", "earring"),
    "Mula": ("Ketu", "Nirriti", "Rakshasa", "Dog", "tied roots"), "Purva Ashadha": ("Venus", "Apas", "Manushya", "Monkey", "fan/tusk"),
    "Uttara Ashadha": ("Sun", "Vishvedevas", "Manushya", "Mongoose", "elephant tusk"), "Shravana": ("Moon", "Vishnu", "Deva", "Monkey", "ear"),
    "Dhanishta": ("Mars", "Vasus", "Rakshasa", "Lion", "drum"), "Shatabhisha": ("Rahu", "Varuna", "Rakshasa", "Horse", "empty circle"),
    "Purva Bhadrapada": ("Jupiter", "Aja Ekapada", "Manushya", "Lion", "sword/front of a funeral cot"),
    "Uttara Bhadrapada": ("Saturn", "Ahir Budhnya", "Manushya", "Cow", "back of a funeral cot"), "Revati": ("Mercury", "Pushan", "Deva", "Elephant", "fish/drum"),
}


def nak_info(name: str) -> dict:
    lord, deity, gana, yoni, sym = NAK[name]
    return {"nakshatra": name, "lord": lord, "deity": deity, "gana": gana, "yoni": yoni, "symbol": sym,
            "index": core.NAKSHATRAS.index(name) + 1}


def nakshatra_analysis(chart: dict) -> dict:
    P = chart["planets"]
    rows = {}
    for n in REAL + ["Rahu", "Ketu"]:
        q = P[n]
        nav = SIGNS[dv.amsa(q["longitude"], 9)["sign_index"]]
        rows[n] = {**nak_info(q["nakshatra"]), "pada": q["pada"], "navamsa_of_pada": nav, "house": q["house"],
                   "nakshatra_lord_placement": {"lord": NAK[q["nakshatra"]][0],
                                                "house": P[NAK[q["nakshatra"]][0]]["house"],
                                                "sign": P[NAK[q["nakshatra"]][0]]["sign"]}}
    lg = chart["lagna"]
    return {"lagna": {**nak_info(lg["nakshatra"]), "pada": lg["pada"]}, "moon": rows["Moon"], "planets": rows,
            "conventions": {"tradition": "nakshatra deity, gana, yoni and symbol are traditional attributes, not calculations",
                            "pada_navamsa": "each pada is one navamsa"}}


# ---------------------------------------------------------------- spiritual
def chara_karakas(chart: dict, eight: bool = False) -> dict:
    """7-karaka (default) or 8-karaka scheme (Rahu counted with 30 - degrees, Pitrikaraka added)."""
    P = chart["planets"]
    deg = {n: P[n]["degree_in_sign"] for n in REAL}
    names = ["Atmakaraka", "Amatyakaraka", "Bhratrikaraka", "Matrikaraka", "Putrakaraka", "Gnatikaraka", "Darakaraka"]
    if eight:
        deg["Rahu"] = 30 - P["Rahu"]["degree_in_sign"]
        names = ["Atmakaraka", "Amatyakaraka", "Bhratrikaraka", "Matrikaraka", "Pitrikaraka", "Putrakaraka", "Gnatikaraka", "Darakaraka"]
    ordered = sorted(deg, key=lambda n: -deg[n])
    return {k: {"planet": p, "degrees_used": round(deg[p], 3)} for k, p in zip(names, ordered)}


def spiritual(chart: dict) -> dict:
    P, ls = chart["planets"], chart["lagna"]["sign_index"]
    H = {h["house"]: h for h in chart["houses"]}
    ck = chara_karakas(chart)
    ck8 = chara_karakas(chart, True)
    ak = ck["Atmakaraka"]["planet"]
    kam = dv.amsa(P[ak]["longitude"], 9)["sign_index"]
    houses = {}
    for h, why in {5: "purva punya, mantra, devotion", 9: "dharma, guru, fortune", 12: "moksha, isolation, loss", 8: "occult, transformation",
                   4: "inner peace"}.items():
        houses[h] = {"significance": why, "sign": H[h]["sign"], "lord": H[h]["lord"], "lord_in_house": H[h]["lord_in_house"],
                     "occupants": H[h]["occupants"]}
    kama_houses = {}
    return {"atmakaraka": ck["Atmakaraka"], "chara_karakas": ck, "chara_karakas_8": ck8,
            "karakamsha": {"sign": SIGNS[kam], "house_from_lagna": (kam - ls) % 12 + 1,
                           "occupants_in_navamsa": [n for n in REAL + ["Rahu", "Ketu"]
                                                    if dv.amsa(P[n]["longitude"], 9)["sign_index"] == kam],
                           "twelfth_from_karakamsha": SIGNS[(kam + 11) % 12], "note": "Atmakaraka's navamsa sign, per Jaimini"},
            "houses": houses,
            "key_planets": {"Jupiter": {"sign": P["Jupiter"]["sign"], "house": P["Jupiter"]["house"], "dignity": P["Jupiter"]["dignity"]},
                            "Ketu": {"sign": P["Ketu"]["sign"], "house": P["Ketu"]["house"]},
                            "Saturn": {"sign": P["Saturn"]["sign"], "house": P["Saturn"]["house"], "dignity": P["Saturn"]["dignity"]}},
            "conventions": {"karakas": "chara_karakas = 7-karaka scheme (Rahu excluded); chara_karakas_8 includes Rahu (30 - degrees) and Pitrikaraka; schools differ",
                            "scope": "data for interpretation; nothing is concluded here"}}


# ---------------------------------------------------------------- upaya (tradition)
REMEDY = {  # planet: (deity, mantra, day, gem, metal, charity, fast) - traditional associations
    "Sun": ("Surya", "Om Suryaya Namah", "Sunday", "Ruby", "Gold/copper", "wheat, jaggery, copper", "Sunday"),
    "Moon": ("Shiva/Parvati", "Om Chandraya Namah", "Monday", "Pearl", "Silver", "rice, milk, white cloth", "Monday"),
    "Mars": ("Hanuman/Kartikeya", "Om Angarakaya Namah", "Tuesday", "Red coral", "Copper", "red lentils, jaggery", "Tuesday"),
    "Mercury": ("Vishnu/Ganesha", "Om Budhaya Namah", "Wednesday", "Emerald", "Bronze", "green gram, green cloth", "Wednesday"),
    "Jupiter": ("Brihaspati/Vishnu", "Om Gurave Namah", "Thursday", "Yellow sapphire", "Gold", "chana dal, turmeric, yellow cloth", "Thursday"),
    "Venus": ("Lakshmi/Shukra", "Om Shukraya Namah", "Friday", "Diamond/white sapphire", "Silver", "rice, sugar, white cloth", "Friday"),
    "Saturn": ("Shani/Hanuman", "Om Shanaischaraya Namah", "Saturday", "Blue sapphire", "Iron", "sesame, black cloth, mustard oil", "Saturday"),
    "Rahu": ("Durga", "Om Rahave Namah", "Saturday", "Hessonite", "Lead/mixed", "black gram, blankets", "Saturday"),
    "Ketu": ("Ganesha", "Om Ketave Namah", "Tuesday", "Cat's eye", "Iron/mixed", "blankets, sesame", "Tuesday"),
}


def upaya(chart: dict, dasha_lords: list | None = None) -> dict:
    P = chart["planets"]
    flags = {}
    for n in REAL + ["Rahu", "Ketu"]:
        why = []
        q = P[n]
        if q["dignity"] == "debilitated": why.append("debilitated")
        if q.get("combust"): why.append("combust")
        if q["house"] in (6, 8, 12) and n in REAL: why.append(f"in house {q['house']} (dusthana)")
        if q.get("retrograde") and n in REAL[2:]: why.append("retrograde")
        if why: flags[n] = why
    for d in dasha_lords or []:
        flags.setdefault(d, []).append("running dasha lord")
    out = {}
    for n, why in flags.items():
        d, m, day, gem, metal, ch, fast = REMEDY[n]
        out[n] = {"reasons": why, "tradition": {"deity": d, "mantra": m, "day": day, "gemstone": gem, "metal": metal,
                                                  "charity": ch, "fast": fast}}
    return {"planets_flagged": out, "all_planets": {n: dict(zip(("deity", "mantra", "day", "gemstone", "metal", "charity", "fast"), v))
                                                    for n, v in REMEDY.items()},
            "conventions": {"tradition": "remedies are traditional associations, not astronomy and not prescriptions",
                            "gemstones": "classical texts advise caution and expert guidance before wearing gemstones",
                            "flag_rule": "debilitated, combust, in a dusthana, retrograde malefic, or current dasha lord"}}


# ---------------------------------------------------------------- panchanga (full)
def _rise_set(dt_local: datetime, lat: float, lon: float):
    tz = dt_local.tzinfo
    mid = dt_local.replace(hour=0, minute=0, second=0, microsecond=0)
    jd0 = transits.to_jd(mid)
    f = lambda kind: swe.rise_trans(jd0, swe.SUN, kind, (lon, lat, 0.0), 1013.25, 15.0, swe.FLG_MOSEPH)
    r, s = f(swe.CALC_RISE), f(swe.CALC_SET)
    if r[0] != 0 or s[0] != 0:
        raise ValueError("no sunrise/sunset at this latitude on this date")
    return transits.from_jd(r[1][0], tz), transits.from_jd(s[1][0], tz)


def _elong(jd: float) -> float:
    s, _ = forecast._lon_speed(jd, "Sun"); m, _ = forecast._lon_speed(jd, "Moon")
    return (m - s) % 360


def _end(jd: float, fn, unit: float) -> float:
    """First time after jd at which floor(fn/unit) changes (bisection, 1 s)."""
    cur = int(fn(jd) // unit)
    lo, hi = jd, jd + 1.2
    while int(fn(hi) // unit) == cur:
        hi += 0.5
    for _ in range(40):
        mid = (lo + hi) / 2
        if int(fn(mid) // unit) == cur:
            lo = mid
        else:
            hi = mid
    return hi


def panchanga_full(lat: float, lon: float, tz_ref_iso: str, when: str = "") -> dict:
    tz = transits.birth_tz(tz_ref_iso)
    t = transits.when_dt(when, tz)
    rise, sset = _rise_set(t, lat, lon)
    if t < rise:                                    # before sunrise: Vedic day began yesterday
        rise, sset = _rise_set(t - timedelta(days=1), lat, lon)
    nxt = _rise_set(rise + timedelta(days=1), lat, lon)[0]
    wd = rise.weekday()
    jd_r = transits.to_jd(rise)
    mp = lambda jd: forecast._lon_speed(jd, "Moon")[0]
    sp = lambda jd: (forecast._lon_speed(jd, "Moon")[0] + forecast._lon_speed(jd, "Sun")[0]) % 360

    def at(jd):
        d = _elong(jd); ti = int(d // 12); kar = int(d // 6)
        k = ("Kimstughna" if kar == 0 else snapshot.MOVABLE[(kar - 1) % 7] if kar <= 56 else snapshot.FIXED[kar - 57])
        mo = mp(jd)
        return {"tithi": forecast._tithi_name(ti), "tithi_number": ti + 1, "paksha": "Shukla" if ti < 15 else "Krishna",
                "nakshatra": core.NAKSHATRAS[int(mo // (360 / 27))], "yoga": snapshot.YOGA[int(sp(jd) // (360 / 27))], "karana": k}

    def ends(jd):
        f = lambda fn, u: transits.iso(transits.from_jd(_end(jd, fn, u), tz))
        return {"tithi_ends": f(_elong, 12), "nakshatra_ends": f(mp, 360 / 27), "yoga_ends": f(sp, 360 / 27), "karana_ends": f(_elong, 6)}

    day_len = (sset - rise) / 8
    order = {0: 2, 1: 7, 2: 5, 3: 6, 4: 4, 5: 3, 6: 8}              # Rahu kaala 1-based part: Mon..Sun
    yam = {0: 4, 1: 3, 2: 2, 3: 1, 4: 7, 5: 6, 6: 5}
    gul = {0: 6, 1: 5, 2: 4, 3: 3, 4: 2, 5: 1, 6: 7}
    part = lambda k: {"from": transits.iso(rise + day_len * (k - 1)), "to": transits.iso(rise + day_len * k)}
    noon = rise + (sset - rise) / 2
    jd_now = transits.to_jd(t)
    return {"date_local": rise.date().isoformat(), "timezone_of_reference": tz_ref_iso[-6:],
            "sunrise": transits.iso(rise), "sunset": transits.iso(sset), "next_sunrise": transits.iso(nxt),
            "vara": snapshot.VARA[wd], "vara_lord": snapshot.VARA_LORD[wd],
            "at_sunrise": {**at(jd_r), **ends(jd_r)}, "at_time": {"as_of": transits.iso(t), **at(jd_now), **ends(jd_now)},
            "inauspicious_periods": {"rahu_kaala": part(order[wd]), "yamaganda": part(yam[wd]), "gulika_kaala": part(gul[wd])},
            "abhijit_muhurta": {"from": transits.iso(noon - (sset - rise) / 30), "to": transits.iso(noon + (sset - rise) / 30)},
            "conventions": {"vara": "sunrise-based (Vedic day), sidereal Lahiri tithi/nakshatra/yoga/karana",
                            "sunrise": "geometric upper limb with refraction, Moshier",
                            "kaala_periods": "day divided into 8 equal parts from sunrise to sunset (tradition)",
                            "abhijit": "the 8th of 15 daytime muhurtas around local noon (tradition)"}}


# ---------------------------------------------------------------- muhurta (tradition-based scoring)
GOOD_NAK = {"general": {"Ashwini", "Rohini", "Mrigashira", "Pushya", "Uttara Phalguni", "Hasta", "Chitra", "Swati", "Anuradha",
                        "Uttara Ashadha", "Shravana", "Dhanishta", "Shatabhisha", "Uttara Bhadrapada", "Revati"}}
RIKTA = {4, 9, 14}                      # Chaturthi, Navami, Chaturdashi
BAD_YOGA = {"Vishkambha", "Atiganda", "Shula", "Ganda", "Vyaghata", "Vajra", "Vyatipata", "Parigha", "Vaidhriti"}
GOOD_VARA = {"travel": {"Monday", "Wednesday", "Thursday", "Friday"}, "business": {"Wednesday", "Thursday", "Friday"},
             "marriage": {"Monday", "Wednesday", "Thursday", "Friday"}, "general": {"Monday", "Wednesday", "Thursday", "Friday"},
             "study": {"Wednesday", "Thursday", "Friday"}, "housewarming": {"Monday", "Wednesday", "Thursday", "Friday"}}


def muhurta(activity: str, lat: float, lon: float, tz_ref_iso: str, start: str = "", days: int = 7) -> dict:
    tz = transits.birth_tz(tz_ref_iso)
    t0 = transits.when_dt(start, tz).replace(hour=0, minute=0, second=0, microsecond=0)
    kind = activity.lower() if activity.lower() in GOOD_VARA else "general"
    res = []
    for i in range(max(1, min(int(days), 31))):
        d = t0 + timedelta(days=i)
        try:
            p = panchanga_full(lat, lon, tz_ref_iso, transits.iso(d.replace(hour=12)))
        except ValueError:
            continue
        a = p["at_sunrise"]
        score, notes = 0, []
        if p["vara"] in GOOD_VARA[kind]: score += 2; notes.append(f"{p['vara']} is a favoured weekday for {kind} (tradition)")
        else: notes.append(f"{p['vara']} is not among the favoured weekdays for {kind}")
        if a["nakshatra"] in GOOD_NAK["general"]: score += 2; notes.append(f"nakshatra {a['nakshatra']} is classed auspicious")
        else: notes.append(f"nakshatra {a['nakshatra']} is not in the auspicious list")
        n = a["tithi_number"] % 15 or 15
        if n in RIKTA: score -= 2; notes.append(f"tithi {a['tithi']} is a rikta tithi (avoid)")
        elif a["tithi_number"] in (15, 30) : score -= 1; notes.append(f"{a['tithi']} is Purnima/Amavasya (avoided for many starts)")
        else: score += 1; notes.append(f"tithi {a['tithi']} is not rikta")
        if a["yoga"] in BAD_YOGA: score -= 2; notes.append(f"yoga {a['yoga']} is classed inauspicious")
        if a["karana"] == "Vishti": score -= 2; notes.append("karana Vishti (Bhadra) is avoided")
        res.append({"date": p["date_local"], "vara": p["vara"], "score": score, "tithi": a["tithi"], "nakshatra": a["nakshatra"],
                    "yoga": a["yoga"], "karana": a["karana"], "avoid": p["inauspicious_periods"],
                    "best_window": p["abhijit_muhurta"], "notes": notes})
    res.sort(key=lambda r: -r["score"])
    return {"activity": activity, "rules_set": kind, "days": res,
            "conventions": {"tradition": "scores add simple classical rules (weekday, nakshatra, tithi, yoga, karana); "
                                         "lagna, Moon strength and natal compatibility are not scored",
                            "values": "tithi/nakshatra/yoga/karana taken at sunrise; check the *_ends fields of panchanga for changes during the day"}}


# ---------------------------------------------------------------- prashna (horary)
TOPIC = {"career": 10, "job": 10, "money": 2, "wealth": 2, "marriage": 7, "relationship": 7, "health": 6, "education": 4, "children": 5,
         "travel": 9, "property": 4, "lost": 2, "legal": 6, "general": 1}


def prashna(question_iso: str, lat: float, lon: float, topic: str = "general") -> dict:
    chart = engine.natal(question_iso, lat, lon)
    P, H = chart["planets"], {h["house"]: h for h in chart["houses"]}
    h = TOPIC.get(topic.lower(), 1)
    ll, tl = H[1]["lord"], H[h]["lord"]
    from vedic_mcp import yogas
    link = yogas.association(chart, ll, tl) if ll != tl else "same planet"
    return {"question_time": question_iso, "topic": topic, "topic_house": h,
            "lagna": chart["lagna"], "moon": {k: P["Moon"][k] for k in ("sign", "house", "nakshatra", "pada", "dignity")},
            "lagna_lord": {"planet": ll, "house": P[ll]["house"], "sign": P[ll]["sign"], "dignity": P[ll]["dignity"]},
            "topic_house_lord": {"planet": tl, "house": P[tl]["house"], "sign": P[tl]["sign"], "dignity": P[tl]["dignity"]},
            "topic_house_occupants": H[h]["occupants"], "lagna_lord_topic_lord_link": link,
            "retrograde_planets": [n for n in REAL if P[n]["retrograde"]], "chart": chart,
            "conventions": {"method": "chart cast for the moment the question is asked, at the querent's location",
                            "tradition": "Prashna judges the lagna lord, the Moon and the lord of the topic house and their link; "
                                         "the AI interprets, this tool returns the placements",
                            "topic_house_map": "career/job 10, money 2, marriage 7, health 6, education 4, children 5, travel 9"}}
