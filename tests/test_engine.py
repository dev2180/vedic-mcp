"""Run: python tests/test_engine.py   (plain asserts; prints one line per check)."""
import os, random, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from vedic_mcp import divisional as dv
from vedic_mcp import engine

fails = 0
def ok(cond, msg):
    global fails
    print(("PASS " if cond else "FAIL ") + msg); fails += (not cond)

S = {n: i for i, n in enumerate(dv.SIGNS)}
def sign(lon, n): return dv.SIGNS[dv.amsa(lon, n)["sign_index"]]
def at(sidx, deg): return sidx * 30 + deg

# --- hand-derived rules (BPHS)
ok([sign(at(0, 0), 9), sign(at(0, 3.4), 9), sign(at(0, 29.9), 9)] == ["Aries", "Taurus", "Sagittarius"], "D9 Aries start / 2nd / last")
ok([sign(at(1, 0), 9), sign(at(2, 0), 9), sign(at(3, 0), 9)] == ["Capricorn", "Libra", "Cancer"], "D9 fixed->9th, dual->5th, movable->same")
ok([sign(at(0, 1), 10), sign(at(1, 1), 10)] == ["Aries", "Capricorn"], "D10 odd same sign, even 9th")
ok([sign(at(0, 5), 3), sign(at(0, 15), 3), sign(at(0, 25), 3)] == ["Aries", "Leo", "Sagittarius"], "D3 1st/5th/9th")
ok([sign(at(0, 1), 12), sign(at(0, 29), 12)] == ["Aries", "Pisces"], "D12 sequence")
ok([sign(at(0, 1), 7), sign(at(1, 1), 7)] == ["Aries", "Scorpio"], "D7 odd same, even 7th")
ok([sign(at(0, d), 30) for d in (2, 7, 15, 20, 28)] == ["Aries", "Aquarius", "Sagittarius", "Gemini", "Libra"], "D30 odd signs")
ok([sign(at(1, d), 30) for d in (2, 8, 15, 22, 28)] == ["Taurus", "Virgo", "Pisces", "Capricorn", "Scorpio"], "D30 even signs")
ok([sign(at(0, 0), 60), sign(at(0, .5), 60), sign(at(0, 29.99), 60)] == ["Aries", "Taurus", "Pisces"], "D60 from the sign, 30' parts")
ok([sign(at(i, 0), 27) for i in range(4)] == ["Aries", "Cancer", "Libra", "Capricorn"], "D27 by element")
ok([sign(at(0, 5), 2), sign(at(0, 20), 2), sign(at(1, 5), 2), sign(at(1, 20), 2)] == ["Leo", "Cancer", "Cancer", "Leo"], "D2 Sun/Moon hora")
ok([sign(at(i, 0), 16) for i in (0, 1, 2)] == ["Aries", "Leo", "Sagittarius"], "D16 modality starts")
ok([sign(at(i, 0), 20) for i in (0, 1, 2)] == ["Aries", "Sagittarius", "Leo"], "D20 modality starts")
ok([sign(at(0, 0), 24), sign(at(1, 0), 24)] == ["Leo", "Cancer"], "D24 odd Leo, even Cancer")
ok([sign(at(0, 0), 40), sign(at(1, 0), 40)] == ["Aries", "Libra"], "D40 odd Aries, even Libra")
ok([sign(at(i, 0), 45) for i in (0, 1, 2)] == ["Aries", "Leo", "Sagittarius"], "D45 modality starts")
ok([sign(at(0, d), 4) for d in (1, 8, 16, 25)] == ["Aries", "Cancer", "Libra", "Capricorn"], "D4 kendras")
ok([sign(at(0, 1), 5), sign(at(0, 7), 5), sign(at(1, 1), 5)] == ["Aries", "Aquarius", "Taurus"], "D5 odd/even tables")
ok([sign(at(0, 1), 6), sign(at(1, 1), 6)] == ["Aries", "Libra"], "D6 odd Aries, even Libra")
ok([sign(at(0, 1), 8), sign(at(1, 1), 8), sign(at(2, 1), 8)] == ["Aries", "Sagittarius", "Leo"], "D8 modality starts")

