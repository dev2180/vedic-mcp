"""prashna_rec.py - recursive prashna (prashna of the prashna).

One chart, cast for the moment and place the question is received, is never recomputed. Level 0 scores the 12 houses from the
lagna to find what the question is about. The winning house then becomes the reference (house 1) and the SAME planets are scored
again in that rotated frame, and so on. Original house for relative house N from reference H:  (H + N - 2) mod 12 + 1.

Everything is a transparent, configurable count (CONFIG). The weights are a starting model, not an established truth: the
`validate` function and scripts/validate_prashna.py exist so they can be tested on charts whose real question is known.
"""
from __future__ import annotations

from vedic_mcp import engine
from vedic_mcp.layouts import SIGNS

MAX_DEPTH = 8
PLANETS = engine.PLANETS
BENEFIC = ("Jupiter", "Venus", "Mercury", "Moon")
TOPIC = {1: "self, body, the person's own situation", 2: "money, family, speech, food", 3: "effort, courage, siblings, communication, short trips",
         4: "home, mother, property, peace of mind, study", 5: "children, learning, creativity, romance, merit",
         6: "work routine, debts, illness, enemies, service", 7: "partner, marriage, deals, business partnerships",
         8: "sudden change, secrets, inheritance, crisis, research", 9: "luck, teachers, long journeys, belief, father",
         10: "career, status, public life, action", 11: "gains, friends, networks, fulfilment of wishes",
         12: "losses, sleep, isolation, foreign lands, spending, endings"}
SHORT = {1: "self", 2: "money and family", 3: "effort and communication", 4: "home and peace of mind", 5: "children, learning, romance",
         6: "work, debts, health", 7: "partnership", 8: "crisis and hidden matters", 9: "fortune and belief", 10: "career",
         11: "gains and networks", 12: "losses and foreign matters"}
DIGNITY_MULT = {"exalted": 1.25, "moolatrikona": 1.2, "own": 1.2, "friend": 1.05, "neutral": 1.0, "enemy": 0.9, "debilitated": 0.75}
NAK_LORDS = ["Ketu", "Venus", "Sun", "Moon", "Mars", "Rahu", "Jupiter", "Saturn", "Mercury"]

# Weights and thresholds. Any key can be overridden by the caller (JSON object of key: number).
CONFIG = {
    "moon_in": 6.0,               # A. the Moon's own house, the primary significator of the mind
    "moon_dispositor_in": 2.0,    # A. house holding the lord of the Moon's sign
    "moon_nakshatra_lord_in": 1.0,  # A. house holding the lord of the Moon's nakshatra
    "moon_aspect": 1.5,           # A. house the Moon looks at (7th from it)
    "moon_company": 0.5,          # A. per planet joined with or looking at the Moon, added to the Moon's house
    "ref_lord_in": 4.0,           # B. house holding the lord of the reference house
    "ref_lord_aspect": 1.0,       # B. houses the reference lord looks at
    "lord_link": 1.0,             # B. a house whose lord is joined with, or in mutual aspect with, the reference lord
    "occupant": 1.0,              # C. per planet sitting in the house (scaled by its dignity)
    "house_lord": 1.5,            # D. the house's own lord, scaled by that lord's dignity
    "lord_in_kendra_trikona": 0.75,  # D. the lord sits in house 1, 4, 5, 7, 9 or 10 from the reference
    "lord_moon_tie": 1.0,         # D. the lord is joined with, or looks at, the Moon
    "lord_sees_own_house": 1.0,   # D. the lord looks at its own house
    "aspect_on_house": 0.5,       # E. per planet looking at the house (scaled by its dignity)
    "close_ratio": 0.05,          # stop: top two within this share of the top score
    "medium_ratio": 0.10,         # confidence Medium from this lead
    "high_ratio": 0.25,           # confidence High from this lead (and 3 factor groups)
    "min_groups": 2.0,            # stop: the winner needs at least this many of the 5 factor groups
}
GROUPS = ("Moon", "reference lord", "occupants", "house lord", "aspects")


def parse_weights(text: str) -> dict:
    """Merge a JSON object of overrides over CONFIG; unknown keys and non-numbers are errors."""
    import json
    cfg = dict(CONFIG)
    if text and text.strip():
        try:
            extra = json.loads(text)
        except ValueError as e:
            raise ValueError(f"weights must be a JSON object such as {{\"moon_in\": 8}}: {e}")
        if not isinstance(extra, dict):
            raise ValueError("weights must be a JSON object such as {\"moon_in\": 8}")
        for k, v in extra.items():
            if k not in CONFIG:
                raise ValueError(f"unknown weight '{k}'; valid keys: {', '.join(CONFIG)}")
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 <= v <= 50:
                raise ValueError(f"weight '{k}' must be a number from 0 to 50")
            cfg[k] = float(v)
    return cfg


