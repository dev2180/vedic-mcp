"""Transit yogas and recursive prashna: rules checked against hand-worked sky and a date Dev read off the chart himself."""
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from vedic_mcp import api_tools, prashna_rec, transit_yogas as Y  # noqa: E402

NAMES = ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu")


def sky(**signs):
    base = dict(Sun=4, Moon=7, Mars=1, Mercury=2, Jupiter=5, Venus=6, Saturn=9, Rahu=11, Ketu=5)   # arbitrary, no yogas on purpose
    base.update(signs)
    return {n: {"sign_index": base[n], "degree_in_sign": 10.0 + i} for i, n in enumerate(NAMES)}


def names(**signs):
    return {e["yoga"] for e in Y.evaluate(sky(**signs)).values()}


def test_conjunction_yogas():
    assert "Vish yoga" in names(Moon=11, Saturn=11)
    assert "Vish yoga" not in names(Moon=11, Saturn=10)
    assert "Chandra grahan yoga" in names(Moon=3, Ketu=3) and "Surya grahan yoga" in names(Sun=0, Rahu=0)
    assert "Shrapit yoga" in names(Saturn=3, Rahu=3) and "Angarak yoga" in names(Mars=8, Rahu=8)
    assert "Guru Chandala yoga" in names(Jupiter=2, Rahu=2) and "Budhaditya yoga" in names(Sun=6, Mercury=6)


def test_kartari_and_gajakesari_and_kemadruma():
    n = names(Moon=11, Saturn=10, Rahu=0)                    # Saturn in the 12th and Rahu in the 2nd from a Pisces Moon
    assert "Papa kartari on Moon" in n
    assert "Papa kartari on Moon" not in names(Moon=11, Saturn=10, Rahu=5)     # only one side
    assert "Shubha kartari on Moon" in names(Moon=11, Jupiter=10, Venus=0, Saturn=5, Rahu=4, Ketu=10)
    assert "Gajakesari yoga" in names(Moon=0, Jupiter=3) and "Gajakesari yoga" not in names(Moon=0, Jupiter=4)
    assert "Kemadruma yoga" in names(Moon=0, Mars=5, Mercury=5, Jupiter=5, Venus=5, Saturn=5)
    assert "Kemadruma yoga" not in names(Moon=0, Mars=1, Mercury=5, Jupiter=5, Venus=5, Saturn=5)


def test_the_day_dev_read_off_the_chart():
    """17 Dec 2026, 16:31 IST: Moon 3.9 and Saturn 13.7 in Pisces (Vish yoga); on 15-16 Dec Rahu and Saturn hemmed in the Moon."""
    out = json.loads(api_tools.transit_yogas(when_iso="2026-12-17T16:31:00+05:30"))
    assert out["status"] == "ok", out
    f = out["data"]["transit_yogas"]["formations"]
    vish = [x for x in f if x["yoga"] == "Vish yoga"][0]
    assert vish["status"] == "active now" and vish["from"].startswith("2026-12-17T09:1") and vish["to"].startswith("2026-12-19T15:5")
    kart = [x for x in f if x["yoga"] == "Papa kartari on Moon"][0]
    assert kart["status"] == "ended" and kart["to"].startswith("2026-12-17T09:1") and set(kart["planets"]) == {"Rahu", "Saturn"}
    days = {d["date"]: d["at_noon"] for d in out["data"]["transit_yogas"]["by_day"]}
    assert "Papa kartari on Moon" in days["2026-12-15"] and "Papa kartari on Moon" in days["2026-12-16"] and "Vish yoga" in days["2026-12-18"]


def test_a_yoga_that_outlasts_the_search_is_marked_open_ended():
    f = json.loads(api_tools.transit_yogas(when_iso="2026-12-17T16:31:00+05:30"))["data"]["transit_yogas"]["formations"]
    assert all(("before" in x["from"] or "after" in x["to"]) == (x["days"] is None) for x in f)


def test_bad_input():
    for kw in ({"days_back": 99}, {"days_forward": -1}):
        assert json.loads(api_tools.transit_yogas(**kw))["status"] == "failed"


# ---------------------------------------------------------------------------------------------- recursive prashna
import copy
from datetime import datetime, timedelta, timezone

from vedic_mcp import engine


def real(n=0):
    d = datetime(2026, 1, 1, 9, 0, tzinfo=timezone(timedelta(hours=5, minutes=30))) + timedelta(days=7 * n, hours=n * 5)
    return engine.natal(d.isoformat(), 28.61, 77.21)


def test_rotation_formula_matches_the_spec():
    for H in range(1, 13):
        for N in range(1, 13):
            assert prashna_rec._orig(N, H) == (H + N - 2) % 12 + 1
    assert [prashna_rec._orig(n, 10) for n in (1, 2, 3)] == [10, 11, 12]


