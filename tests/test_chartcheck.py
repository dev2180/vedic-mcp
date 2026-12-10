"""Logic checks for chart drawing: input, house-to-sign mapping (D10 with Capricorn as house 1), cells, finished SVG."""
import copy
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("ORCID_CLIENT_SECRET", "testsecret")
import pytest

from vedic_mcp import chartcheck as cc
from vedic_mcp import chartkit, engine, layouts
from vedic_mcp import divisional as dv

LAT, LON = 28.6139, 77.2090
ISO = "2001-07-15T09:20:00+05:30"
CAP_D10 = "2000-05-10T00:30:00+05:30"   # D10 lagna is Capricorn (index 9)
CAPRICORN = 9


@pytest.fixture(scope="module")
def natal():
    return engine.natal(ISO, LAT, LON)


@pytest.fixture(scope="module")
def cap():
    return engine.natal(CAP_D10, LAT, LON)


def render(chart, iso, **kw):
    kw.setdefault("layers", "natal")
    return chartkit.render(chart, iso, **kw)


# ---- 1. input
def test_good_chart_passes_input(natal):
    cc.check_input(natal)


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -1.0, 360.0, None, "12"])
def test_bad_longitude_is_refused(natal, bad):
    broken = copy.deepcopy(natal)
    broken["planets"]["Saturn"]["longitude"] = bad
    with pytest.raises(cc.ChartCheckError, match="Saturn"):
        cc.check_input(broken)


def test_missing_planet_and_unopposed_nodes_are_refused(natal):
    broken = copy.deepcopy(natal)
    del broken["planets"]["Mars"]
    with pytest.raises(cc.ChartCheckError, match="Mars"):
        cc.check_input(broken)
    broken = copy.deepcopy(natal)
    broken["planets"]["Ketu"]["longitude"] = (broken["planets"]["Rahu"]["longitude"] + 150) % 360
    with pytest.raises(cc.ChartCheckError, match="opposite"):
        cc.check_input(broken)


def test_render_refuses_broken_input(natal):
    broken = copy.deepcopy(natal)
    broken["planets"]["Venus"]["longitude"] = float("nan")
    with pytest.raises(cc.ChartCheckError):
        render(broken, ISO)


# ---- 2. mapping (the Capricorn-as-house-1 D10 case)
def test_independent_varga_rules_agree_with_the_engine(natal):
    for n in (1, 9, 10):
        for lon in [i * 0.37 for i in range(0, 972)]:
            assert cc.reference_sign(lon, n) == dv.amsa(lon, n)["sign_index"], (n, lon)


def test_d10_capricorn_lagna_house_by_house(cap):
    out = render(cap, CAP_D10, style="north", charts="D10")["charts"][0]
    assert out["reference_sign_index"] == CAPRICORN and out["reference_sign"] == "Capricorn"
    for r in out["placements"]:
        indep_sign = cc.reference_sign(cap["planets"][r["planet"]]["longitude"], 10)
        assert r["sign_index"] == indep_sign
        assert r["house"] == (indep_sign - CAPRICORN) % 12 + 1
    # house 1 is Capricorn, 2 Aquarius ... 12 Sagittarius
    assert [layouts.SIGNS[(CAPRICORN + h - 1) % 12] for h in (1, 2, 3, 12)] == ["Capricorn", "Aquarius", "Pisces", "Sagittarius"]


def test_wrong_house_number_is_reported():
    rows = [{"set": "natal", "planet": "Sun", "sign_index": 0, "sign": "Aries", "house": 9, "longitude": 10.0}]
    with pytest.raises(cc.ChartCheckError, match="Aries is house 4"):
        cc.check_rows(CAPRICORN, rows, 1)


def test_sign_that_disagrees_with_longitude_is_caught():
    rows = [{"set": "natal", "planet": "Sun", "sign_index": 5, "sign": "Virgo", "house": 9, "longitude": 10.0}]
    with pytest.raises(cc.ChartCheckError, match="gives Aries"):
        cc.check_rows(CAPRICORN, rows, 1)


# ---- 3. cells
@pytest.mark.parametrize("style", layouts.STYLES)
@pytest.mark.parametrize("base", range(12))
def test_cells_are_consistent_for_every_lagna(style, base):
    cc.check_cells(style, base)


