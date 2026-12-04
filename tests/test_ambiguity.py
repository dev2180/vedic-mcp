import os, sys, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from vedic_mcp import engine
from vedic_mcp import ambiguity
from vedic_mcp import api_tools
fails = 0
def ok(c, m):
    global fails; print(("PASS " if c else "FAIL ") + m); fails += (not c)
B, LA, LO = "2004-03-22T20:50:00+05:30", 28.9845, 77.7064
c = engine.natal(B, LA, LO); r = ambiguity.report(c, B, LA, LO)
ids = {i["id"] for i in r["items"]}
ok({"dasha_time_sensitivity", "ayanamsha", "node_type", "dasha_year", "birth_time_source"} <= ids, "core items present")
it = {i["id"]: i for i in r["items"]}
ok("13 min earlier or 3 min later" in it["lagna_D9_time"]["what"], "D9 lagna flip measured (13 earlier / 3 later)")
# verify the claim by recomputation
from datetime import datetime, timedelta
def d9(m): return engine.divisional(engine.natal((datetime.fromisoformat(B) + timedelta(minutes=m)).isoformat(), LA, LO), [9])["D9"]["lagna"]["sign"]
ok(d9(0) == d9(-12) != d9(-13) and d9(0) == d9(2) != d9(3), "flip minutes verified by direct recomputation")
ok(all(i["ai_guidance"] and i["effect"] for i in r["items"]) and r["ai_guidance"], "every item has effect + guidance")
ok(r["items"] == sorted(r["items"], key=lambda i: -ambiguity.SEV[i["severity"]]), "sorted by severity")
cp = ambiguity.compact(r); ok(cp["notes"] and all(n.startswith(("[high]", "[medium]")) for n in cp["notes"]), "compact keeps high/medium only")
ok("days per minute" in it["dasha_time_sensitivity"]["what"], "dasha days-per-minute reported")
out = json.loads(api_tools.vimshottari_dasha(B, LA, LO, "maha"))
ok("ambiguity_notes" in out["data"], "attached to dasha result")
out = json.loads(api_tools.ambiguity_report(B, LA, LO))
ok(out["status"] == "ok" and out["data"]["items"], "ambiguity_report tool")
print("ALL PASSED" if not fails else f"{fails} FAILED"); sys.exit(bool(fails))
