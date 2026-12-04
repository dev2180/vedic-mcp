import os, sys, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from vedic_mcp import engine
from vedic_mcp import snapshot
from vedic_mcp import api_tools
fails = 0
def ok(c, m):
    global fails; print(("PASS " if c else "FAIL ") + m); fails += (not c)
B, LA, LO = "2004-03-22T20:50:00+05:30", 28.9845, 77.7064
c = engine.natal(B, LA, LO)
ok(snapshot.parse_sections("") == snapshot.DEFAULT_SECTIONS and snapshot.parse_sections("all") == snapshot.SECTIONS, "section parsing")
try: snapshot.parse_sections("natal,bogus"); ok(False, "unknown section raises")
except ValueError as e: ok("bogus" in str(e), "unknown section raises with the name")
s = snapshot.build(c, B, LA, LO, "natal,dasha", "2026-12-01")
ok(set(s) == {"schema", "sections_returned", "as_of", "natal", "dasha"}, "only requested sections returned")
ok(s["schema"].startswith("vedic-mcp/1.0"), "versioned schema")
ok(s["dasha"]["running"]["path"] == "Venus-Saturn-Mercury", "running dasha in snapshot")
a = snapshot.build(c, B, LA, LO, "all", "2026-12-01")
ok(set(snapshot.SECTIONS) <= set(a), "all sections present")
ok(a["panchanga"]["tithi"] == "Krishna Saptami" and a["panchanga"]["vara"] == "Tuesday", "panchanga 2026-12-01: Krishna Saptami, Tuesday")
ok(a["transits"]["transits"]["Saturn"]["sign"] == "Pisces", "snapshot transits")
ok(a["upcoming"]["events"] == sorted(a["upcoming"]["events"], key=lambda e: e["time"]) and a["upcoming"]["events"], "upcoming sorted, non-empty")
ok(a["ambiguity"]["notes"], "ambiguity section")
x = snapshot.context(c, B, LA, LO, "2026-12-01")
ok(len(json.dumps(x)) < 3500, f"context is compact ({len(json.dumps(x))} bytes)")
ok(x["dasha"]["running"] == "Venus-Saturn-Mercury" and x["saturn"]["phase"].startswith("sade_sati_peak") and len(x["planets"]) == 9, "context content")
ok(x["ambiguity"] and x["ai_notes"], "context carries ambiguity + AI notes")
r = json.loads(api_tools.jyotisha_snapshot(B, LA, LO, "natal,panchanga"))
ok(r["status"] == "ok" and "meta" in r["data"], "snapshot tool incl. transparency meta")
r = json.loads(api_tools.jyotisha_snapshot(B, LA, LO, "nope"))
ok(r["status"] != "ok", "snapshot tool rejects bad section")
r = json.loads(api_tools.jyotisha_context(B, LA, LO)); ok(r["status"] == "ok" and r["data"]["lagna"].startswith("Libra"), "context tool")
print("ALL PASSED" if not fails else f"{fails} FAILED"); sys.exit(bool(fails))