def test_a_cell_anchor_outside_its_cell_is_caught(monkeypatch):
    g = copy.deepcopy(layouts.geometry("north"))
    g["cells"]["1"]["text_at"] = [20, 380]
    monkeypatch.setattr(layouts, "geometry", lambda style="north": g)
    with pytest.raises(cc.ChartCheckError, match="outside"):
        cc.check_cells("north", 0)


# ---- 4. the finished drawing, every style x every varga
@pytest.mark.parametrize("style", layouts.STYLES)
def test_all_vargas_pass_in_every_style(natal, style):
    out = render(natal, ISO, style=style, charts="all", layers="natal,transit,retro,degrees,nakshatra,lines")
    assert len(out["charts"]) == 19 and all(c["checks"] == "passed" for c in out["charts"])


@pytest.mark.parametrize("style", layouts.STYLES)
@pytest.mark.parametrize("ref", ["lagna", "moon", "sun"])
def test_all_references_pass(cap, style, ref):
    out = render(cap, CAP_D10, style=style, charts="D1,D9,D10", reference=ref)
    assert all(c["checks"] == "passed" for c in out["charts"])


def test_a_crowded_sign_still_passes(natal):
    crowded = copy.deepcopy(natal)
    for p in cc.PLANETS:
        crowded["planets"][p]["longitude"] = 100.0 + (0.5 if p == "Ketu" else 0)
    crowded["planets"]["Rahu"]["longitude"], crowded["planets"]["Ketu"]["longitude"] = 100.0, 280.0
    for style in layouts.STYLES:
        render(crowded, ISO, style=style, charts="D1")


def _parts(natal, style="north", chart="D1"):
    c = render(natal, ISO, style=style, charts=chart)["charts"][0]
    return c["reference_sign_index"], c["placements"], c["svg"]


def test_scrambled_house_numbers_are_caught(natal):
    """The reported bug: house numbers drawn in the wrong cells."""
    base, rows, svg = _parts(natal, "south")
    nums = re.findall(r"(\d+) · ", svg)
    swapped = svg.replace(f">{nums[0]} · ", ">@@ · ", 1).replace(f">{nums[1]} · ", f">{nums[0]} · ", 1).replace(">@@ · ", f">{nums[1]} · ", 1)
    assert swapped != svg
    with pytest.raises(cc.ChartCheckError, match="labelled"):
        cc.check_svg("south", base, rows, swapped)


def test_scrambled_north_sign_numbers_are_caught(natal):
    base, rows, svg = _parts(natal, "north")
    labels = re.findall(r"font-size='10.5' fill='rgba\(232,200,114,.75\)'>(\d+)</text>", svg)
    a, b = labels[0], labels[1]
    bad = svg.replace(f">{a}</text>", ">@</text>", 1).replace(f">{b}</text>", f">{a}</text>", 1).replace(">@</text>", f">{b}</text>", 1)
    with pytest.raises(cc.ChartCheckError, match="labelled"):
        cc.check_svg("north", base, rows, bad)


def test_planet_drawn_in_the_wrong_house_is_caught(natal):
    base, rows, svg = _parts(natal, "north")
    moved = copy.deepcopy(rows)
    moved[0]["sign_index"] = (moved[0]["sign_index"] + 3) % 12
    with pytest.raises(cc.ChartCheckError, match="shows"):
        cc.check_svg("north", base, moved, svg)


def test_planet_text_pushed_outside_every_cell_is_caught(natal):
    base, rows, svg = _parts(natal, "north")
    m = re.search(r"<text x='([\d.]+)' y='([\d.]+)'[^>]*><tspan", svg)
    bad = svg.replace(f"<text x='{m.group(1)}' y='{m.group(2)}'", "<text x='399' y='399'", 1)
    with pytest.raises(cc.ChartCheckError):
        cc.check_svg("north", base, rows, bad)


def test_tool_returns_an_error_not_a_picture(natal, monkeypatch):
    monkeypatch.setattr(layouts, "house_of_sign", lambda lagna, sign: 1)   # a broken mapping
    with pytest.raises(cc.ChartCheckError):
        render(natal, ISO, style="south", charts="D1")
