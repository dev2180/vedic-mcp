"""yogas.py - classical yoga detection with the rule shown and the evidence listed (Layer 2).

Each result states: the classical rule, whether it is formed, the exact evidence from the chart, factors that weaken or
cancel it (combustion, debilitation, dusthana placement) and how the planets sit in D9. It does not say what the yoga
"gives": that is interpretation, left to the AI.
"""
from __future__ import annotations

from vedic_mcp import divisional as dv
from vedic_mcp import engine

REAL = ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"]
KENDRA, TRIKONA, DUSTHANA = (1, 4, 7, 10), (1, 5, 9), (6, 8, 12)
MAHAPURUSHA = {"Mars": "Ruchaka", "Mercury": "Bhadra", "Jupiter": "Hamsa", "Venus": "Malavya", "Saturn": "Sasha"}
VIPARITA = {6: "Harsha", 8: "Sarala", 12: "Vimala"}


def _rel_houses(a: int, b: int) -> int:
    return (b - a) % 12 + 1


def _asp(chart: dict, a: str, b: str) -> bool:
    """a aspects b by graha drishti (whole sign)."""
    P = chart["planets"]
    return any((P[a]["sign_index"] + k - 1) % 12 == P[b]["sign_index"] for k in engine.ASPECT_HOUSES[a])


def association(chart: dict, a: str, b: str) -> str | None:
    P = chart["planets"]
    if a == b:
        return None
    if P[a]["sign_index"] == P[b]["sign_index"]:
        return "conjunction"
    if engine.SIGN_LORD[P[a]["sign_index"]] == b and engine.SIGN_LORD[P[b]["sign_index"]] == a:
        return "exchange (parivartana)"
    x, y = _asp(chart, a, b), _asp(chart, b, a)
    if x and y:
        return "mutual aspect"
    if x or y:
        return f"{a if x else b} aspects {b if x else a} (one-way)"
    return None


def _weak(chart: dict, p: str) -> list:
    q = chart["planets"][p]
    w = []
    if q["dignity"] == "debilitated": w.append("debilitated")
    if q.get("combust"): w.append("combust")
    if q["house"] in DUSTHANA: w.append(f"in dusthana (house {q['house']})")
    return w


def _d9(chart: dict, p: str) -> dict:
    lon = chart["planets"][p]["longitude"]
    s = dv.amsa(lon, 9)["sign_index"]
    return {"navamsa_sign": dv.SIGNS[s], "dignity": engine.dignity(p, s) if p in engine.EXALT else None}


