"""Phase 1/2 checks against Dev's chart (reference values from the saved chart note)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import ashtakavarga as av, engine, p2, strength, yogas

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
