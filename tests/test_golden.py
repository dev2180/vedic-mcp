"""Golden tests for the tools used together.

One fixed birth (Capricorn D10 lagna, see test_chartcheck) and one fixed "now" are run through the main tools:
 1. every tool must AGREE with the others about the same chart (lagna, planet signs and houses, dasha, rendered chart);
 2. the key results must equal tests/golden/golden.json, so a change to any calculation shows up as a visible diff.

Golden values freeze what the server returns today. They guard against accidental change; they are not an
independent proof of astrological correctness (chartcheck.py holds the independent D1/D9/D10 derivation).
After an intended change: python tests/test_golden.py --update, then review the diff of golden.json.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("ORCID_CLIENT_SECRET", "testsecret")
from vedic_mcp import api_tools as T

GOLDEN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "golden", "golden.json")
BIRTH = dict(natal_datetime_iso="2000-05-10T00:30:00+05:30", natal_latitude=28.9845, natal_longitude=77.7064)
NOW = "2026-12-10T12:00:00+00:00"
PLANETS = ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu"]


def call(fn, **kw):
    out = json.loads(fn(**kw))
    assert out["status"] == "ok", (fn.__name__, out.get("error"))
    return out["data"]


def collect() -> dict:
    cd = call(T.chart_data, **BIRTH, when_iso=NOW)
    dv = call(T.divisional_charts, **BIRTH, charts="D1,D9,D10")
    vd = call(T.vimshottari_dasha, **BIRTH)
    rc = {s: call(T.render_chart, **BIRTH, style=s, charts="D1,D9,D10") for s in ("north", "south", "wheel")}
    g = {"lagna": {k: cd["lagna"][k] for k in ("sign", "nakshatra", "pada")},
         "lagna_degree": round(cd["lagna"]["degree_in_sign"], 2),
         "natal": {p: [cd["natal"][p]["sign"], cd["natal"][p]["house"], cd["natal"][p]["nakshatra"],
                       cd["natal"][p]["pada"], round(cd["natal"][p]["degree_in_sign"], 2)] for p in PLANETS},
         "dasha_now": {k: cd["dasha"][k]["lord"] for k in ("mahadasha", "antardasha", "pratyantar")},
         "dasha_dates": {"mahadasha": [cd["dasha"]["mahadasha"]["start"], cd["dasha"]["mahadasha"]["end"]]},
         "mahadasha_order": [m["lord"] for m in vd["mahadashas"]],
         "mahadasha_starts": [m["start_date"] for m in vd["mahadashas"]]}
    for v in ("D1", "D9", "D10"):
        c = dv["charts"][v]
        g[v] = {"lagna": c["lagna"]["sign"], "planets": {p: [c["planets"][p]["sign"], c["planets"][p]["house"]] for p in PLANETS}}
    g["render"] = {s: {c["chart"]: c["reference_sign"] for c in rc[s]["charts"]} for s in rc}
    return g


def test_tools_agree_with_each_other():
    cd = call(T.chart_data, **BIRTH, when_iso=NOW)
    dv = call(T.divisional_charts, **BIRTH, charts="D1,D9,D10")
    vd = call(T.vimshottari_dasha, **BIRTH, from_date=NOW[:10])
    lagna = cd["lagna"]["sign"]
    assert dv["d1_lagna"]["sign"] == dv["charts"]["D1"]["lagna"]["sign"] == lagna
    for p in PLANETS:  # chart_data natal == divisional D1, sign and house
        d1 = dv["charts"]["D1"]["planets"][p]
        assert (d1["sign"], d1["house"]) == (cd["natal"][p]["sign"], cd["natal"][p]["house"]), p
    ref = {"D1": lagna, "D9": dv["charts"]["D9"]["lagna"]["sign"], "D10": dv["charts"]["D10"]["lagna"]["sign"]}
    assert ref["D10"] == "Capricorn"  # the case from the original bug report
    for style in ("north", "south", "wheel"):
        rc = call(T.render_chart, **BIRTH, style=style, charts="D1,D9,D10")
        for c in rc["charts"]:
            assert c["checks"] == "passed" and c["reference_sign"] == ref[c["chart"]], (style, c["chart"])
            natal = {pl["planet"]: pl for pl in c["placements"] if pl.get("set") == "natal"}
            for p in PLANETS:
                dvp = dv["charts"][c["chart"]]["planets"][p]
                assert (natal[p]["sign"], natal[p]["house"]) == (dvp["sign"], dvp["house"]), (style, c["chart"], p)
    # the dasha chart_data reports for a date must be the one the full timeline has for that date
    maha = next(m for m in vd["mahadashas"] if m["start_date"] <= NOW[:10] <= m["end_date"])
    assert maha["lord"] == cd["dasha"]["mahadasha"]["lord"]
    assert (maha["start_date"], maha["end_date"]) == (cd["dasha"]["mahadasha"]["start"], cd["dasha"]["mahadasha"]["end"])


def test_dasha_timeline_is_contiguous_and_cycles_in_order():
    vd = call(T.vimshottari_dasha, **BIRTH)
    ms = vd["mahadashas"]
    order = ["Ketu", "Venus", "Sun", "Moon", "Mars", "Rahu", "Jupiter", "Saturn", "Mercury"]
    i = order.index(ms[0]["lord"])
    assert [m["lord"] for m in ms] == [order[(i + k) % 9] for k in range(len(ms))]
    for a, b in zip(ms, ms[1:]):
        assert a["end"] == b["start"]


def test_matches_golden_file():
    with open(GOLDEN) as f:
        want = json.load(f)
    got = json.loads(json.dumps(collect()))
    assert got == want, "output changed; if intended run: python tests/test_golden.py --update and review the diff"


if __name__ == "__main__":
    if "--update" in sys.argv:
        os.makedirs(os.path.dirname(GOLDEN), exist_ok=True)
        with open(GOLDEN, "w") as f:
            json.dump(collect(), f, indent=1, sort_keys=True)
            f.write("\n")
        print("wrote", GOLDEN)