def test_the_chart_is_never_changed_or_recast():
    c = real(3)
    before = copy.deepcopy(c)
    prashna_rec.analyze(c, depth=5, asked_house=7)
    assert c == before


def test_moon_weight_decides_and_weights_are_configurable():
    c = real(5)
    moon_h = (c["planets"]["Moon"]["sign_index"] - c["lagna"]["sign_index"]) % 12 + 1
    top = prashna_rec.analyze(c, depth=1, weights='{"moon_in": 50}')["levels"][0]
    assert top["selected_original_house"] == moon_h
    used = prashna_rec.analyze(c, depth=1, weights='{"moon_in": 7}')["weights_used"]
    assert used["moon_in"] == 7 and used["occupant"] == prashna_rec.CONFIG["occupant"]
    for bad in ('{"nope": 1}', '{"moon_in": "x"}', '{"moon_in": 99}', "[1]", "{oops"):
        with pytest.raises(ValueError):
            prashna_rec.parse_weights(bad)


def test_every_level_reports_what_the_spec_requires():
    out = prashna_rec.analyze(real(2), depth=3)
    for lv in out["levels"]:
        assert len(lv["all_houses"]) == 12 and lv["confidence"] in ("High", "Medium", "Low")
        for k in ("selected_original_house", "runner_up_original_house", "score_difference", "reasons", "signification", "reference"):
            assert k in lv
        assert lv["top_points"] >= lv["runner_up_points"] and abs(lv["score_difference"] - (lv["top_points"] - lv["runner_up_points"])) <= 0.011
    assert out["levels"][0]["reference"] == "original lagna"
    assert len(out["table_markdown"].splitlines()) == len(out["levels"]) + 2 and out["original_chart"]["planets"][1]["planet"] == "Moon"


def test_second_level_is_the_same_planets_in_a_rotated_frame():
    out = prashna_rec.analyze(real(4), depth=3)
    if len(out["levels"]) > 1:
        l0, l1 = out["levels"][:2]
        assert l1["reference_original_house"] == l0["selected_original_house"]
        for h in l1["all_houses"]:
            assert h["original_house"] == (l1["reference_original_house"] + h["house_in_frame"] - 2) % 12 + 1


def test_question_verification_follows_the_original_house_through_the_rotation():
    out = prashna_rec.analyze(real(6), depth=4, asked_house=7)
    qv = out["question_verification"]
    assert len(qv["ranks_by_level"]) == len(out["levels"]) and qv["asked_original_house"] == 7
    for lv in out["levels"]:
        row = [h for h in lv["all_houses"] if h["original_house"] == 7][0]
        assert lv["asked_house"]["points"] == row["points"] and lv["asked_house"]["house_in_frame"] == row["house_in_frame"]
        above = sum(1 for h in lv["all_houses"] if h["points"] > row["points"])
        ties = sum(1 for h in lv["all_houses"] if h["points"] == row["points"]) - 1
        assert 1 + above <= lv["asked_house"]["rank"] <= 1 + above + ties
    assert qv["trend"]


def test_weak_selection_stops_the_recursion():
    out = prashna_rec.analyze(real(1), depth=6, weights=json.dumps({k: 0 for k in prashna_rec.CONFIG if k not in ("close_ratio", "medium_ratio", "high_ratio", "min_groups")}))
    assert len(out["levels"]) == 1 and "too close" in out["stopped"] and "warning" in out["levels"][0]


def test_chains_never_loop_and_always_explain_why_they_ended():
    for n in range(40):
        out = prashna_rec.analyze(real(n), depth=8)
        refs = [l["reference_original_house"] for l in out["levels"]]
        assert len(refs) == len(set(refs)) and out["stopped"], (n, refs)


def test_validation_harness_beats_nothing_when_the_answer_is_the_moon_house():
    cases = []
    for n in range(24):
        c = real(n)
        cases.append({"chart": c, "house": (c["planets"]["Moon"]["sign_index"] - c["lagna"]["sign_index"]) % 12 + 1})
    r = prashna_rec.validate(cases, weights='{"moon_in": 40}')
    assert r["cases"] == 24 and r["level0_top1"] == 1.0 and r["baseline_moon_house_only_top1"] == 1.0 and r["chance_top1"] < 0.09
    assert 1 <= r["mean_rank_of_real_house"] < 2


def test_tool_end_to_end_and_errors():
    out = json.loads(api_tools.recursive_prashna(latitude=28.61, longitude=77.21, when_iso="2026-12-17T16:31:00+05:30", levels=3, asked_house=7))
    assert out["status"] == "ok", out
    d = out["data"]["recursive_prashna"]
    assert d["levels"] and d["table"] and d["question_verification"]["asked_original_house"] == 7
    for bad in ({"levels": 9}, {"levels": 0}, {"asked_house": 13}, {"weights": "{bad"}):
        assert json.loads(api_tools.recursive_prashna(**bad))["status"] == "failed"
