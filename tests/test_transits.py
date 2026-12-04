"""Run: python tests/test_transits.py"""
import os, sys
from datetime import datetime
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from vedic_mcp import engine
from vedic_mcp import transits

fails = 0
def ok(cond, msg):
    global fails
    print(("PASS " if cond else "FAIL ") + msg); fails += (not cond)
def near(iso_str, date_str, days=1):
    return abs((datetime.fromisoformat(iso_str[:10]) - datetime.fromisoformat(date_str)).days) <= days

B, LAT, LON = "2004-03-22T20:50:00+05:30", 28.9845, 77.7064
c = engine.natal(B, LAT, LON)
r = transits.transit_now(c, B, "2026-12-01", "D9,D10")
t = r["transits"]
ok(set(t) == set(engine.PLANETS), "all nine grahas returned")
ok(t["Saturn"]["sign"] == "Pisces" and t["Saturn"]["house_from_lagna"] == 6 and t["Saturn"]["house_from_moon"] == 1, "Saturn Pisces: H6 from Libra lagna, 1st from Pisces Moon")
ok(t["Jupiter"]["sign"] == "Leo" and t["Jupiter"]["house_from_lagna"] == 11, "Jupiter in Leo (entered 2026-10-31), H11 on 2026-12-01")
ok([a["house"] for a in t["Saturn"]["aspects_natal_houses"]] == [8, 12, 3], "Saturn drishti on natal houses 8,12,3")
ok([a["house"] for a in t["Jupiter"]["aspects_natal_houses"]] == [3, 5, 7], "Jupiter drishti on natal houses 3,5,7")
ok(all(k in t["Moon"] for k in ("nakshatra", "pada", "next_ingress", "relative_to_divisional", "conjunct_natal", "aspects_natal_planets")), "row has nakshatra, pada, ingress, divisional, conjunctions, aspects")
ok("D9" in t["Saturn"]["relative_to_divisional"] and "D10" in t["Saturn"]["relative_to_divisional"], "divisional-relative houses present")
ok(t["Rahu"]["retrograde"] is True and t["Ketu"]["retrograde"] is True, "nodes retrograde")
ok(abs((t["Rahu"]["longitude"] - t["Ketu"]["longitude"]) % 360 - 180) < 1e-3, "Rahu/Ketu exactly opposite")
ok(near(t["Moon"]["next_ingress"]["time"], "2026-12-01", 3), "Moon next ingress within 3 days")
# historical ingresses, well documented (sidereal Lahiri), +-1 day
tl = transits.timeline(c, B, "2025-01-01", "2026-12-31", "Saturn,Jupiter,Rahu")
ing = {}
for e in tl["events"]:
    if e["type"] == "ingress": ing.setdefault((e["planet"], e["to_sign"]), e["time"])  # first entry (retrograde re-entries come later)
