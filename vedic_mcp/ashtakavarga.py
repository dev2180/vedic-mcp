"""ashtakavarga.py - Parashari Bhinnashtakavarga (BAV) and Sarvashtakavarga (SAV), Layer 1.

Tables are the classical benefic-place lists (BPHS ch. 66-72). Each planet's table totals are checked in the tests
(Sun 48, Moon 49, Mars 39, Mercury 54, Jupiter 56, Venus 52, Saturn 39; SAV 337).
"""
from __future__ import annotations

from vedic_mcp import divisional as dv

REAL = ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"]
CONTRIB = REAL + ["Lagna"]
# BAV[target][contributor] = houses (counted from the contributor) in which the contributor gives a bindu
BAV = {
    "Sun": {"Sun": [1, 2, 4, 7, 8, 9, 10, 11], "Moon": [3, 6, 10, 11], "Mars": [1, 2, 4, 7, 8, 9, 10, 11],
            "Mercury": [3, 5, 6, 9, 10, 11, 12], "Jupiter": [5, 6, 9, 11], "Venus": [6, 7, 12],
            "Saturn": [1, 2, 4, 7, 8, 9, 10, 11], "Lagna": [3, 4, 6, 10, 11, 12]},
    "Moon": {"Sun": [3, 6, 7, 8, 10, 11], "Moon": [1, 3, 6, 7, 10, 11], "Mars": [2, 3, 5, 6, 9, 10, 11],
             "Mercury": [1, 3, 4, 5, 7, 8, 10, 11], "Jupiter": [1, 4, 7, 8, 10, 11, 12],
             "Venus": [3, 4, 5, 7, 9, 10, 11], "Saturn": [3, 5, 6, 11], "Lagna": [3, 6, 10, 11]},
    "Mars": {"Sun": [3, 5, 6, 10, 11], "Moon": [3, 6, 11], "Mars": [1, 2, 4, 7, 8, 10, 11], "Mercury": [3, 5, 6, 11],
             "Jupiter": [6, 10, 11, 12], "Venus": [6, 8, 11, 12], "Saturn": [1, 4, 7, 8, 9, 10, 11],
             "Lagna": [1, 3, 6, 10, 11]},
    "Mercury": {"Sun": [5, 6, 9, 11, 12], "Moon": [2, 4, 6, 8, 10, 11], "Mars": [1, 2, 4, 7, 8, 9, 10, 11],
                "Mercury": [1, 3, 5, 6, 9, 10, 11, 12], "Jupiter": [6, 8, 11, 12],
                "Venus": [1, 2, 3, 4, 5, 8, 9, 11], "Saturn": [1, 2, 4, 7, 8, 9, 10, 11],
                "Lagna": [1, 2, 4, 6, 8, 10, 11]},
    "Jupiter": {"Sun": [1, 2, 3, 4, 7, 8, 9, 10, 11], "Moon": [2, 5, 7, 9, 11], "Mars": [1, 2, 4, 7, 8, 10, 11],
                "Mercury": [1, 2, 4, 5, 6, 9, 10, 11], "Jupiter": [1, 2, 3, 4, 7, 8, 10, 11],
                "Venus": [2, 5, 6, 9, 10, 11], "Saturn": [3, 5, 6, 12], "Lagna": [1, 2, 4, 5, 6, 7, 9, 10, 11]},
    "Venus": {"Sun": [8, 11, 12], "Moon": [1, 2, 3, 4, 5, 8, 9, 11, 12], "Mars": [3, 5, 6, 9, 11, 12],
              "Mercury": [3, 5, 6, 9, 11], "Jupiter": [5, 8, 9, 10, 11], "Venus": [1, 2, 3, 4, 5, 8, 9, 10, 11],
              "Saturn": [3, 4, 5, 8, 9, 10, 11], "Lagna": [1, 2, 3, 4, 5, 8, 9, 11]},
    "Saturn": {"Sun": [1, 2, 4, 7, 8, 10, 11], "Moon": [3, 6, 11], "Mars": [3, 5, 6, 10, 11, 12],
               "Mercury": [6, 8, 9, 10, 11, 12], "Jupiter": [5, 6, 11, 12], "Venus": [6, 11, 12],
               "Saturn": [3, 5, 6, 11], "Lagna": [1, 3, 4, 6, 10, 11]},
}
EXPECTED_TOTAL = {"Sun": 48, "Moon": 49, "Mars": 39, "Mercury": 54, "Jupiter": 56, "Venus": 52, "Saturn": 39}


def compute(chart: dict) -> dict:
    P, ls = chart["planets"], chart["lagna"]["sign_index"]
    pos = {n: P[n]["sign_index"] for n in REAL}
    pos["Lagna"] = ls
    bav = {}
    for t in REAL:
        row = [0] * 12
        who = [[] for _ in range(12)]
        for c in CONTRIB:
            for h in BAV[t][c]:
                s = (pos[c] + h - 1) % 12
                row[s] += 1
                who[s].append("Lg" if c == "Lagna" else c[:2])
        bav[t] = {"bindus_by_sign": row, "contributors_by_sign": who, "total": sum(row)}
    sav_sign = [sum(bav[t]["bindus_by_sign"][s] for t in REAL) for s in range(12)]
    house_of = lambda s: (s - ls) % 12 + 1
    houses = {}
    for s in range(12):
        houses[house_of(s)] = {"sign": dv.SIGNS[s], "sav": sav_sign[s], **{t: bav[t]["bindus_by_sign"][s] for t in REAL}}
    own = {}
    for t in REAL:
        s = pos[t]
        own[t] = {"sign": dv.SIGNS[s], "house": house_of(s), "own_bav_bindus": bav[t]["bindus_by_sign"][s],
                  "sav_in_sign": sav_sign[s]}
    ordered = sorted(range(12), key=lambda s: -sav_sign[s])
    return {"bav": {t: {"bindus_by_house": [bav[t]["bindus_by_sign"][(ls + h) % 12] for h in range(12)],
                        "bindus_by_sign": dict(zip(dv.SIGNS, bav[t]["bindus_by_sign"])), "total": bav[t]["total"]} for t in REAL},
            "sav": {"by_sign": dict(zip(dv.SIGNS, sav_sign)), "by_house": [sav_sign[(ls + h) % 12] for h in range(12)],
                    "total": sum(sav_sign), "average_per_sign": round(sum(sav_sign) / 12, 2)},
            "houses": houses, "planets_in_own_sign": own,
            "strongest_houses": [house_of(s) for s in ordered[:3]], "weakest_houses": [house_of(s) for s in ordered[-3:]],
            "conventions": {"tables": "Parashari BAV tables; Rahu/Ketu/Uranus etc. excluded",
                            "reductions": "trikona and ekadhipatya shodhana (and pindas) are not computed",
                            "houses": "numbered from the Lagna sign (whole-sign)",
                            "reading_note": "SAV above 28 in a house is conventionally 'supportive', below 25 'weak'; "
                                            "these thresholds are traditional rules of thumb, not calculations"}}
