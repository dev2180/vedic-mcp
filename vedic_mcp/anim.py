"""anim.py - a live, dependency-free transit animation (SVG + JS) served by the Space.

A tool result carries a signed link; the page fetches its own data from /anim/data. Nothing is stored.
The link holds the birth data it needs (signed, readable, expires in 7 days): treat it as private.
"""
from __future__ import annotations

import json
import math
from datetime import timedelta

from vedic_mcp import core
from vedic_mcp import engine
from vedic_mcp import forecast
from vedic_mcp import layouts
from vedic_mcp import oauth
from vedic_mcp import transits

PURPOSE = "anim"
TTL = 7 * 86400
MAX_FRAMES = 700
COLORS = {"Sun": "#ffc857", "Moon": "#e8eaf6", "Mars": "#ff6b5a", "Mercury": "#7ee0a6", "Jupiter": "#f2c14e",
          "Venus": "#ff9ecb", "Saturn": "#8da2ff", "Rahu": "#b68cff", "Ketu": "#c9a27a"}
DEFAULT_PLANETS = ["Sun", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu"]


def _payload(birth_iso: str, lat: float, lon: float, start: str, end: str, planets: str, days: int) -> dict:
    """Validated window description shared by the link and the self-contained tools."""
    tz = transits.birth_tz(birth_iso)
    s = transits.when_dt(start, tz)
    names = [x.strip().title() for x in planets.split(",") if x.strip()] or list(DEFAULT_PLANETS)
    for n in names:
        if n not in engine.PLANETS:
            raise ValueError(f"unknown planet '{n}'")
    e = transits.when_dt(end, tz) if end else s + timedelta(days=days or 120)
    if e <= s:
        raise ValueError("end must be after start")
    span = (e - s).days
    if span > 3660:
        raise ValueError("animation window is limited to 3660 days")
    if "Moon" in names and span > 90:
        raise ValueError("a window with the Moon is limited to 90 days; drop the Moon or shorten the window")
    return {"b": birth_iso, "la": lat, "lo": lon, "s": transits.iso(s), "e": transits.iso(e), "p": names}


def link(birth_iso: str, lat: float, lon: float, start: str = "", end: str = "", planets: str = "",
         days: int = 0, chart: str = "", mode: str = "", style: str = "", layers: str = "") -> dict:
    """Signed animation URL for a window. days>0 is used when end is empty."""
    pl = _payload(birth_iso, lat, lon, start, end, planets, days)
    s, e, names = pl["s"], pl["e"], pl["p"]
    tok = oauth.seal(PURPOSE, pl, ttl=TTL)
    url = f"{oauth.base()}/anim?t={tok}"
    if chart:
        from vedic_mcp import divisional as dv
        c = dv.parse_charts(chart)
        if len(c) != 1:
            raise ValueError("chart must be a single divisional chart such as D9")
        url += f"&v=D{c[0]}"
    if mode:
        if mode not in ("natal", "transit", "overlay"):
            raise ValueError("mode must be natal, transit or overlay")
        url += f"&m={mode}"
    if style:
        if style not in layouts.STYLES:
            raise ValueError(f"style must be one of {', '.join(layouts.STYLES)}")
        url += f"&s={style}"
    if layers:
        lay = parse_layers(layers)
        url += f"&l={lay['lines']}" + ("&nak=1" if lay["nak"] else "") + ("&deg=1" if lay["deg"] else "")
    return {"url": url, "window": {"from": s, "to": e}, "planets": names,
            "expires_in_days": 7,
            "ai_instruction": ("Give the user this link and say it opens a live North Indian (diamond) chart animation of the transit window "
                               "(switch D1/D9/D10/any varga, natal / transit / overlay, play/pause, speed, scrub, events as they pass). It cannot be embedded inline in the "
                               "chat unless this client supports interactive widgets. The link contains the birth data."),
            "note": "Rendered in the browser from this server's own ephemeris; positions are sidereal Lahiri."}


def build_data(p: dict, vargas: list[int] | None = None, max_frames: int = MAX_FRAMES) -> dict:
    chart = engine.natal(p["b"], p["la"], p["lo"])
    tz = transits.birth_tz(p["b"])
    s = transits.when_dt(p["s"], tz)
    e = transits.when_dt(p["e"], tz)
    jd0, jd1 = transits.to_jd(s), transits.to_jd(e)
    names = [n for n in p["p"] if n in engine.PLANETS]
    n_frames = min(max_frames, max(60, int((jd1 - jd0) / (0.25 if "Moon" in names else 1.0)) + 1))
    n_frames = max(2, min(n_frames, MAX_FRAMES))
    step = (jd1 - jd0) / (n_frames - 1)
    times, lons, retro = [], {n: [] for n in names}, {n: [] for n in names}
    for k in range(n_frames):
        jd = jd0 + k * step
        times.append(transits.iso(transits.from_jd(jd, tz)))
        for n in names:
            lo, sp = forecast._lon_speed(jd, n)
            lons[n].append(round(lo, 3))
            retro[n].append(1 if (sp < 0 and n not in ("Rahu", "Ketu")) else 0)
    ev_planets = ",".join(n for n in names if n != "Moon")
    events = []
    if ev_planets:
        tl = transits.timeline(chart, p["b"], p["s"], p["e"], ev_planets)
        for x in tl["events"][:80]:
            if x["type"] == "ingress":
                txt = f"{x['planet']} enters {x['to_sign']} (house {x['house_from_lagna']})"
            elif x["type"].startswith("station"):
                txt = f"{x['planet']} stations {'retrograde' if x['type'].endswith('retrograde') else 'direct'}"
            else:
                txt = f"{' + '.join(x['planets'])} conjunct in {x['in_sign']}"
            events.append({"t": x["time"], "text": txt})
    from vedic_mcp import divisional as dv
    from vedic_mcp import chart as chartmod
    N = chart["planets"]
    want = list(dict.fromkeys([1] + (vargas or dv.SUPPORTED)))
    vargas = {}
    for n in want:
        lag = dv.amsa(chart["lagna"]["longitude"], n)["sign_index"]
        vargas[f"D{n}"] = {
            "name": dv.NAMES[n], "topic": dv.TOPIC[n], "lagna": lag,
            "natal": {q: dv.amsa(N[q]["longitude"], n)["sign_index"] for q in engine.PLANETS},
            "tr": {q: "".join("0123456789ab"[dv.amsa(lo, n)["sign_index"]] for lo in lons[q]) for q in names}}
    return {"vargas": vargas, "moon_sign": N["Moon"]["sign_index"], "lagna_sign": chart["lagna"]["sign_index"],
            "natal_lons": {q: round(N[q]["longitude"], 3) for q in engine.PLANETS},
            "natal_retro": {q: 1 if N[q].get("retrograde") else 0 for q in engine.PLANETS},
            "layouts": layouts.all_geometry(), "nakshatras": core.NAKSHATRAS, "aspects": chartmod.ASPECTS,
            "colors": COLORS, "planets": names, "times": times, "lons": lons, "retro": retro, "events": events,
            "window": {"from": p["s"], "to": p["e"]}, "signs": [x[:3] for x in dv.SIGNS]}


def dv_signs():
    from vedic_mcp import divisional as dv
    return dv.SIGNS


async def data(request):
    from starlette.responses import JSONResponse
    p = oauth.unseal(PURPOSE, request.query_params.get("t", ""))
    if not p:
        return JSONResponse({"error": "link expired or invalid"}, status_code=400,
                            headers={"Cache-Control": "no-store"})
    try:
        return JSONResponse(build_data(p), headers={"Cache-Control": "private, max-age=300"})
    except Exception as ex:  # noqa: BLE001
        return JSONResponse({"error": str(ex)}, status_code=400)


async def page(request):
    from starlette.responses import HTMLResponse
    return HTMLResponse(PAGE, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
                                       "X-Robots-Tag": "noindex"})