ok(("Saturn", "Pisces") in ing and near(ing[("Saturn", "Pisces")], "2025-03-29"), f"Saturn enters Pisces 2025-03-29 ({ing.get(('Saturn', 'Pisces'))})")
ok(("Jupiter", "Gemini") in ing and near(ing[("Jupiter", "Gemini")], "2025-05-14"), f"Jupiter enters Gemini 2025-05-14 ({ing.get(('Jupiter', 'Gemini'))})")
ok(("Rahu", "Aquarius") in ing and near(ing[("Rahu", "Aquarius")], "2025-05-18"), f"Rahu enters Aquarius 2025-05-18 ({ing.get(('Rahu', 'Aquarius'))})")
ok(any(e["type"] == "station_retrograde" and e["planet"] == "Saturn" for e in tl["events"]), "Saturn station retrograde in window")
jr = [e for e in tl["events"] if e["planet"] == "Jupiter" and e["type"] == "ingress"]
ok(any(e["to_sign"] == "Cancer" and near(e["time"], "2025-10-18") for e in jr) and any(e["to_sign"] == "Gemini" and near(e["time"], "2025-12-05") for e in jr) and any(e["to_sign"] == "Leo" and near(e["time"], "2026-10-31") for e in jr), "Jupiter Cancer 2025-10-18, back to Gemini 2025-12-05, Leo 2026-10-31")
jst = [e for e in tl["events"] if e["planet"] == "Jupiter" and e["type"].startswith("station")]
ok(any(e["type"] == "station_retrograde" and near(e["time"], "2025-11-11") for e in jst) and any(e["type"] == "station_direct" and near(e["time"], "2026-03-11") for e in jst), "Jupiter stations 2025-11-11 (R) and 2026-03-11 (D)")
ok(all(tl["events"][i]["time"] <= tl["events"][i + 1]["time"] for i in range(len(tl["events"]) - 1)), "timeline sorted")
# sade sati
sc = transits.saturn_cycles(c, B, "2026-12-01")
ok(sc["running_phase"].startswith("sade_sati_peak"), f"Sade Sati peak on 2026-12-01 for Pisces Moon ({sc['running_phase']})")
peak = [p for p in sc["path"] if p["saturn_in"] == "Pisces" and p["phase"] and "peak" in p["phase"] and p["from"] > "2024"]
ok(peak and near(peak[0]["from"], "2025-03-29"), "Saturn over Moon (Pisces) from 2025-03-29")
ar = [p for p in sc["path"] if p["saturn_in"] == "Aries" and p["from"] > "2026"]
ok(ar and "2027-01-01" < ar[0]["from"] < "2028-12-31", f"Saturn first reaches Aries 2027-28 ({ar[0]['from'] if ar else None})")
ok(len(sc["saturn_conjunct_natal_saturn_crossings"]) >= 1, "Saturn crossings of natal Saturn found (Gemini 12 deg)")
# aspects table
ta = transits.transit_aspects(c, B, "2026-12-01")
ok(all(a["natal_planet"] in engine.PLANETS for a in ta["aspects"]) and ta["aspects"], "aspect table rows")
ok(any(a["transit_planet"] == "Saturn" and a["natal_planet"] == "Moon" and "conjunction" in a["kind"] for a in ta["aspects"]), "Saturn conjunct natal Moon sign (Pisces) flagged")
# eclipses (known dates, UT-based so +-1 day)
ec = transits.eclipse_analysis(c, B, "2025-08-01", 1.6)
dates = {(e["kind"], e["type"]): e["maximum"] for e in ec["eclipses"]}
ok(any(e["kind"] == "Lunar" and near(e["maximum"], "2025-09-07") for e in ec["eclipses"]), "total lunar eclipse 2025-09-07")
ok(any(e["kind"] == "Solar" and near(e["maximum"], "2025-09-21") for e in ec["eclipses"]), "partial solar eclipse 2025-09-21")
ok(any(e["kind"] == "Solar" and near(e["maximum"], "2026-02-17") for e in ec["eclipses"]), "annular solar eclipse 2026-02-17")
ok(any(e["kind"] == "Lunar" and near(e["maximum"], "2026-03-03") for e in ec["eclipses"]), "total lunar eclipse 2026-03-03")
e0 = ec["eclipses"][0]; ok(all(k in e0 for k in ("eclipse_point", "house_from_lagna", "house_from_moon", "natal_contacts")), "eclipse row fields")
# transit + dasha
td = transits.transit_dasha(c, B, "2026-12-01")
ok(td["running_path"] == "Venus-Saturn-Mercury" and set(td["dasha_lords"]) == {"mahadasha", "antardasha", "pratyantar"}, "running dasha lords")
ok(td["dasha_lords"]["antardasha"]["lord"] == "Saturn" and td["dasha_lords"]["antardasha"]["transit"]["sign"] == "Pisces", "antardasha lord Saturn transiting Pisces")
for bad, nm in (((c, B, "2026-12-01", "D9", "Pluto"), "unknown planet"),):
    try: transits.transit_now(*bad); ok(False, nm + " raises")
    except ValueError: ok(True, nm + " raises")
try: transits.timeline(c, B, "2026-01-01", "2025-01-01"); ok(False, "reversed window raises")
except ValueError: ok(True, "reversed window raises")
try: transits.timeline(c, B, "1990-01-01", "2010-01-01"); ok(False, "huge window raises")
except ValueError: ok(True, "window over 3660 days raises")
print("ALL PASSED" if not fails else f"{fails} FAILED"); sys.exit(1 if fails else 0)