def analyze(chart: dict) -> dict:
    P, H = chart["planets"], chart["houses"]
    ls = chart["lagna"]["sign_index"]
    ms = P["Moon"]["sign_index"]
    lord = {h["house"]: h["lord"] for h in H}
    out = []

    def add(name, category, rule, formed, evidence, planets=(), caveats=()):
        item = {"name": name, "category": category, "rule": rule, "formed": bool(formed), "evidence": evidence}
        if formed:
            item["planets"] = list(planets)
            item["weakening_factors"] = {p: _weak(chart, p) for p in planets if p in P and _weak(chart, p)}
            item["navamsa_of_planets"] = {p: _d9(chart, p) for p in planets if p in engine.EXALT}
            if caveats:
                item["caveats"] = list(caveats)
        out.append(item)

    # ---- Pancha Mahapurusha
    for p, nm in MAHAPURUSHA.items():
        q = P[p]
        good = q["dignity"] in ("own sign", "exalted", "moolatrikona")
        kl = q["house"] in KENDRA
        km = _rel_houses(ms, q["sign_index"]) in KENDRA
        add(f"{nm} Yoga (Pancha Mahapurusha: {p})", "mahapurusha",
            f"{p} in its own or exalted sign AND in a kendra (1,4,7,10) from the Lagna",
            good and kl, f"{p} is {q['dignity']} in {q['sign']}, house {q['house']}"
            + (" (kendra from Moon as well)" if km and good else ""), [p],
            ["formed only from the Moon, not the Lagna"] if good and km and not kl else [])
    # ---- Gaja Kesari
    jm = _rel_houses(ms, P["Jupiter"]["sign_index"])
    add("Gaja Kesari Yoga", "moon", "Jupiter in a kendra (1,4,7,10) from the Moon", jm in KENDRA,
        f"Jupiter is house {jm} from the Moon", ["Jupiter", "Moon"])
    # ---- Budha-Aditya
    same = P["Sun"]["sign_index"] == P["Mercury"]["sign_index"]
    sep = abs(P["Sun"]["longitude"] - P["Mercury"]["longitude"])
    add("Budha-Aditya Yoga", "conjunction", "Sun and Mercury in the same sign", same,
        f"Sun and Mercury in {P['Sun']['sign']}, separation {sep:.1f} deg", ["Sun", "Mercury"],
        ["Mercury is combust (within its orb), which classical texts say reduces the yoga"] if same and P["Mercury"].get("combust") else [])
    # ---- Chandra-Mangala
    cm = association(chart, "Moon", "Mars")
    add("Chandra-Mangala Yoga", "conjunction", "Moon and Mars conjoin or aspect each other mutually",
        cm in ("conjunction", "mutual aspect"), f"Moon-Mars: {cm or 'no association'}", ["Moon", "Mars"])
    # ---- Moon-based flanking yogas
    two = [n for n in REAL if n not in ("Sun", "Moon") and (P[n]["sign_index"] - ms) % 12 == 1]
    twelve = [n for n in REAL if n not in ("Sun", "Moon") and (P[n]["sign_index"] - ms) % 12 == 11]
    withm = [n for n in REAL if n not in ("Sun", "Moon") and P[n]["sign_index"] == ms]
    add("Sunapha Yoga", "moon", "a graha (not the Sun) in the 2nd sign from the Moon", bool(two) and not twelve,
        f"in 2nd from Moon: {two or 'none'}", two + ["Moon"])
    add("Anapha Yoga", "moon", "a graha (not the Sun) in the 12th sign from the Moon", bool(twelve) and not two,
        f"in 12th from Moon: {twelve or 'none'}", twelve + ["Moon"])
    add("Durudhara Yoga", "moon", "grahas (not the Sun) in both the 2nd and the 12th from the Moon", bool(two and twelve),
        f"2nd: {two or 'none'}; 12th: {twelve or 'none'}", two + twelve + ["Moon"])
    kema = not two and not twelve and not withm
    cancel = []
    if kema:
        kend = [n for n in REAL if n != "Moon" and P[n]["house"] in KENDRA]
        if kend: cancel.append(f"a graha in a kendra from the Lagna ({', '.join(kend)})")
        if _rel_houses(ms, P["Jupiter"]["sign_index"]) in KENDRA or _asp(chart, "Jupiter", "Moon"):
            cancel.append("Moon is with or aspected by Jupiter / Jupiter in a kendra from the Moon")
    add("Kemadruma Yoga", "moon", "no graha (except Sun, nodes) in the 2nd or 12th from the Moon or with it",
        kema, "no graha around the Moon" if kema else "the Moon has company", ["Moon"],
        [f"classical cancellations present: {'; '.join(cancel)}"] if kema and cancel else [])
    # ---- Adhi, Amala, Saraswati
    adhi = [n for n in ("Mercury", "Venus", "Jupiter") if _rel_houses(ms, P[n]["sign_index"]) in (6, 7, 8)]
    add("Adhi Yoga", "moon", "benefics (Mercury, Venus, Jupiter) in the 6th, 7th or 8th from the Moon", len(adhi) >= 2,
        f"benefics in 6/7/8 from Moon: {adhi or 'none'}", adhi + ["Moon"])
    tenth = [n for n in ("Mercury", "Venus", "Jupiter", "Moon") if P[n]["house"] == 10]
    add("Amala Yoga", "benefic", "only benefics in the 10th house from the Lagna", bool(tenth)
        and not [n for n in REAL if P[n]["house"] == 10 and n not in ("Mercury", "Venus", "Jupiter", "Moon")],
        f"10th house occupants: {[n for n in REAL if P[n]['house'] == 10] or 'none'}", tenth)
    sar = [n for n in ("Jupiter", "Venus", "Mercury") if P[n]["house"] in (1, 2, 4, 5, 7, 9, 10)]
    add("Saraswati Yoga", "benefic", "Jupiter, Venus and Mercury all in kendra, trikona or the 2nd house",
        len(sar) == 3, f"Jupiter H{P['Jupiter']['house']}, Venus H{P['Venus']['house']}, Mercury H{P['Mercury']['house']}",
        ["Jupiter", "Venus", "Mercury"])
    # ---- Raja yogas
    yk = []
    for p in ("Mars", "Mercury", "Jupiter", "Venus", "Saturn"):
        ks = [h for h in KENDRA if lord[h] == p and h != 1]
        ts = [h for h in TRIKONA if lord[h] == p and h != 1]
        if ks and ts: yk.append((p, ks, ts))
    add("Yogakaraka", "raja", "one planet rules both a kendra (4,7,10) and a trikona (5,9)", bool(yk),
        "; ".join(f"{p} rules kendra {k} and trikona {t}" for p, k, t in yk) or "none", [x[0] for x in yk])
    rj = []
    seen = set()
    for hk in KENDRA:
        for ht in TRIKONA:
            if hk == ht: continue
            a, b = lord[hk], lord[ht]
            if a == b or frozenset((a, b)) in seen: continue
            asc = association(chart, a, b)
            if asc:
                seen.add(frozenset((a, b)))
                rj.append({"kendra_lord": f"{a} (H{hk})", "trikona_lord": f"{b} (H{ht})", "association": asc})
    add("Raja Yoga (kendra lord with trikona lord)", "raja",
        "the lord of a kendra and the lord of a trikona are associated by conjunction, exchange or aspect",
        bool(rj), rj if rj else "no kendra-lord / trikona-lord association", sorted({p.split(' ')[0] for r in rj for p in (r['kendra_lord'], r['trikona_lord'])}),
        ["one-way aspects are weaker than conjunction, exchange or mutual aspect"] if any("one-way" in r["association"] for r in rj) else [])
    dk = association(chart, lord[9], lord[10]) if lord[9] != lord[10] else "same lord"
    add("Dharma-Karmadhipati Yoga", "raja", "the 9th and 10th lords are associated (or the same planet)", bool(dk),
        f"9th lord {lord[9]}, 10th lord {lord[10]}: {dk or 'no association'}", [lord[9], lord[10]])
    # ---- Dhana
    dh, seen = [], set()
    for h1, h2 in [(1, 2), (1, 5), (1, 9), (1, 11), (2, 5), (2, 9), (2, 11), (5, 9), (5, 11), (9, 11)]:
        a, b = lord[h1], lord[h2]
        if a == b or frozenset((a, b)) in seen: continue
        asc = association(chart, a, b)
        if asc:
            seen.add(frozenset((a, b)))
            dh.append({"lords": f"{a} (H{h1}) + {b} (H{h2})", "association": asc})
    add("Dhana Yoga", "wealth", "lords of the wealth houses (1, 2, 5, 9, 11) associated with each other", bool(dh),
        dh if dh else "no wealth-house lord association", sorted({x.split(' ')[0] for d in dh for x in d["lords"].split(" + ")}))
    # ---- Viparita Raja
    for h in DUSTHANA:
        l = lord[h]
        pl = P[l]["house"]
        other = pl in DUSTHANA and pl != h
        add(f"{VIPARITA[h]} Viparita Raja Yoga", "raja",
            f"the lord of the {h}th is placed in a different dusthana (6th, 8th or 12th)", other,
            f"{l} (lord of {h}) is in house {pl}", [l],
            ["the lord sits in its own dusthana house; some texts count this, most require a different dusthana"] if pl == h else
            ["the lord must not also be strong by kendra/trikona rulership or exaltation, which reduces the yoga in some texts"])
    # ---- Neecha Bhanga
    for p in ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"):
        q = P[p]
        if q["dignity"] != "debilitated":
            continue
        sign = q["sign_index"]
        disp = engine.SIGN_LORD[sign]
        exl = engine.SIGN_LORD[engine.EXALT[p][0]]
        conds = []
        def kend(x):
            return P[x]["house"] in KENDRA or _rel_houses(ms, P[x]["sign_index"]) in KENDRA
        if disp != p and kend(disp):
            conds.append(f"dispositor {disp} is in a kendra from the Lagna or the Moon (house {P[disp]['house']} / {_rel_houses(ms, P[disp]['sign_index'])})")
        if exl != p and kend(exl):
            conds.append(f"lord of the exaltation sign ({exl}) is in a kendra from the Lagna or the Moon")
        if disp != p and _asp(chart, disp, p):
            conds.append(f"the dispositor {disp} aspects {p}")
        if disp != p and P[disp]["sign_index"] == sign:
            conds.append(f"{p} is conjunct its dispositor {disp}")
        if exl != p and P[exl]["sign_index"] == sign:
            conds.append(f"{p} is conjunct the lord of its exaltation sign ({exl})")
        nav = dv.amsa(q["longitude"], 9)["sign_index"]
        if engine.dignity(p, nav) == "exalted":
            conds.append(f"{p} is exalted in the navamsa")
        add(f"Neecha Bhanga ({p})", "cancellation",
            "a debilitated planet's debility is cancelled when its dispositor or its exaltation-sign lord is in a kendra from the "
            "Lagna or Moon, the dispositor aspects it, it is conjunct that lord, or it is exalted in the navamsa",
            bool(conds), conds if conds else f"{p} is debilitated in {q['sign']} and none of the cancellation conditions hold", [p, disp],
            [f"{len(conds)} of 6 conditions hold; texts differ on how many are needed" if conds else
             f"{p} remains debilitated (no cancellation found)"])
    # ---- Parivartana
    for i, a in enumerate(REAL):
        for b in REAL[i + 1:]:
            if association(chart, a, b) == "exchange (parivartana)":
                hs = (P[a]["house"], P[b]["house"])
                kind = "dainya" if any(h in DUSTHANA for h in hs) else "khala" if 3 in hs else "maha"
                add(f"Parivartana Yoga ({a}-{b})", "exchange", "two planets in each other's signs", True,
                    f"{a} in {P[a]['sign']} (H{hs[0]}), {b} in {P[b]['sign']} (H{hs[1]}); classed {kind}", [a, b])
    # ---- Kala Sarpa
    r = P["Rahu"]["longitude"]
    side = {((P[n]["longitude"] - r) % 360) < 180 for n in REAL}
    add("Kala Sarpa (Kala Sarpa Dosha)", "dosha", "all seven grahas lie on one side of the Rahu-Ketu axis", len(side) == 1,
        "all seven on one side" if len(side) == 1 else "grahas on both sides of the axis", REAL)
    formed = [y for y in out if y["formed"]]
    return {"yogas": out, "formed_count": len(formed), "formed_names": [y["name"] for y in formed],
            "conventions": {"scope": "D1 (rasi) chart only, whole-sign aspects",
                            "neecha_bhanga": "conditions checked: dispositor/exaltation-lord in kendra from Lagna or Moon, dispositor aspect, "
                                             "conjunction with those lords, navamsa exaltation",
                            "raja_yoga": "kendra lord x trikona lord association; the Lagna lord counts as both",
                            "note": "presence of a yoga is a rule match, not a prediction; results weakened by combustion, "
                                    "debilitation or dusthana placement are flagged per yoga"}}
