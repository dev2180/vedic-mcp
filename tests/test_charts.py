"""layouts / chartkit / animation page: geometry sanity, every style x every varga, layers, bad input."""
import os, sys, json, re
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("ORCID_CLIENT_SECRET", "testsecret")
import pytest
from vedic_mcp import chartkit
from vedic_mcp import engine
from vedic_mcp import layouts
from vedic_mcp import anim

ISO, LAT, LON = "2001-07-15T09:20:00+05:30", 28.6139, 77.2090


@pytest.fixture(scope="module")
def natal():
    return engine.natal(ISO, LAT, LON)


@pytest.mark.parametrize("style", layouts.STYLES)
def test_geometry_has_twelve_cells_with_anchors(style):
    g = layouts.geometry(style)
    assert len(g["cells"]) == 12
    for c in g["cells"].values():
        assert c["d"].startswith("M") and len(c["text_at"]) == 2 and len(c["label_at"]) == 2 and c["cap"] >= 2
        for v in c["text_at"] + c["label_at"]:
            assert -10 <= v <= 410


@pytest.mark.parametrize("style", layouts.STYLES)
def test_every_sign_maps_to_one_distinct_cell(style):
    for lagna in range(12):
        keys = [layouts.cell_key(style, lagna, s) for s in range(12)]
        assert len(set(keys)) == 12
        for s in range(12):
            assert layouts.sign_of_cell(style, lagna, keys[s]) == s


def test_south_layout_matches_convention():
    assert layouts.cell_key("south", 0, 11) == "11"      # Pisces top-left
    c = layouts.geometry("south")["cells"]
    assert c["11"]["origin"] == [0, 0] and c["0"]["origin"] == [100, 0] and c["3"]["origin"] == [300, 100]


def test_north_house_one_is_top_kite():
    assert layouts.cell_key("north", 6, 6) == "1"
    assert layouts.cell_key("north", 6, 0) == "7"


@pytest.mark.parametrize("style", layouts.STYLES)
def test_render_every_varga_every_style(natal, style):
    r = chartkit.render(natal, ISO, style, "all", "lagna", "2026-12-04", "natal,transit,retro,degrees,nakshatra")
    assert len(r["charts"]) == 19
    for c in r["charts"]:
        assert c["svg"].startswith("<svg") and c["svg"].endswith("</svg>")
        assert len(c["placements"]) == 18  # 9 natal + 9 transit


def test_each_planet_appears_once_per_set(natal):
    r = chartkit.render(natal, ISO, "north", "D9", "lagna", "2026-12-04", "natal,transit")
    pl = r["charts"][0]["placements"]
    for who in ("natal", "transit"):
        assert sorted(p["planet"] for p in pl if p["set"] == who) == sorted(chartkit.ORDER)


def test_lines_off_by_default_and_filtered_by_planet(natal):
    off = chartkit.render(natal, ISO, "north", "D1", "lagna", "2026-12-04")
    assert off["charts"][0]["aspect_lines"] == []
    on = chartkit.render(natal, ISO, "north", "D1", "lagna", "2026-12-04", "transit,lines", "Saturn")
    lines = on["charts"][0]["aspect_lines"]
    assert {l["planet"] for l in lines} == {"Saturn"} and len(lines) == 3   # 3rd, 7th, 10th


def test_moon_reference_puts_moon_sign_first(natal):
    r = chartkit.render(natal, ISO, "north", "D1", "moon", "", "natal")
    c = r["charts"][0]
    moon = next(p for p in c["placements"] if p["planet"] == "Moon")
    assert moon["house"] == 1 and c["reference_sign_index"] == moon["sign_index"]


@pytest.mark.parametrize("kw", [dict(style="east"), dict(reference="x"), dict(layers="bogus"), dict(planets="Pluto"), dict(charts="D99")])
def test_bad_input_raises_clear_error(natal, kw):
    with pytest.raises(ValueError):
        chartkit.render(natal, ISO, **{"style": "north", **kw})


def test_svg_escapes_text(natal):
    svg = layouts.svg("north", 0, {0: [{"t": "<script>x</script>", "c": "#fff"}]}, title="<b>t</b>")
    assert "<script>" not in svg and "<b>" not in svg


def test_animation_page_embeds_layouts_and_options():
    d = anim.bundle(ISO, LAT, LON, "2026-12-04", "2027-02-01", "Saturn,Jupiter", "D1,D9", 40)
    assert set(d["layouts"]) == set(layouts.STYLES) and len(d["nakshatras"]) == 27 and "Saturn" in d["aspects"]
    html = anim.page_html(d, "D9", "overlay", "south", "lines_transit,nakshatra")
    m = re.search(r"window.__DATA__=(\{.*?\});</script>", html, re.S)
    blob = json.loads(m.group(1).replace("<\\/", "</"))
    assert blob["style"] == "south" and blob["layers"] == {"lines": "transit", "nak": True, "deg": False}
    with pytest.raises(ValueError):
        anim.page_html(d, "", "", "triangle", "")
    with pytest.raises(ValueError):
        anim.page_html(d, "", "", "", "sparkles")


def test_link_carries_style_and_layers():
    u = anim.link(ISO, LAT, LON, "2026-12-04", "2027-02-01", "Saturn", 0, "D9", "overlay", "wheel", "lines,degrees")["url"]
    assert "&s=wheel" in u and "&l=both" in u and "&deg=1" in u