def _orig(rel: int, ref_house: int) -> int:
    return (ref_house + rel - 2) % 12 + 1


def _ordinal(n: int) -> str:
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def _setup(chart: dict) -> dict:
    pl = chart["planets"]
    sign = {p: pl[p]["sign_index"] for p in PLANETS}
    dig = {p: engine.dignity(p, sign[p], pl[p].get("degree_in_sign")) for p in PLANETS}
    mult = {p: DIGNITY_MULT.get(dig[p] or "neutral", 1.0) for p in PLANETS}
    looks = {p: {(sign[p] + k - 1) % 12 for k in engine.ASPECT_HOUSES[p]} for p in PLANETS}   # signs each planet looks at
    return {"sign": sign, "dig": dig, "mult": mult, "looks": looks, "pl": pl}


def _read(S: dict, lag: int, ref_house: int, cfg: dict) -> dict:
    """Score the 12 houses of the frame whose house 1 is original house `ref_house` (a house of the fixed chart)."""
    sign, mult, dig, looks, pl = S["sign"], S["mult"], S["dig"], S["looks"], S["pl"]
    ref = (lag + ref_house - 1) % 12                       # sign of the reference house
    hs = lambda sg: (sg - ref) % 12 + 1                    # noqa: E731  house in this frame of a sign
    house = {p: hs(sign[p]) for p in PLANETS}
    lord = {h: engine.SIGN_LORD[(ref + h - 1) % 12] for h in range(1, 13)}
    score = {h: 0.0 for h in range(1, 13)}
    grp = {h: {g: 0.0 for g in GROUPS} for h in range(1, 13)}
    why: dict[int, list] = {h: [] for h in range(1, 13)}

    def give(h, g, pts, text):
        if pts <= 0:
            return
        score[h] += pts
        grp[h][g] += pts
        why[h].append(f"{text} (+{pts:.2f})".replace(".00)", ")"))

    def dtxt(p):
        return f" [{dig[p]}]" if dig[p] and dig[p] not in ("neutral",) else ""

    # A. the Moon
    moon = "Moon"
    give(house[moon], "Moon", cfg["moon_in"] * mult[moon], f"the Moon, the mind, is here{dtxt(moon)}")
    disp = engine.SIGN_LORD[sign[moon]]
    if disp != moon:
        give(house[disp], "Moon", cfg["moon_dispositor_in"] * mult[disp], f"{disp}, lord of the Moon's sign, is here{dtxt(disp)}")
    nl = NAK_LORDS[int(pl[moon]["longitude"] // (360 / 27)) % 9] if "longitude" in pl[moon] else None
    if nl and nl != moon:
        give(house[nl], "Moon", cfg["moon_nakshatra_lord_in"], f"{nl}, lord of the Moon's nakshatra, is here")
    give(hs((sign[moon] + 6) % 12), "Moon", cfg["moon_aspect"], "the Moon looks at this house")
    company = [p for p in PLANETS if p != moon and (sign[p] == sign[moon] or sign[moon] in looks[p])]
    if company:
        give(house[moon], "Moon", cfg["moon_company"] * len(company), f"{', '.join(company)} join or look at the Moon")
    # B. reference lord
    rl = lord[1]
    give(house[rl], "reference lord", cfg["ref_lord_in"] * mult[rl], f"{rl}, lord of the reference house, is here{dtxt(rl)}")
    for sg in looks[rl]:
        if hs(sg) != house[rl]:
            give(hs(sg), "reference lord", cfg["ref_lord_aspect"], f"{rl}, the reference lord, looks at this house")
    for h in range(1, 13):
        lh = lord[h]
        if lh != rl and (sign[lh] == sign[rl] or (sign[rl] in looks[lh] and sign[lh] in looks[rl])):
            give(h, "reference lord", cfg["lord_link"], f"its lord {lh} is joined with, or in mutual aspect with, {rl}")
    # C. occupants
    for p in PLANETS:
        give(house[p], "occupants", cfg["occupant"] * mult[p], f"{p} is here{dtxt(p)} ({'benefic' if p in BENEFIC else 'malefic'})")
    # D. each house's own lord
    for h in range(1, 13):
        lh = lord[h]
        give(h, "house lord", cfg["house_lord"] * mult[lh], f"its lord {lh} is in house {house[lh]}{dtxt(lh)}")
        if house[lh] in (1, 4, 5, 7, 9, 10):
            give(h, "house lord", cfg["lord_in_kendra_trikona"], f"its lord {lh} stands in a strong house ({house[lh]})")
        if lh != moon and (sign[lh] == sign[moon] or sign[moon] in looks[lh] or sign[lh] in looks[moon]):
            give(h, "house lord", cfg["lord_moon_tie"], f"its lord {lh} is tied to the Moon")
        if (ref + h - 1) % 12 in looks[lh]:
            give(h, "house lord", cfg["lord_sees_own_house"], f"its lord {lh} looks at it")
    # E. aspects on the house
    for h in range(1, 13):
        sg = (ref + h - 1) % 12
        for p in PLANETS:
            if sg in looks[p] and sign[p] != sg:
                give(h, "aspects", cfg["aspect_on_house"] * mult[p], f"{p} looks at it")
    ranked = sorted(score, key=lambda h: (-round(score[h], 6), h))
    top, second = ranked[0], ranked[1]
    gap = score[top] - score[second]
    ratio = gap / score[top] if score[top] else 0.0
    groups = [g for g in GROUPS if grp[top][g] > 0]
    if ratio >= cfg["high_ratio"] and len(groups) >= 3:
        conf = "High"
    elif ratio >= cfg["medium_ratio"] and len(groups) >= 2:
        conf = "Medium"
    else:
        conf = "Low"
    problems = []
    if ratio < cfg["close_ratio"]:
        problems.append("the top two houses are too close to separate")
    if len(groups) < cfg["min_groups"]:
        problems.append(f"the winner is supported by only {len(groups)} of the 5 factor groups")
    return {"score": score, "ranked": ranked, "why": why, "grp": grp, "top": top, "second": second, "gap": gap, "ratio": ratio,
            "groups": groups, "confidence": conf, "problems": problems, "moon_house": house[moon], "ref_lord": rl,
            "ref_lord_house": house[rl], "ref_sign": ref}


def analyze(chart: dict, depth: int = 3, asked_house: int = 0, weights: str = "") -> dict:
    if not 1 <= int(depth) <= MAX_DEPTH:
        raise ValueError(f"depth must be 1 to {MAX_DEPTH}")
    if asked_house and not 1 <= int(asked_house) <= 12:
        raise ValueError("asked_house must be 1 to 12 (the house of the original chart the question belongs to), or 0 if not known")
    cfg = parse_weights(weights)
    asked = int(asked_house or 0)
    lag = chart["lagna"]["sign_index"]
    S = _setup(chart)
    ref_house, used, levels, stop = 1, [1], [], None
    for k in range(int(depth)):
        r = _read(S, lag, ref_house, cfg)
        top_orig = _orig(r["top"], ref_house)
        lv = {"level": k,
              "reference": "original lagna" if k == 0 else f"original {_ordinal(ref_house)} house",
              "reference_original_house": ref_house, "reference_sign": SIGNS[r["ref_sign"]],
              "selected_house_in_frame": r["top"], "selected_original_house": top_orig,
              "signification": TOPIC[top_orig], "short": SHORT[top_orig],
              "runner_up_original_house": _orig(r["second"], ref_house),
              "top_points": round(r["score"][r["top"]], 2), "runner_up_points": round(r["score"][r["second"]], 2),
              "score_difference": round(r["gap"], 2), "lead_ratio": round(r["ratio"], 3), "confidence": r["confidence"],
              "factor_groups_supporting_winner": r["groups"],
              "reasons": r["why"][r["top"]][:8],
              "runner_up_reasons": r["why"][r["second"]][:4],
              "moon_in_frame_house": r["moon_house"], "reference_lord": {"planet": r["ref_lord"], "house_in_frame": r["ref_lord_house"]},
              "all_houses": [{"house_in_frame": h, "original_house": _orig(h, ref_house), "points": round(r["score"][h], 2)} for h in range(1, 13)]}
        if asked:
            rel = (asked - ref_house) % 12 + 1
            rank = r["ranked"].index(rel) + 1
            lv["asked_house"] = {"original_house": asked, "house_in_frame": rel, "rank": rank, "points": round(r["score"][rel], 2),
                                 "selected_by_algorithm_original": top_orig, "is_selected": rel == r["top"]}
        levels.append(lv)
        if r["problems"]:
            stop = f"stopped after level {k}: " + " and ".join(r["problems"]) + ". Deeper levels would rest on a weak selection."
            lv["warning"] = "weak selection: " + " and ".join(r["problems"])
            break
        if k + 1 == int(depth):
            stop = f"stopped at the requested depth ({depth})"
            break
        if top_orig in used:
            stop = (f"stopped after level {k}: the selection points back to original house {top_orig}, already used as a "
                    "reference, so more levels would only repeat")
            break
        used.append(top_orig)
        ref_house = top_orig
    rows = [{"level": l["level"], "reference_lagna": l["reference"], "selected_house": f"{_ordinal(l['selected_house_in_frame'])} "
             f"from it (original {_ordinal(l['selected_original_house'])})", "signification": l["short"], "confidence": l["confidence"]}
            for l in levels]
    md = ["| Level | Reference Lagna | Selected House | Signification | Confidence |", "|---|---|---|---|---|"]
    md += [f"| {x['level']} | {x['reference_lagna']} | {x['selected_house']} | {x['signification']} | {x['confidence']} |" for x in rows]
    pl = chart["planets"]
    out = {"original_chart": {"lagna": SIGNS[lag],
                              "planets": [{"planet": p, "sign": SIGNS[pl[p]["sign_index"]], "house": (pl[p]["sign_index"] - lag) % 12 + 1,
                                           "nakshatra": pl[p].get("nakshatra"), "pada": pl[p].get("pada"),
                                           "dignity": S["dig"][p], "retrograde": bool(pl[p].get("retrograde"))} for p in PLANETS],
                              "note": "cast once for the question moment and place; never recomputed during the recursion"},
           "levels": levels, "table": rows, "table_markdown": "\n".join(md),
           "chain": " -> ".join(f"{l['short']} ({_ordinal(l['selected_original_house'])})" for l in levels),
           "stopped": stop,
           "weights_used": {k: cfg[k] for k in CONFIG},
           "method": ("Frame rotation only: for reference house H, house N of the frame is original house (H + N - 2) mod 12 + 1. Each house "
                      "scores from five groups: the Moon (mind), the reference lord, occupants, the house's own lord, and aspects "
                      "(Parashari graha drishti, scaled by dignity). Planetary strength here is dignity only; shadbala is not used."),
           "how_to_read": ("Level 0 is the likely subject of the question. Each deeper level is the layer inside that subject. Treat "
                           "Low confidence as 'unclear', not as an answer, and a stopped chain as the honest limit of this chart. "
                           "These weights are an untested starting model, so present results as a tradition-based indication.")}
    if asked:
        ranks = [l["asked_house"]["rank"] for l in levels]
        trend = ("more prominent in deeper levels" if ranks[-1] < ranks[0] else
                 "less prominent in deeper levels" if ranks[-1] > ranks[0] else "equally prominent at the first and last level")
        out["question_verification"] = {
            "asked_original_house": asked, "ranks_by_level": ranks,
            "points_by_level": [l["asked_house"]["points"] for l in levels],
            "selected_original_house_by_level": [l["selected_original_house"] for l in levels],
            "level0_rank": ranks[0], "level0_selected_it": levels[0]["asked_house"]["is_selected"],
            "in_top3_at_level0": ranks[0] <= 3, "in_top3_at_any_level": any(x <= 3 for x in ranks),
            "named_by_the_chain": any(l["selected_original_house"] == asked for l in levels), "trend": trend}
    return out


def validate(cases: list, weights: str = "", depth: int = 3) -> dict:
    """Score the method on known cases. Each case: {"chart": <engine.natal chart>, "house": 1-12 (house the question was really about)}.

    Reports top-1 and top-3 accuracy at level 0, the mean rank of the real house, how often the chain names it, stability (share
    of chains that ran to the requested depth without stopping), and two baselines: the Moon's house alone, and chance.
    """
    n = top1 = top3 = chain_hit = full = moon_base = moon_top3 = 0
    ranks = []
    for c in cases:
        a = analyze(c["chart"], depth=depth, asked_house=c["house"], weights=weights)
        l0 = a["levels"][0]
        rank = l0["asked_house"]["rank"]
        ranks.append(rank)
        n += 1
        top1 += rank == 1
        top3 += rank <= 3
        chain_hit += a["question_verification"]["named_by_the_chain"]
        full += len(a["levels"]) == depth and not any("warning" in l for l in a["levels"])
        moon_h = (c["chart"]["planets"]["Moon"]["sign_index"] - c["chart"]["lagna"]["sign_index"]) % 12 + 1
        moon_base += moon_h == c["house"]
        moon_top3 += (moon_h - c["house"]) % 12 in (0, 4, 8)      # Moon in the house or a trine from it
    if not n:
        raise ValueError("no cases given")
    f = lambda x: round(x / n, 3)   # noqa: E731
    return {"cases": n, "level0_top1": f(top1), "level0_top3": f(top3), "mean_rank_of_real_house": round(sum(ranks) / n, 2),
            "chain_names_real_house": f(chain_hit), "stable_chains": f(full),
            "baseline_moon_house_only_top1": f(moon_base), "baseline_moon_house_or_trine": f(moon_top3),
            "chance_top1": round(1 / 12, 3), "chance_top3": 0.25,
            "note": "needs many cases before any difference from chance means anything"}
