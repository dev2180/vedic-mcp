"""Long-video map: chapters, sign sub-sections, search, ranges (synthetic transcript, no network)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from vedic_mcp import vmap
from vedic_mcp import video

SIGNS = vmap.SIGNS
HOUSES = ["1st", "2nd", "3rd"]
ORD = ["first", "second", "third"]


def make():
    parts, chapters, t = ["Welcome. Venus is the planet of love. "], ["0:00:00 Introduction"], 0
    for i, h in enumerate(HOUSES):
        t = 60 + i * 600
        chapters.append(f"{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d} Venus in the {h} House")
        parts.append(f"Venus in the {ORD[i]} house brings comfort number {i}. Overview filler. " * 20)
        parts.append("Let's find yours. ")
        for s in SIGNS:
            parts.append(f"{s} ascendant lagna. Venus here for {s} in house {i + 1}. Details details. " * 12
                         + "Then visit the site for personalized answers. ")
    desc = "Intro text\nCHAPTERS\n" + "\n".join(chapters) + "\nThanks"
    return "".join(parts), desc


def test_chapters_and_sections():
    text, desc = make()
    m = vmap.build(text, desc, 2000)
    assert [c["title"] for c in m["chapters"]][1] == "Venus in the 1st House"
    assert all(len(c["sections"]) == 12 for c in m["chapters"][1:])
    cs = [c["char_start"] for c in m["chapters"]]
    assert cs == sorted(cs)
    s = m["chapters"][2]["sections"]
    assert [x["sign"] for x in s] == SIGNS and s[0]["char_start"] < s[-1]["char_start"]
    assert m["timing"] == "chapters_interpolated"


def test_find_section_and_slice():
    text, desc = make()
    m = vmap.build(text, desc, 2000)
    label, a, b = vmap.find_section(m, "2/Libra")
    assert "Libra" in label and "Libra ascendant" in m["_clean"][a:b][:30]
    assert vmap.find_section(m, "9/Libra") is None
    sl = vmap.get_slice(m, a, b, 200)
    assert len(sl["text"]) <= 200 and sl["more_parts"]


def test_chart_match_and_search():
    text, desc = make()
    m = vmap.build(text, desc, 2000)
    hit = vmap.match_for_chart(m, {"Venus": 2}, "Libra")
    assert hit["chapter"]["title"].startswith("Venus in the 2nd") and hit["section"]["sign"] == "Libra"
    assert vmap.match_for_chart(m, {"Venus": 11}, "Libra") is None
    h = vmap.search(m, "Venus here for Scorpio in house 3")
    assert h and h[0]["chapter"] == "Venus in the 3rd House"


def test_markers_give_exact_times():
    text = "[00:00] hello there. " + "[00:30] second part. " + "[01:00] third part."
    m = vmap.build(text, "", 90)
    assert m["timing"] == "markers"
    assert vmap.time_to_char(m, 60) > vmap.time_to_char(m, 30) > 0


def test_apply_video_modes_with_supplied_transcript():
    text, desc = make()
    B = "2004-03-22T20:50:00+05:30"
    r = video.apply_video("FQLKD04O1uE", B, 28.9845, 77.7064, text, "", 1, 2000, "map", "", "", "", "", desc, 2000)
    assert r["map"]["chapters"] and "chart_context" in r
    r = video.apply_video("FQLKD04O1uE", B, 28.9845, 77.7064, "", "", 1, 2000, "section", "", "1/Scorpio")
    assert "Scorpio" in r["section"]["label"]
    r = video.apply_video("FQLKD04O1uE", B, 28.9845, 77.7064, "", "", 1, 2000, "bogus")
    assert "error" in r


def test_description_after_fetch_rebuilds_chapters():
    text, desc = make()
    B = "2004-03-22T20:50:00+05:30"
    video._CACHE.clear()
    video._remember("AAAAAAAAAAA", text, "supadata_api", "", None)               # fetched without chapters
    r = video.apply_video("AAAAAAAAAAA", B, 28.9845, 77.7064, "", "", 1, 2000, "map")
    assert not r["map"]["chapters"]
    r = video.apply_video("AAAAAAAAAAA", B, 28.9845, 77.7064, "", "", 1, 2000, "map", "", "", "", "", desc, 2000)
    assert len(r["map"]["chapters"]) == 4 and r["transcript_source"] == "supadata_api"
