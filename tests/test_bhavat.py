"""Bhavat bhavam and chart rotation: rules checked against hand-worked numbers, not against the code itself."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from vedic_mcp import api_tools, chartkit  # noqa: E402

B = dict(natal_datetime_iso="2001-07-15T09:20:00+05:30", natal_latitude=28.6139, natal_longitude=77.2090)
SIGNS = ["Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo", "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces"]


def call(fn, **kw):
    return json.loads(fn(**{**B, **kw}))


def test_nth_from_nth_rule():
    d = call(api_tools.bhavat_bhavam)["data"]
    got = {h["house"]: h["bhavat_bhavam"]["house"] for h in d["houses"]}
    assert got == {1: 1, 2: 3, 3: 5, 4: 7, 5: 9, 6: 11, 7: 1, 8: 3, 9: 5, 10: 7, 11: 9, 12: 11}
    lag = SIGNS.index(d["lagna"])
    for h in d["houses"]:
        assert h["sign"] == SIGNS[(lag + h["house"] - 1) % 12]
        assert h["bhavat_bhavam"]["sign"] == SIGNS[(lag + h["bhavat_bhavam"]["house"] - 1) % 12]


def test_rotation_signs():
    lag = SIGNS.index(call(api_tools.bhavat_bhavam)["data"]["lagna"])
    for ref, expect in (("lagna", lag), ("house:7", (lag + 6) % 12), ("bhavat:4", (lag + 6) % 12), ("bhavat:7", lag), ("7th", (lag + 6) % 12)):
        r = call(api_tools.show_chart, reference=ref)
        assert r["status"] == "ok", (ref, r)
        assert r["data"]["view"]["charts"][0]["reference_sign"] == SIGNS[expect], ref


def test_planet_reference_and_house_numbers():
    r = call(api_tools.show_chart, reference="Jupiter")
    rows = [x for x in r["data"]["view"]["charts"][0]["rows"] if x["planet"] == "Jupiter" and x["set"] == "natal"]
    assert rows and rows[0]["house"] == 1


def test_errors():
    for ref in ("house:13", "house:0", "bhavat:99", "nonsense"):
        assert call(api_tools.show_chart, reference=ref)["status"] != "ok", ref
    assert call(api_tools.bhavat_bhavam, house=13)["status"] != "ok"
    assert chartkit.parse_reference("Bhavat Bhavam 10")[0] == "bhavat:10"


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f()
            print("ok", n)