def attach(app) -> None:
    from starlette.routing import Route
    app.router.routes[0:0] = [Route("/anim", page, methods=["GET"]), Route("/anim/data", data, methods=["GET"])]


def parse_layers(text: str) -> dict:
    """'lines,nakshatra,degrees' -> page layer settings. lines / lines_transit / lines_natal pick which aspect lines."""
    got = {x.strip().lower() for x in (text or "").split(",") if x.strip()}
    bad = got - {"lines", "lines_transit", "lines_natal", "nakshatra", "degrees"}
    if bad:
        raise ValueError(f"unknown layer {sorted(bad)}; use lines, lines_transit, lines_natal, nakshatra, degrees")
    lines = "both" if "lines" in got else "transit" if "lines_transit" in got else "natal" if "lines_natal" in got else "off"
    return {"lines": lines, "nak": "nakshatra" in got, "deg": "degrees" in got}


def page_html(data: dict | None = None, chart: str = "", mode: str = "", style: str = "", layers: str = "") -> str:
    """The whole animation as one self-contained HTML string. With data, nothing is fetched (works in any sandbox)."""
    if data is None:
        return PAGE
    d = dict(data)
    if chart:
        d["chart"] = chart
    if mode:
        d["mode"] = mode
    if style:
        if style not in layouts.STYLES:
            raise ValueError(f"style must be one of {', '.join(layouts.STYLES)}")
        d["style"] = style
    if layers:
        d["layers"] = parse_layers(layers)
    blob = json.dumps(d, separators=(",", ":")).replace("</", "<\\/")
    return PAGE.replace("<script>\n(async()", f"<script>window.__DATA__={blob};</script>\n<script>\n(async()", 1)