# --- closed forms and invariants over random longitudes
random.seed(7); bad = 0
for _ in range(5000):
    lon = random.random() * 360
    if dv.amsa(lon, 9)["sign_index"] != int(lon * 9 / 30) % 12: bad += 1
    s0, d0 = int(lon // 30), lon - int(lon // 30) * 30
    if dv.amsa(lon, 12)["sign_index"] != (s0 + int(d0 / 2.5)) % 12: bad += 1
    if dv.amsa(lon, 60)["sign_index"] != (s0 + int(d0 * 2)) % 12: bad += 1
    if dv.amsa(lon, 1)["sign_index"] != int(lon // 30): bad += 1
    for n in dv.SUPPORTED:
        a = dv.amsa(lon, n)
        if not (0 <= a["sign_index"] < 12 and 0 <= a["position_in_amsa"] <= 1 and a["amsa"] >= 1): bad += 1
ok(bad == 0, "closed forms D1/D9/D12/D60 and range checks on 5000 random longitudes")
ok(dv.parse_charts("D9, d10") == [9, 10] and dv.parse_charts("all") == dv.SUPPORTED, "chart spec parsing")
try: dv.parse_charts("D11"); ok(False, "D11 raises")
except ValueError: ok(True, "D11 raises an explicit error")

# --- Dev's reference chart (independent pyjhora run, saved earlier)
B, LAT, LON = "2004-03-22T20:50:00+05:30", 28.9845, 77.7064
c = engine.natal(B, LAT, LON)
ok(c["lagna"]["sign"] == "Libra" and abs(c["lagna"]["degree_in_sign"] - 9.35) < 0.05, f"lagna Libra 9deg21' ({c['lagna']['dms']})")
ref = {"Sun": ("Pisces", 8.42), "Moon": ("Pisces", 28.38), "Mars": ("Taurus", 6.93), "Mercury": ("Pisces", 24.95),
       "Jupiter": ("Leo", 17.73), "Venus": ("Aries", 24.2), "Saturn": ("Gemini", 12.57), "Rahu": ("Aries", 19.45),
       "Ketu": ("Libra", 19.45)}
for n, (s, d) in ref.items():
    p = c["planets"][n]
    ok(p["sign"] == s and abs(p["degree_in_sign"] - d) < 0.05, f"D1 {n} {s} {d} (got {p['sign']} {p['degree_in_sign']:.2f})")
ok(c["planets"]["Mercury"]["dignity"] == "debilitated", "Mercury debilitated in Pisces")
ok(c["planets"]["Jupiter"]["retrograde"] is True, "Jupiter retrograde")
ok(abs(c["ayanamsha_degrees"] - 23.9161) < 0.01, f"Lahiri ayanamsha 23.9161 (got {c['ayanamsha_degrees']})")
ok(c["planets"]["Venus"]["house"] == 7 and c["planets"]["Ketu"]["house"] == 1 and c["planets"]["Mars"]["house"] == 8, "houses Ve7 Ke1 Ma8")
d = engine.divisional(c, [1, 9])
d9 = d["D9"]
exp9 = {"Sun": "Virgo", "Moon": "Pisces", "Mars": "Pisces", "Mercury": "Aquarius", "Jupiter": "Virgo",
        "Venus": "Scorpio", "Saturn": "Capricorn", "Rahu": "Virgo", "Ketu": "Pisces"}
ok(d9["lagna"]["sign"] == "Sagittarius", "D9 lagna Sagittarius")
for n, s in exp9.items():
    ok(d9["planets"][n]["sign"] == s, f"D9 {n} {s}")
ok(d9["planets"]["Moon"]["same_sign_as_d1"] and d9["planets"]["Saturn"]["dignity"] == "own", "D9 Moon vargottama, Saturn own")
ok(d9["planets"]["Mars"]["dignity"] == "friend", "D9 Mars in Pisces is a friend sign (Mars debilitates only in Cancer)")
ok(d9["planets"]["Moon"]["house"] == 4 and d9["planets"]["Venus"]["house"] == 12, "D9 houses Moon 4, Venus 12")
x = engine.cross_chart(c, "saturn", [1, 9, 10])
ok(x["summary"]["charts_in_own_or_exalted"] == ["D9"] or "D9" in x["summary"]["charts_in_own_or_exalted"], f"Saturn cross-chart dignity {x['summary']}")
ok(engine.natal(B, LAT, LON) is not engine.natal(B, LAT, LON), "natal returns private copies (cache not corruptible)")
m = engine.meta(B, LAT, LON)
ok(all(k in m for k in ("swiss_ephemeris_version", "ayanamsha", "nodes", "house_system", "dasha_year", "birth", "calculated_at_utc")), "meta block complete")
ok(m["birth"]["timezone_offset"] == "+05:30", "meta timezone +05:30")
try: engine.natal("2004-03-22T20:50:00", LAT, LON); ok(False, "missing offset raises")
except ValueError: ok(True, "missing UTC offset raises")
try: engine.natal(B, 95, LON); ok(False, "bad latitude raises")
except ValueError: ok(True, "latitude out of range raises")
print("ALL PASSED" if not fails else f"{fails} FAILED"); sys.exit(1 if fails else 0)
