import os, sys, json
os.environ.setdefault("ORCID_CLIENT_SECRET", "test-secret")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from vedic_mcp import anim
from vedic_mcp import oauth
from vedic_mcp import api_tools
from vedic_mcp import engine
fails = 0
def ok(c, m):
    global fails; print(("PASS " if c else "FAIL ") + m); fails += (not c)
B, LA, LO = "2004-03-22T20:50:00+05:30", 28.9845, 77.7064
l = anim.link(B, LA, LO, "2026-12-01", "", "Saturn,Jupiter", 200)
tok = l["url"].split("t=")[1]
p = oauth.unseal("anim", tok); ok(p and p["p"] == ["Saturn", "Jupiter"], "signed link round-trips")
ok(oauth.unseal("anim", tok[:-2] + "xx") is None, "tampered link rejected")
ok(oauth.unseal("access", tok) is None, "link not valid as another token type")
d = anim.build_data(p)
ok(len(d["times"]) >= 60 and set(d["lons"]) == {"Saturn", "Jupiter"} and all(len(v) == len(d["times"]) for v in d["lons"].values()), "frame data consistent")
ok(any("Jupiter stations" in e["text"] or "Saturn" in e["text"] or "Jupiter" in e["text"] for e in d["events"]), "events included")
for bad, nm in ((("2026-12-01", "2026-01-01", ""), "reversed"), (("2026-12-01", "", "Pluto"), "unknown planet"), (("2026-01-01", "2040-01-01", ""), "window > 3660 days"), (("2026-01-01", "2026-12-31", "Moon"), "Moon window > 90 days")):
    try: anim.link(B, LA, LO, *bad); ok(False, nm + " raises")
    except ValueError: ok(True, nm + " raises")
for fn, args in (("transit_now", (B, LA, LO, "2026-12-01")), ("transit_timeline", (B, LA, LO, "2026-12-01", "2027-02-01", "Saturn")),
                 ("saturn_cycles", (B, LA, LO, "2026-12-01", 2, 6)), ("moon_transit", (B, LA, LO, "2026-12-01", 5)),
                 ("transit_aspects", (B, LA, LO, "2026-12-01")), ("transit_dasha", (B, LA, LO, "2026-12-01")),
                 ("eclipse_analysis", (B, LA, LO, "2026-12-01", 1.0)), ("transit_animation", (B, LA, LO, "2026-12-01"))):
    r = json.loads(getattr(api_tools, fn)(*args))
    a = r["data"].get("animation", {})
    ok(r["status"] == "ok" and str(a.get("url", "")).startswith("http") and "ai_instruction" in a, f"{fn} returns animation link")
u = anim.link(B, LA, LO, "2026-12-01", "", "", 100, "D9", "natal")["url"]
ok(u.endswith("&v=D9&m=natal"), "chart and mode pass through to the link")
for kw in (("D9,D10", "overlay"), ("D9", "sideways"), ("D11", "overlay")):
    try: anim.link(B, LA, LO, "2026-12-01", "", "", 100, *kw); ok(False, f"bad chart/mode {kw} raises")
    except ValueError: ok(True, f"bad chart/mode {kw} raises")
d = anim.build_data(oauth.unseal("anim", tok))
v = d["vargas"]
ok(set(v) == {f"D{n}" for n in __import__("vedic_mcp.divisional", fromlist=["x"]).SUPPORTED} and len(v["D9"]["tr"]["Saturn"]) == len(d["times"]), "per-varga transit signs for every frame")
ok(v["D9"]["lagna"] == 8 and v["D1"]["lagna"] == 6 and v["D9"]["natal"]["Moon"] == 11, "natal varga signs match the engine (D9 lagna Sagittarius, Moon Pisces)")
r = json.loads(api_tools.transit_animation_data(B, LA, LO, "2026-12-01", "2027-02-01", "Saturn,Jupiter", "D9", 60))["data"]
ok(r["frames"] == 60 and set(r["animation_data"]["vargas"]) == {"D1", "D9"} and len(r["layout"]["houses"]) == 12 and r["guide"]["how_to_render"], "transit_animation_data: frames, D1+D9 only, layout, guide")
h = json.loads(api_tools.transit_animation_html(B, LA, LO, "2026-12-01", "2027-02-01", "Saturn,Jupiter", "D1,D9", 60, "D9", "natal"))["data"]
ok(h["html"].startswith("<!doctype html>") and "window.__DATA__=" in h["html"] and h["html_bytes"] < 60000, f"transit_animation_html self-contained ({h['html_bytes']} bytes)")
ok("</script><script" not in h["html"].split("window.__DATA__=")[1].split("</script>")[0], "embedded data cannot break out of its script tag")
open("/tmp/embedded.html", "w").write(h["html"])
ok(json.loads(api_tools.transit_animation_data(B, LA, LO, "2026-12-01", "", "", "D11", 60))["status"] != "ok", "bad chart rejected")
print("ALL PASSED" if not fails else f"{fails} FAILED"); sys.exit(bool(fails))
