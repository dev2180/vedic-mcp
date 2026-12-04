"""Run: python tests/test_dasha.py"""
import os, random, sys
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from vedic_mcp import dasha
from vedic_mcp import engine

fails = 0
def ok(cond, msg):
    global fails
    print(("PASS " if cond else "FAIL ") + msg); fails += (not cond)

B, LAT, LON = "2004-03-22T20:50:00+05:30", 28.9845, 77.7064
c = engine.natal(B, LAT, LON)
r = dasha.vimshottari(c, B, depth="pratyantar", when_iso="2026-12-01")
bb = r["birth_balance"]
ok(bb["nakshatra"] == "Revati" and bb["nakshatra_lord"] == "Mercury" and abs(bb["balance_years"] - 2.0556) < 0.002, f"birth balance {bb['balance_ymd']} Mercury")
md = {}
for m in r["mahadashas"]: md.setdefault(m["lord"], m)  # first occurrence (Mercury recurs after 120 years)
ok(md["Mercury"]["start_date"] == "1989-04-12" and md["Ketu"]["start_date"] == "2006-04-12", "Mercury MD 1989-04-12, Ketu MD 2006-04-12 (saved export)")
ok(md["Venus"]["start_date"] == "2013-04-12" and md["Venus"]["end_date"] == "2033-04-12", "Venus MD 2013-04-12 to 2033-04-12 (saved export)")
ok(r["running"]["path"] == "Venus-Saturn-Mercury", f"running on 2026-12-01 is Venus-Saturn-Mercury ({r['running']['path']})")
ok(r["running"]["antardasha"]["start_date"] == "2026-02-10" and r["running"]["antardasha"]["end_date"] == "2029-04-12", "Ve-Sa 2026-02-10 to 2029-04-12 (saved export)")
a = dasha.vimshottari(c, B, depth="antar", when_iso="2026-12-01")
ad = {x["path"]: x for x in a["periods"]["rows"]}
ok(ad["Venus-Mercury"]["start_date"] == "2029-04-12" and ad["Venus-Ketu"]["start_date"] == "2032-02-11", "Ve-Me 2029-04-12, Ve-Ke 2032-02-11 (saved export)")
# The export labels instants in UTC. Dasha dates move ~465 days per degree of Moon longitude, so a 30-minute
# tolerance at the day boundary equals ~0.14 arcsec of Moon position (ephemeris-level agreement).
exp = {"Venus-Saturn-Saturn": "2026-02-10", "Venus-Saturn-Mercury": "2026-08-12", "Venus-Saturn-Ketu": "2027-01-23",
       "Venus-Saturn-Venus": "2027-03-31", "Venus-Saturn-Sun": "2027-10-10", "Venus-Saturn-Moon": "2027-12-07",
       "Venus-Saturn-Mars": "2028-03-12", "Venus-Saturn-Rahu": "2028-05-19", "Venus-Saturn-Jupiter": "2028-11-08",
       "Venus-Mercury-Venus": "2029-11-05"}
wide = dasha.vimshottari(c, B, depth="pratyantar", from_date="2026-02-10", to_date="2030-12-31", when_iso="2026-12-01")
pd = {x["path"]: x for x in wide["periods"]["rows"]}
good = 0
for k, v in exp.items():
    t = datetime.fromisoformat(pd[k]["start"]).astimezone(timezone.utc) - timedelta(minutes=30)
    good += t.strftime("%Y-%m-%d") == v
ok(good == len(exp), f"{good}/{len(exp)} pratyantar starts match the saved export (UTC labels, 30 min tolerance)")
ok(pd["Venus-Mercury-Venus"]["end_date"] in ("2030-04-26", "2030-04-27"), f"Ve-Me-Ve ends 2030-04-26 (got {pd['Venus-Mercury-Venus']['end_date']})")
# structure
m0 = dasha.mahadashas(c["planets"]["Moon"]["longitude"], datetime.fromisoformat(B).astimezone(timezone.utc), 365.25)
ok([p[0] for p in m0[:4]] == ["Mercury", "Ketu", "Venus", "Sun"], "mahadasha order")
for lord, s, e in m0[:3]:
    ch = dasha._children(lord, s, e - s)
    ok(len(ch) == 9 and ch[0][0] == lord and ch[0][1] == s and abs((ch[-1][2] - e).total_seconds()) < 1 and all(abs((ch[i][2] - ch[i + 1][1]).total_seconds()) < 1e-3 for i in range(8)), f"{lord}: 9 children, start with own lord, tile the parent exactly")
ok(abs(sum(dasha.YEARS.values()) - 120) < 1e-9, "cycle is 120 years")
random.seed(3); bad = 0
for _ in range(300):
    y, mth, dd = random.randint(1995, 2100), random.randint(1, 12), random.randint(1, 28)
    rr = dasha.vimshottari(c, B, depth="maha", when_iso=f"{y}-{mth:02d}-{dd:02d}")
    run = rr["running"]
    if not run or not (run["pratyantar"]["start"] <= datetime(y, mth, dd, tzinfo=timezone(timedelta(hours=5, minutes=30))).isoformat(timespec="seconds") < run["pratyantar"]["end"] or abs(datetime.fromisoformat(run["pratyantar"]["start"]).timestamp() - datetime(y, mth, dd, tzinfo=timezone(timedelta(hours=5, minutes=30))).timestamp()) < 1):
        bad += 1
ok(bad == 0, "running pratyantar contains the query date for 300 random dates 1995-2100")
# conventions
s360 = dasha.vimshottari(c, B, convention="savana_360", depth="maha", when_iso="2026-12-01")
v = next(m for m in s360["mahadashas"] if m["lord"] == "Venus")
ok(abs(v["length_days"] - 20 * 360) < 1e-6 and s360["conventions"]["year"]["days"] == 360, "savana_360 convention changes MD length to 7200 days and is reported")
ok(r["conventions"]["year"]["days"] == 365.25, "default year convention is reported (365.25)")
for bad_kw, name in (({"convention": "x"}, "bad year convention"), ({"depth": "x"}, "bad depth")):
    try: dasha.vimshottari(c, B, **bad_kw); ok(False, name + " raises")
    except ValueError: ok(True, name + " raises")
try: dasha.vimshottari(c, B, from_date="2030-01-01", to_date="2029-01-01", depth="antar"); ok(False, "reversed window raises")
except ValueError: ok(True, "reversed window raises")
tr = r["upcoming_transitions"]
ok(all(tr[k] == sorted(tr[k], key=lambda x: x["starts"]) for k in tr) and tr["mahadasha"][0]["path"] == "Sun", "upcoming transitions ascending; next MD is Sun")
far = dasha.vimshottari(c, B, depth="maha", when_iso="2300-01-01")
ok(far["running"] is None and "outside" in far["meta_warning"], "date beyond 120 years gives an explicit warning")
print("ALL PASSED" if not fails else f"{fails} FAILED"); sys.exit(1 if fails else 0)
