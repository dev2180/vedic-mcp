"""Phase 1/2 checks against Dev's chart (reference values from the saved chart note)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from vedic_mcp import ashtakavarga as av
from vedic_mcp import engine
from vedic_mcp import p2
from vedic_mcp import strength
from vedic_mcp import yogas

B, LA, LO = "2004-03-22T20:50:00+05:30", 28.9845, 77.7064
C = engine.natal(B, LA, LO)


def test_ashtakavarga_totals():
    for t, tot in av.EXPECTED_TOTAL.items():
        assert sum(len(v) for v in av.BAV[t].values()) == tot
    r = av.compute(C)
    assert r["sav"]["total"] == 337 and len(r["sav"]["by_house"]) == 12
    assert all(r["bav"][t]["total"] == av.EXPECTED_TOTAL[t] for t in av.EXPECTED_TOTAL)


def test_arudhas_match_reference():
    a = p2.arudha(C)["arudhas"]
    assert (a["A1"]["sign"], a["A2"]["sign"], a["A7"]["sign"], a["A12"]["sign"]) == ("Cancer", "Leo", "Gemini", "Gemini")


def test_karakas_and_karakamsha():
    k = {n: v["planet"] for n, v in p2.chara_karakas(C, True).items()}
    assert k["Atmakaraka"] == "Moon" and k["Darakaraka"] == "Mars" and k["Putrakaraka"] == "Rahu"
    assert p2.spiritual(C)["karakamsha"]["sign"] == "Pisces"


def test_yogas_have_rules_and_evidence():
    r = yogas.analyze(C)
    assert r["yogas"] and all("rule" in y and "evidence" in y for y in r["yogas"])
    assert any(y["name"].startswith("Parivartana") for y in r["yogas"] if y["formed"])
    assert r["formed_count"] == len(r["formed_names"])


def test_shadbala_structure():
    s = strength.shadbala(C, B, LA, LO)
    assert set(s["planets"]) == set(strength.REAL)
    for p in s["planets"].values():
        assert p["total_virupas"] > 0 and "ishta_phala" in p


def test_panchanga_sunrise_based():
    p = p2.panchanga_full(LA, LO, B, "2026-12-04T05:00:00+05:30")     # before sunrise: still Thursday
    assert p["vara"] == "Thursday" and p["date_local"] == "2026-12-03"
    q = p2.panchanga_full(LA, LO, B, "2026-12-04T14:00:00+05:30")
    assert q["vara"] == "Friday" and q["sunrise"] < q["sunset"]
    assert q["at_time"]["tithi_ends"] > q["at_time"]["as_of"]


def test_muhurta_and_prashna():
    m = p2.muhurta("travel", LA, LO, B, "2026-12-05", 4)
    assert len(m["days"]) == 4 and all(d["notes"] for d in m["days"])
    pr = p2.prashna("2026-12-04T14:30:00+05:30", LA, LO, "career")
    assert pr["topic_house"] == 10 and "lagna_lord" in pr


def test_ashtakavarga_matches_published_worked_example():
    """Worked example from a published Ashtakavarga lesson (houses counted from the Lagna)."""
    H = {"Sun": 12, "Moon": 7, "Mars": 12, "Mercury": 12, "Jupiter": 3, "Venus": 11, "Saturn": 3}
    chart = {"lagna": {"sign_index": 0}, "planets": {n: {"sign_index": h - 1} for n, h in H.items()}}
    r = av.compute(chart)
    pub = {"Sun": [4, 1, 4, 5, 3, 4, 3, 4, 5, 6, 4, 5], "Moon": [5, 5, 4, 3, 5, 4, 5, 3, 6, 5, 1, 3],
           "Mars": [4, 3, 3, 3, 3, 4, 1, 1, 5, 6, 2, 4], "Mercury": [5, 5, 3, 5, 3, 4, 2, 6, 4, 7, 5, 5],
           "Jupiter": [6, 3, 6, 4, 5, 4, 5, 5, 6, 5, 2, 5], "Venus": [4, 5, 3, 3, 5, 3, 5, 5, 3, 6, 7, 3],
           "Saturn": [4, 2, 2, 3, 4, 2, 4, 3, 5, 5, 3, 2]}
    for t, row in pub.items():
        assert r["bav"][t]["bindus_by_house"] == row
    assert r["sav"]["by_house"] == [32, 24, 25, 26, 28, 25, 25, 27, 34, 40, 24, 27]


def test_dasha_balance_matches_published_chart():
    """17 Sep 1950 11:00 IST, Mehsana: AstroSage lists the Vimshottari balance as Saturn 11y 2m 12d."""
    from vedic_mcp import dasha
    b = "1950-09-17T11:00:00+05:30"
    c = engine.natal(b, 23 + 37 / 60, 72 + 28 / 60)
    r = dasha.vimshottari(c, b, "julian_365.25", "antar", None, None, "", False)
    assert r["birth_balance"]["nakshatra"] == "Anuradha" and r["birth_balance"]["balance_ymd"] == "11y 2m 12d"
    assert c["lagna"]["sign"] == "Scorpio" and c["planets"]["Moon"]["sign"] == "Scorpio"
    assert [m["lord"] for m in r["mahadashas"][:3]] == ["Saturn", "Mercury", "Ketu"]


def test_shadbala_polar_birth_does_not_crash_on_houses():
    s = strength.shadbala(engine.natal("1995-04-10T09:00:00+02:00", 69.6492, 18.9553), "1995-04-10T09:00:00+02:00", 69.6492, 18.9553)
    assert s["planets"]["Sun"]["total_virupas"] > 0


def test_positions_match_published_chart_within_two_arcminutes():
    """AstroSage's published longitudes for 17 Sep 1950 11:00 IST, Mehsana (deg, min, sec within sign)."""
    c = engine.natal("1950-09-17T11:00:00+05:30", 23 + 37 / 60, 72 + 28 / 60)
    pub = {"Sun": ("Virgo", 0, 35, 47), "Moon": ("Scorpio", 8, 48, 22), "Mars": ("Scorpio", 0, 56, 47),
           "Mercury": ("Virgo", 0, 46, 46), "Jupiter": ("Aquarius", 6, 36, 36), "Venus": ("Leo", 15, 41, 47),
           "Saturn": ("Leo", 29, 39, 13), "Rahu": ("Pisces", 5, 12, 55)}
    for n, (sign, d, m, s) in pub.items():
        p = c["planets"][n]
        assert p["sign"] == sign, n
        assert abs(p["degree_in_sign"] - (d + m / 60 + s / 3600)) < 2 / 60, n
    assert c["lagna"]["sign"] == "Scorpio" and abs(c["lagna"]["degree_in_sign"] - (1 + 9 / 60 + 24 / 3600)) < 2 / 60