# Geometry for AI that wants to draw the North Indian chart itself (400 x 400 canvas, house 1 = top kite)
LAYOUT = {
    "canvas": [400, 400],
    "rule": "house h shows sign ((lagna_sign + h - 1) % 12) + 1; houses run anticlockwise from the top kite",
    "outer_square": [[0, 0], [400, 0], [400, 400], [0, 400]],
    "inner_diamond": [[200, 0], [400, 200], [200, 400], [0, 200]],
    "diagonals": [[[0, 0], [400, 400]], [[400, 0], [0, 400]]],
    "houses": {
        "1": {"polygon": [[200, 0], [300, 100], [200, 200], [100, 100]], "planets_at": [200, 64], "sign_label_at": [200, 186]},
        "2": {"polygon": [[0, 0], [200, 0], [100, 100]], "planets_at": [100, 30], "sign_label_at": [100, 84]},
        "3": {"polygon": [[0, 0], [100, 100], [0, 200]], "planets_at": [30, 100], "sign_label_at": [84, 104]},
        "4": {"polygon": [[0, 200], [100, 100], [200, 200], [100, 300]], "planets_at": [64, 200], "sign_label_at": [116, 205]},
        "5": {"polygon": [[0, 200], [100, 300], [0, 400]], "planets_at": [30, 300], "sign_label_at": [84, 304]},
        "6": {"polygon": [[0, 400], [100, 300], [200, 400]], "planets_at": [100, 370], "sign_label_at": [100, 322]},
        "7": {"polygon": [[200, 400], [100, 300], [200, 200], [300, 300]], "planets_at": [200, 336], "sign_label_at": [200, 222]},
        "8": {"polygon": [[200, 400], [300, 300], [400, 400]], "planets_at": [300, 370], "sign_label_at": [300, 322]},
        "9": {"polygon": [[400, 400], [300, 300], [400, 200]], "planets_at": [370, 300], "sign_label_at": [316, 304]},
        "10": {"polygon": [[400, 200], [300, 300], [200, 200], [300, 100]], "planets_at": [336, 200], "sign_label_at": [284, 205]},
        "11": {"polygon": [[400, 200], [300, 100], [400, 0]], "planets_at": [370, 100], "sign_label_at": [316, 104]},
        "12": {"polygon": [[400, 0], [300, 100], [200, 0]], "planets_at": [300, 30], "sign_label_at": [300, 84]}},
}


PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Transit chart · Vedic MCP</title>
<link rel="icon" href="/icon.png"><style>
:root{--g:#e8c872;--ink:#e9ecff;--dim:#8d94bf}
*{box-sizing:border-box}body{margin:0;background:radial-gradient(1200px 700px at 50% 0,#17205a 0,#070b1c 60%);color:var(--ink);
font:15px/1.4 Georgia,'Times New Roman',serif;min-height:100vh}
.wrap{max-width:1020px;margin:0 auto;padding:14px}
h1{font-weight:400;font-size:20px;letter-spacing:.14em;text-transform:uppercase;color:var(--g);margin:6px 0 2px;text-align:center}
.sub{text-align:center;color:var(--dim);font-size:13px;margin-bottom:8px}
.grid{display:grid;grid-template-columns:minmax(0,1.25fr) minmax(0,1fr);gap:14px}
@media(max-width:780px){.grid{grid-template-columns:1fr}}
.card{background:rgba(255,255,255,.04);border:1px solid rgba(232,200,114,.25);border-radius:16px;padding:10px}
svg{width:100%;height:auto;display:block}
#date{font-size:21px;text-align:center;color:var(--g);margin:2px 0 4px;font-variant-numeric:tabular-nums}
.row{display:flex;gap:8px;align-items:center;flex-wrap:wrap;justify-content:center;margin:6px 0}
button,select{background:rgba(232,200,114,.1);color:var(--g);border:1px solid rgba(232,200,114,.45);border-radius:999px;padding:6px 14px;font:inherit;font-size:14px;cursor:pointer}
button:hover{background:rgba(232,200,114,.22)}button.on{background:rgba(232,200,114,.9);color:#10143a}
select{border-radius:10px;background:#0d1236}input[type=range]{accent-color:#e8c872}#scrub{width:100%}
#cname{text-align:center;color:var(--dim);font-size:13px;margin:0 0 2px}
table{width:100%;border-collapse:collapse;font-size:13.5px}td,th{padding:3px 4px;text-align:left;border-bottom:1px solid rgba(255,255,255,.06)}
th{color:var(--dim);font-weight:400;font-size:12px}.dot{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:6px}
#ev{max-height:150px;overflow:auto;font-size:13px;color:var(--dim)}#ev div{padding:2px 0}#ev .hit{color:var(--g)}
#toast{position:fixed;left:50%;bottom:22px;transform:translateX(-50%);background:#101845;border:1px solid var(--g);color:var(--g);
padding:9px 18px;border-radius:999px;opacity:0;transition:opacity .4s;pointer-events:none;max-width:90vw;text-align:center}
#err{color:#ff9e9e;text-align:center;padding:30px}#err:empty{display:none}.foot{color:var(--dim);font-size:12px;text-align:center;margin:10px 0}
.bar{display:flex;gap:10px;align-items:center;flex-wrap:wrap;justify-content:center;position:sticky;top:0;z-index:5;padding:6px 4px;margin:-4px -4px 4px;background:rgba(10,14,40,.94);border-radius:12px}
.bar button{min-height:44px;min-width:84px;font-weight:700}.bar label{color:var(--dim);font-size:14px;display:flex;gap:6px;align-items:center}.bar input{width:110px}
.dayrow{display:flex;align-items:center;justify-content:space-between;gap:8px;margin:2px 0 4px}.dmid{flex:1;min-width:0;text-align:center}
#dn{color:var(--dim);font-size:13px;font-variant-numeric:tabular-nums}
button.sq{display:flex;flex-direction:column;align-items:center;justify-content:center;min-width:64px;min-height:56px;padding:2px 8px;border-radius:14px;font-size:26px;line-height:1}
button.sq small{font-size:11px;letter-spacing:.02em;margin-top:2px}
button:focus-visible,select:focus-visible{outline:2px solid var(--g);outline-offset:2px}
.k{color:var(--dim);font-size:12px;margin-bottom:4px}#pb button{padding:4px 9px;font-size:13px;opacity:.55}#pb button.on{opacity:1;background:rgba(232,200,114,.22);color:var(--ink)}
</style></head><body><div class="wrap">
<h1>Transit chart</h1><div class="sub" id="sub">loading…</div><div id="err"></div>
<div class="grid"><div class="card"><div class="bar" id="bar"><button id="play">Pause</button><button id="rst">Restart</button><label>speed <input type="range" id="spd" min="1" max="10" value="4"></label></div><input type="range" id="scrub" min="0" max="1000" value="0" aria-label="Position in the window"><div class="dayrow"><button class="sq" id="dm" aria-label="Back one day" title="Back one day (left arrow)">&#8249;<small>&minus;1 day</small></button><div class="dmid"><div id="date">—</div><div id="dn"></div></div><button class="sq" id="dp" aria-label="Forward one day" title="Forward one day (right arrow)">&#8250;<small>+1 day</small></button></div><div id="cname"></div><svg id="ch" viewBox="-12 -12 424 424"></svg>
<div class="row" id="vb"></div><div class="row" id="mb"></div><div class="row" id="sb"></div><div class="row" id="lb"></div><div class="row" id="pb"></div><div class="row"><button id="nk">Nakshatra</button><button id="dg">Degrees</button></div>
</div>
<div><div class="card"><div class="k" id="tk">TRANSITING PLANETS IN THIS CHART</div><table id="tbl"><thead><tr><th>Planet</th><th>Sign</th><th>House</th><th>From Moon</th><th>Nakshatra</th></tr></thead><tbody></tbody></table></div>
<div class="card" style="margin-top:14px"><div class="k">EVENTS</div><div id="ev"></div></div></div></div>
<div class="foot">Regular text = natal planets, bold = transiting, small R = retrograde. North diamond: house 1 is the top kite, houses run anticlockwise, the small number is the sign (1 = Aries). South grid: signs are fixed (Pisces top-left), the slash marks the lagna. Tap a planet chip to hide or show it; lines draw each planet's drishti (aspects). Sidereal (Lahiri), whole-sign.</div>
</div><div id="toast"></div>
<script>
(async()=>{
const NS="http://www.w3.org/2000/svg",$=id=>document.getElementById(id),sp=new URL(location).searchParams,t=sp.get("t");
const D=window.__DATA__||await (await fetch("/anim/data?t="+encodeURIComponent(t||""))).json();
if(D.error){$("err").textContent=D.error;$("sub").textContent="";return}
const AB={Sun:"Su",Moon:"Mo",Mars:"Ma",Mercury:"Me",Jupiter:"Ju",Venus:"Ve",Saturn:"Sa",Rahu:"Ra",Ketu:"Ke"},SG=D.signs,V=D.vargas,G=D.layouts,NK=D.nakshatras,ASP=D.aspects;
const ALL=Object.keys(AB),NSP=360/27;
let cur="D1",mode=D.mode||"overlay",style=D.style||"north";
const L=Object.assign({lines:"off",nak:false,deg:false},D.layers||{});
if(sp.get("s")&&G[sp.get("s")])style=sp.get("s");
if(["off","transit","natal","both"].includes(sp.get("l")))L.lines=sp.get("l");
if(sp.get("nak")==="1")L.nak=true;if(sp.get("deg")==="1")L.deg=true;
const on=new Set(sp.get("show")?sp.get("show").split(",").filter(x=>AB[x]):ALL);
if(D.chart&&V[D.chart])cur=D.chart;
const S=$("ch");
function el(n,a,p){const e=document.createElementNS(NS,n);for(const k in a)e.setAttribute(k,a[k]);(p||S).appendChild(e);return e}
const nakOf=lon=>{lon=((lon%360)+360)%360;return[Math.floor(lon/NSP),Math.floor((lon%NSP)/(NSP/4))+1]};
const ck=(s,lg)=>G[style].cell_kind==="sign"?String(s):String(((s-lg+12)%12)+1);   // sign -> cell key
const signOf=(k,lg)=>G[style].cell_kind==="sign"?+k:(lg+(+k)-1)%12;
let cells={},lineG=null,asc=null,slash=null,lastKey="",lastLines="";
function build(){
 while(S.firstChild)S.removeChild(S.firstChild);cells={};lastKey="";lastLines="";
 const g=G[style];S.setAttribute("viewBox","-6 -6 412 412");
 for(const k in g.cells){const c=g.cells[k];cells[k]={path:el("path",{d:c.d,fill:"rgba(255,255,255,.03)",stroke:"rgba(232,200,114,.55)","stroke-width":1.2,"stroke-linejoin":"round"})}}
 g.frame.forEach(f=>{if(f.rect)el("rect",{x:f.rect[0],y:f.rect[1],width:f.rect[2],height:f.rect[3],fill:"none",stroke:"rgba(232,200,114,.85)","stroke-width":1.8});
  if(f.circle)el("circle",{cx:f.circle[0],cy:f.circle[1],r:f.circle[2],fill:"#0b1030",stroke:"rgba(232,200,114,.5)","stroke-width":1.2})});
 lineG=el("g",{});
 for(const k in g.cells){const c=g.cells[k];cells[k].lab=el("text",{x:c.label_at[0],y:c.label_at[1],"text-anchor":"middle","dominant-baseline":"middle",fill:"rgba(232,200,114,.75)","font-size":10.5});cells[k].g=el("g",{});cells[k].key=""}
 slash=style==="south"?el("path",{d:"M0,0",stroke:"#e8c872","stroke-width":2.2}):null;
 if(style==="north"){asc=el("text",{x:200,y:12,"text-anchor":"middle",fill:"rgba(232,200,114,.7)","font-size":8});asc.textContent="ASC"}
}
const itemText=(p,lon,s1)=>{let x=AB[p];if(L.deg&&cur==="D1")x+=" "+(lon%30).toFixed(0)+"°";if(L.nak){const[i,pd]=nakOf(lon);x+=" "+NK[i].slice(0,3)+pd}return x};
function drawCell(k,items){const key=JSON.stringify(items);if(cells[k].key===key)return;cells[k].key=key;const g=cells[k].g;while(g.firstChild)g.removeChild(g.firstChild);
 const cap=G[style].cells[k].cap,rows=[];let row=[];
 items.forEach(it=>{if(it.t.length>5){if(row.length){rows.push(row);row=[]}rows.push([it])}else{row.push(it);if(row.length>=cap){rows.push(row);row=[]}}});if(row.length)rows.push(row);
 const [cx,cy]=G[style].cells[k].text_at,crowd=rows.length>3,lh=crowd?13.5:16,fs=crowd?11.5:13;
 rows.forEach((r,i)=>{const y=cy+(i-(rows.length-1)/2)*lh,tx=el("text",{x:cx,y,"text-anchor":"middle","dominant-baseline":"middle","font-size":fs},g);
  r.forEach((it,j)=>{const a=document.createElementNS(NS,"tspan");if(j)a.setAttribute("dx",5);a.setAttribute("fill",D.colors[it.p]);a.setAttribute("font-weight",it.tr?"700":"400");a.textContent=it.t;tx.appendChild(a);
   if(it.r){const r2=document.createElementNS(NS,"tspan");r2.setAttribute("font-size",8);r2.setAttribute("dy",-5);r2.setAttribute("font-weight",700);r2.setAttribute("fill",D.colors[it.p]);r2.textContent="R";tx.appendChild(r2);const r3=document.createElementNS(NS,"tspan");r3.setAttribute("dy",5);tx.appendChild(r3)}})})}
function drawLines(list){const sig=JSON.stringify(list);if(sig===lastLines)return;lastLines=sig;while(lineG.firstChild)lineG.removeChild(lineG.firstChild);
 list.forEach(l=>{const a=G[style].cells[l.a].text_at,b=G[style].cells[l.b].text_at;el("line",{x1:a[0],y1:a[1],x2:b[0],y2:b[1],stroke:D.colors[l.p],"stroke-width":1.4,"stroke-opacity":.55},lineG);el("circle",{cx:b[0],cy:b[1],r:3.2,fill:D.colors[l.p],"fill-opacity":.85},lineG)})}
const N=D.times.length;let pos=0,playing=true,last=performance.now(),shown=new Set(),lastNak={};
const fmt=s=>new Date(s).toLocaleDateString(undefined,{year:"numeric",month:"short",day:"numeric"});
$("sub").textContent=fmt(D.window.from)+" → "+fmt(D.window.to)+" · "+D.planets.length+" transiting planets";
function mk(id,items,fn,get){const b=$(id);b.innerHTML="";items.forEach(([v,lab])=>{const x=document.createElement("button");x.textContent=lab;x.dataset.v=v;x.onclick=()=>{fn(v);paint()};b.appendChild(x)});}
function paint(){[["mb",()=>mode],["sb",()=>style],["lb",()=>L.lines]].forEach(([id,f])=>[...$(id).children].forEach(c=>{if(c.tagName==="BUTTON")c.classList.toggle("on",c.dataset.v===f())}));
 [...$("vb").children].forEach(c=>{if(c.tagName==="BUTTON")c.classList.toggle("on",c.dataset.v===cur)});
 [...$("pb").children].forEach(c=>{if(c.dataset.p)c.classList.toggle("on",on.has(c.dataset.p))});
 $("nk").classList.toggle("on",L.nak);$("dg").classList.toggle("on",L.deg);sel.value=cur}
mk("mb",[["natal","Natal"],["transit","Transit"],["overlay","Overlay"]],v=>{mode=v});
mk("sb",[["north","North diamond"],["south","South grid"],["wheel","Wheel"]].filter(x=>G[x[0]]),v=>{style=v;build()});
mk("lb",[["off","Lines off"],["transit","Lines: transit"],["natal","Lines: natal"],["both","Lines: both"]],v=>{L.lines=v});
const quick=["D1","D9","D10"].filter(k=>V[k]);mk("vb",quick.map(v=>[v,v]),v=>{cur=v});
const sel=document.createElement("select");Object.keys(V).forEach(k=>{const o=document.createElement("option");o.value=k;o.textContent=k+" "+V[k].name;sel.appendChild(o)});
sel.onchange=()=>{cur=sel.value;paint()};$("vb").appendChild(sel);
[["All",()=>ALL.forEach(p=>on.add(p))],["None",()=>on.clear()]].forEach(([lab,fn])=>{const b=document.createElement("button");b.textContent=lab;b.onclick=()=>{fn();paint()};$("pb").appendChild(b)});
ALL.forEach(p=>{const b=document.createElement("button");b.dataset.p=p;b.innerHTML=`<span class="dot" style="background:${D.colors[p]}"></span>${AB[p]}`;b.title="show/hide "+p;b.onclick=()=>{on.has(p)?on.delete(p):on.add(p);paint()};$("pb").appendChild(b)});
$("nk").onclick=()=>{L.nak=!L.nak;paint()};$("dg").onclick=()=>{L.deg=!L.deg;paint()};
const tb=document.querySelector("#tbl tbody");D.planets.forEach(n=>{const tr=document.createElement("tr");tr.innerHTML=`<td><span class="dot" style="background:${D.colors[n]}"></span>${n}</td><td></td><td></td><td></td><td></td>`;tb.appendChild(tr);D["row_"+n]=tr});
const ev=$("ev");D.events.forEach(e=>{const d=document.createElement("div");d.textContent=fmt(e.t)+" · "+e.text;e.el=d;ev.appendChild(d)});if(!D.events.length)ev.textContent="no events in this window";
function toast(s){const x=$("toast");x.textContent=s;x.style.opacity=1;clearTimeout(toast.h);toast.h=setTimeout(()=>x.style.opacity=0,2400)}
function draw(){pos=Math.max(0,Math.min(N-1,pos));const i=Math.min(N-1,Math.round(pos)),v=V[cur],lg=v.lagna,d1=V.D1;
 const span=(new Date(D.window.to)-new Date(D.window.from))/864e5;
 $("date").textContent=new Date(D.times[Math.min(N-1,Math.floor(pos))]).toLocaleString(undefined,{year:"numeric",month:"short",day:"numeric",hour:span<40?"2-digit":undefined});
 $("dn").textContent="day "+(Math.floor((new Date(D.times[Math.min(N-1,Math.floor(pos))])-new Date(D.window.from))/864e5)+1)+" of "+(Math.round((new Date(D.window.to)-new Date(D.window.from))/864e5)+1);
 $("dm").disabled=pos<=0;$("dp").disabled=pos>=N-1;
 $("cname").textContent=cur+" "+v.name+" · "+v.topic+" · Lagna "+SG[lg]+" · "+(mode==="natal"?"natal":mode==="transit"?"transits only":"natal + transits");
 const items={},add=(k,it)=>{(items[k]=items[k]||[]).push(it)},linesOut=[];
 const wantLines=(set)=>L.lines==="both"||L.lines===set;
 const addLines=(p,s)=>{(ASP[p]||[]).forEach(n=>{const t2=(s+n-1)%12;if(t2!==s)linesOut.push({a:ck(s,lg),b:ck(t2,lg),p})})};
 if(mode!=="transit")ALL.forEach(p=>{if(!on.has(p))return;const s=v.natal[p];add(ck(s,lg),{p,t:itemText(p,D.natal_lons[p]),tr:0,r:D.natal_retro&&D.natal_retro[p]});if(wantLines("natal"))addLines(p,s)});
 D.planets.forEach(p=>{const s=parseInt(v.tr[p][i],16),h=((s-lg+12)%12)+1,rt=D.retro[p][i]==1,lon=D.lons[p][i],tds=D["row_"+p].children,nk=nakOf(lon);
  const s1=parseInt(d1.tr[p][i],16);
  tds[1].textContent=SG[s]+(rt?" ℞":"")+(cur==="D1"?" "+(lon%30).toFixed(1)+"°":"");tds[2].textContent=h;tds[3].textContent=((s1-D.moon_sign+12)%12)+1;tds[4].textContent=NK[nk[0]].slice(0,5)+" "+nk[1];
  D["row_"+p].style.opacity=on.has(p)?1:.35;
  if(L.nak&&playing&&lastNak[p]!==undefined&&lastNak[p]!==nk[0]&&on.has(p))toast(p+" enters "+NK[nk[0]]+" pada "+nk[1]);lastNak[p]=nk[0];
  if(mode==="natal"||!on.has(p))return;add(ck(s,lg),{p,t:itemText(p,lon),tr:1,r:rt});if(wantLines("transit"))addLines(p,s)});
 for(const k in cells){cells[k].lab.textContent=style==="north"?String(signOf(k,lg)+1):(G[style].cell_kind==="sign"?SG[+k]+" · "+(((+k-lg+12)%12)+1):SG[signOf(k,lg)]+" · "+(+k));
  cells[k].path.setAttribute("fill",signOf(k,lg)===lg?"rgba(232,200,114,.14)":"rgba(255,255,255,.03)");drawCell(k,items[k]||[])}
 if(slash){const o=G.south.cells[String(lg)].origin;slash.setAttribute("d","M"+(o[0]+2)+","+(o[1]+24)+" L"+(o[0]+24)+","+(o[1]+2))}
 drawLines(L.lines==="off"?[]:linesOut);
 $("scrub").value=Math.round(pos/(N-1)*1000);
 D.events.forEach(e=>{const hit=new Date(e.t)<=new Date(D.times[i]);e.el.className=hit?"hit":"";if(hit&&!shown.has(e)){shown.add(e);if(playing)toast(e.text)}})}
function tick(now){const dt=Math.max(0,Math.min(.25,(now-last)/1000));last=now;if(playing){pos+=dt*(+$("spd").value)*(N/40)/2.2;if(pos>=N-1){pos=N-1;playing=false;$("play").textContent="Replay"}}draw();requestAnimationFrame(tick)}
function stepDay(dir){playing=false;$("play").textContent=pos>=N-1&&dir>0?"Replay":"Play";lastNak={};
 const cur_i=Math.min(N-1,Math.max(0,Math.round(pos))),t0=new Date(D.times[cur_i]).getTime(),want=t0+dir*864e5-36e5;let j=cur_i;
 if(dir>0){j=cur_i+1;while(j<N-1&&new Date(D.times[j]).getTime()<want)j++}
 else{j=cur_i-1;while(j>0&&new Date(D.times[j]).getTime()>t0+dir*864e5+36e5)j--}
 pos=Math.max(0,Math.min(N-1,j));shown.clear();D.events.forEach(e=>{if(new Date(e.t)<=new Date(D.times[Math.round(pos)]))shown.add(e)})}
$("dm").onclick=()=>stepDay(-1);$("dp").onclick=()=>stepDay(1);
addEventListener("keydown",e=>{if(e.target&&/INPUT|SELECT|TEXTAREA/.test(e.target.tagName))return;if(e.key==="ArrowRight"){e.preventDefault();stepDay(1)}else if(e.key==="ArrowLeft"){e.preventDefault();stepDay(-1)}else if(e.key===" "){e.preventDefault();$("play").click()}});
$("play").onclick=()=>{if(pos>=N-1){pos=0;shown.clear()}playing=!playing;$("play").textContent=playing?"Pause":"Play"};
$("rst").onclick=()=>{pos=0;shown.clear();lastNak={};playing=true;$("play").textContent="Pause"};
$("scrub").oninput=e=>{pos=e.target.value/1000*(N-1);playing=false;$("play").textContent="Play"};
if(sp.get("v")&&V[sp.get("v")])cur=sp.get("v");if(["natal","transit","overlay"].includes(sp.get("m")))mode=sp.get("m");
build();paint();requestAnimationFrame(tick)})();
</script></body></html>"""



GUIDE = {
    "what": "Facts for drawing a North Indian (diamond) transit animation. Positions are sidereal Lahiri, whole-sign.",
    "data_schema": {
        "times": "ISO time of each frame (birth timezone), evenly spaced",
        "lons": "planet -> sidereal longitude (deg) per frame",
        "retro": "planet -> 1 if retrograde at that frame",
        "vargas": "D<n> -> {lagna: sign index 0-11, natal: planet -> sign index, tr: planet -> string, one hex digit (0-b) per frame = transit sign index in that varga}",
        "events": "ingresses, stations, conjunctions with time and text",
        "sign_index": "0 Aries ... 11 Pisces; house in a chart = ((sign - lagna) % 12) + 1"},
    "how_to_render": [
        "Easiest: call transit_animation_html and put the returned html in an artifact/canvas/HTML file or an HTML-capable widget; it is self-contained and animates by itself.",
        "Custom: draw LAYOUT (house polygons and label points), place natal planets in regular text and transiting planets in bold, and step an index through times at 10-30 frames per second.",
        "If the client cannot run HTML, render 4-8 stills (one per ingress/station event) from the same data, or describe the movement from events."],
    "do_not": ["do not invent positions; use the data as returned", "do not change the divisional or sign rules"],
}


def bundle(birth_iso: str, lat: float, lon: float, start: str = "", end: str = "", planets: str = "",
           charts: str = "D1,D9,D10", frames: int = 120, days: int = 120) -> dict:
    from vedic_mcp import divisional as dv
    pl = _payload(birth_iso, lat, lon, start, end, planets, days)
    facs = dv.parse_charts(charts or "D1,D9,D10")
    if not 2 <= int(frames) <= MAX_FRAMES:
        raise ValueError(f"frames must be between 2 and {MAX_FRAMES}")
    return build_data(pl, facs, int(frames))
