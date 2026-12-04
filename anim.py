"""anim.py - a live, dependency-free transit animation (SVG + JS) served by the Space.

A tool result carries a signed link; the page fetches its own data from /anim/data. Nothing is stored.
The link holds the birth data it needs (signed, readable, expires in 7 days): treat it as private.
"""
from __future__ import annotations

import json
import math
from datetime import timedelta

import engine
import forecast
import oauth
import transits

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
         days: int = 0, chart: str = "", mode: str = "") -> dict:
    """Signed animation URL for a window. days>0 is used when end is empty."""
    pl = _payload(birth_iso, lat, lon, start, end, planets, days)
    s, e, names = pl["s"], pl["e"], pl["p"]
    tok = oauth.seal(PURPOSE, pl, ttl=TTL)
    url = f"{oauth.base()}/anim?t={tok}"
    if chart:
        import divisional as dv
        c = dv.parse_charts(chart)
        if len(c) != 1:
            raise ValueError("chart must be a single divisional chart such as D9")
        url += f"&v=D{c[0]}"
    if mode:
        if mode not in ("natal", "transit", "overlay"):
            raise ValueError("mode must be natal, transit or overlay")
        url += f"&m={mode}"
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
    import divisional as dv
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
            "colors": COLORS, "planets": names, "times": times, "lons": lons, "retro": retro, "events": events,
            "window": {"from": p["s"], "to": p["e"]}, "signs": [x[:3] for x in dv.SIGNS]}


def dv_signs():
    import divisional as dv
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


def page_html(data: dict | None = None, chart: str = "", mode: str = "") -> str:
    """The whole animation as one self-contained HTML string. With data, nothing is fetched (works in any sandbox)."""
    if data is None:
        return PAGE
    d = dict(data)
    if chart:
        d["chart"] = chart
    if mode:
        d["mode"] = mode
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
.k{color:var(--dim);font-size:12px;margin-bottom:4px}
</style></head><body><div class="wrap">
<h1>Transit chart</h1><div class="sub" id="sub">loading…</div><div id="err"></div>
<div class="grid"><div class="card"><div id="date">—</div><div id="cname"></div><svg id="ch" viewBox="-12 -12 424 424"></svg>
<div class="row" id="vb"></div><div class="row" id="mb"></div>
<input type="range" id="scrub" min="0" max="1000" value="0">
<div class="row"><button id="play">Pause</button><button id="rst">Restart</button><label>speed <input type="range" id="spd" min="1" max="10" value="4"></label></div></div>
<div><div class="card"><div class="k" id="tk">TRANSITING PLANETS IN THIS CHART</div><table id="tbl"><thead><tr><th>Planet</th><th>Sign</th><th>House</th><th>From Moon</th></tr></thead><tbody></tbody></table></div>
<div class="card" style="margin-top:14px"><div class="k">EVENTS</div><div id="ev"></div></div></div></div>
<div class="foot">North Indian chart: house 1 is the top diamond, houses run anticlockwise; the small number in each house is its sign (1 = Aries). Regular text = natal planets, bold = transiting. Sidereal (Lahiri), whole-sign.</div>
</div><div id="toast"></div>
<script>
(async()=>{
const NS="http://www.w3.org/2000/svg",$=id=>document.getElementById(id),t=new URL(location).searchParams.get("t");
const D=window.__DATA__||await (await fetch("/anim/data?t="+encodeURIComponent(t||""))).json();
if(D.error){$("err").textContent=D.error;$("sub").textContent="";return}
const ab={Sun:"Su",Moon:"Mo",Mars:"Ma",Mercury:"Me",Jupiter:"Ju",Venus:"Ve",Saturn:"Sa",Rahu:"Ra",Ketu:"Ke"},SG=D.signs;
const C=ab,V=D.vargas;let cur="D1",mode=D.mode||"overlay";if(D.chart&&V[D.chart])cur=D.chart;
const S=$("ch");function el(n,a,p){const e=document.createElementNS(NS,n);for(const k in a)e.setAttribute(k,a[k]);(p||S).appendChild(e);return e}
// geometry of the 12 houses (400 x 400), house 1 = top kite, anticlockwise
const Pt=(...a)=>a.map(p=>p.join(",")).join(" ");
const O=[200,200],T=[200,0],R=[400,200],B=[200,400],L=[0,200],A=[0,0],Bc=[400,0],Cc=[400,400],Dc=[0,400],q1=[100,100],q2=[300,100],q3=[300,300],q4=[100,300];
const HP={1:[T,q2,O,q1],4:[L,q1,O,q4],7:[B,q4,O,q3],10:[R,q3,O,q2],2:[A,T,q1],3:[A,q1,L],5:[L,q4,Dc],6:[Dc,q4,B],8:[B,q3,Cc],9:[Cc,q3,R],11:[R,q2,Bc],12:[Bc,q2,T]};
const CEN={1:[200,64],4:[64,200],7:[200,336],10:[336,200],2:[100,30],3:[30,100],5:[30,300],6:[100,370],8:[300,370],9:[370,300],11:[370,100],12:[300,30]};
const LAB={1:[200,186],4:[116,205],7:[200,222],10:[284,205],2:[100,84],3:[84,104],5:[84,304],6:[100,322],8:[300,322],9:[316,304],11:[316,104],12:[300,84]};
const MAXC={1:3,4:3,7:3,10:3,2:3,3:2,5:2,6:3,8:3,9:2,11:2,12:3};
const hg={};
for(let h=1;h<=12;h++){el("polygon",{points:Pt(...HP[h]),fill:(h==1||h==4||h==7||h==10)?"rgba(232,200,114,.06)":"rgba(255,255,255,.025)",stroke:"rgba(232,200,114,.55)","stroke-width":1.1});}
el("rect",{x:0,y:0,width:400,height:400,fill:"none",stroke:"rgba(232,200,114,.85)","stroke-width":1.8});
for(let h=1;h<=12;h++){const [x,y]=LAB[h];hg[h]={sn:el("text",{x,y,"text-anchor":"middle","dominant-baseline":"middle",fill:"rgba(232,200,114,.7)","font-size":11}),g:el("g",{}),key:""}}
const asc=el("text",{x:200,y:14,"text-anchor":"middle",fill:"rgba(232,200,114,.7)","font-size":9});asc.textContent="ASC";
function drawHouse(h,nat,tr){const key=nat.join()+"|"+tr.join();if(hg[h].key===key)return;hg[h].key=key;const g=hg[h].g;while(g.firstChild)g.removeChild(g.firstChild);
 const items=[...nat.map(n=>({n,tr:0})),...tr.map(n=>({n,tr:1}))];const per=MAXC[h],lines=[];for(let i=0;i<items.length;i+=per)lines.push(items.slice(i,i+per));
 const lh=15,[cx,cy]=CEN[h];lines.forEach((ln,li)=>{const y=cy+(li-(lines.length-1)/2)*lh;const tx=el("text",{x:cx,y,"text-anchor":"middle","dominant-baseline":"middle","font-size":12.5},g);
  ln.forEach((it,k)=>{const sp=document.createElementNS(NS,"tspan");sp.textContent=(k?" ":"")+C[it.n.n||it.n]+(it.tr&&it.n.r?"ₚ":"");
   const nm=it.n.n||it.n;sp.setAttribute("fill",D.colors[nm]);if(it.tr){sp.setAttribute("font-weight","700");sp.setAttribute("font-size","14");if(it.n.r)sp.setAttribute("text-decoration","underline")}else{sp.setAttribute("opacity",".72")}tx.appendChild(sp)})})}
const N=D.times.length;let pos=0,playing=true,last=performance.now(),shown=new Set();
const fmt=s=>new Date(s).toLocaleDateString(undefined,{year:"numeric",month:"short",day:"numeric"});
$("sub").textContent=fmt(D.window.from)+" → "+fmt(D.window.to)+" · "+D.planets.length+" transiting planets";
function mk(id,items,fn,on){const b=$(id);b.innerHTML="";items.forEach(([v,lab])=>{const x=document.createElement("button");x.textContent=lab;x.dataset.v=v;x.onclick=()=>{fn(v);[...b.children].forEach(c=>c.classList.toggle("on",c.dataset.v===v))};if(v===on)x.classList.add("on");b.appendChild(x)})}
mk("mb",[["natal","Natal"],["transit","Transit"],["overlay","Overlay"]],v=>{mode=v},mode);
const quick=["D1","D9","D10"].filter(k=>V[k]);mk("vb",quick.map(v=>[v,v]),v=>{cur=v;sel.value=v;[...$("vb").children].forEach(c=>c.classList.toggle("on",c.dataset.v===v))},cur);
const sel=document.createElement("select");Object.keys(V).forEach(k=>{const o=document.createElement("option");o.value=k;o.textContent=k+" "+V[k].name;sel.appendChild(o)});
sel.onchange=()=>{cur=sel.value;[...$("vb").children].forEach(c=>{if(c.tagName=="BUTTON")c.classList.toggle("on",c.dataset.v===cur)})};$("vb").appendChild(sel);
const tb=document.querySelector("#tbl tbody");D.planets.forEach(n=>{const tr=document.createElement("tr");tr.innerHTML=`<td><span class="dot" style="background:${D.colors[n]}"></span>${n}</td><td></td><td></td><td></td>`;tb.appendChild(tr);D["row_"+n]=tr});
const ev=$("ev");D.events.forEach(e=>{const d=document.createElement("div");d.textContent=fmt(e.t)+" · "+e.text;e.el=d;ev.appendChild(d)});if(!D.events.length)ev.textContent="no events in this window";
function toast(s){const x=$("toast");x.textContent=s;x.style.opacity=1;clearTimeout(toast.h);toast.h=setTimeout(()=>x.style.opacity=0,2400)}
function draw(){pos=Math.max(0,Math.min(N-1,pos));const i=Math.min(N-1,Math.round(pos)),v=V[cur],lg=v.lagna;
 const span=(new Date(D.window.to)-new Date(D.window.from))/864e5;
 $("date").textContent=new Date(D.times[Math.min(N-1,Math.floor(pos))]).toLocaleString(undefined,{year:"numeric",month:"short",day:"numeric",hour:span<40?"2-digit":undefined});
 $("cname").textContent=cur+" "+v.name+" · "+v.topic+" · Lagna "+SG[lg]+" · "+(mode=="natal"?"natal":mode=="transit"?"transits only":"natal + transits");
 const nat=Array.from({length:13},()=>[]),trn=Array.from({length:13},()=>[]);
 if(mode!="transit")Object.entries(v.natal).forEach(([p,s])=>nat[((s-lg+12)%12)+1].push(p));
 const d1=V.D1;
 D.planets.forEach(p=>{const s=parseInt(v.tr[p][i],16),h=((s-lg+12)%12)+1,rt=D.retro[p][i]==1;
  if(mode!="natal")trn[h].push({n:p,r:rt});
  const tds=D["row_"+p].children,lon=D.lons[p][i];tds[1].textContent=SG[s]+(rt?" ℞":"")+(cur=="D1"?" "+(lon%30).toFixed(1)+"°":"");tds[2].textContent=h;
  const s1=parseInt(d1.tr[p][i],16);tds[3].textContent=((s1-D.moon_sign+12)%12)+1});
 for(let h=1;h<=12;h++){hg[h].sn.textContent=((lg+h-1)%12)+1;drawHouse(h,nat[h],trn[h])}
 $("scrub").value=Math.round(pos/(N-1)*1000);
 D.events.forEach(e=>{const hit=new Date(e.t)<=new Date(D.times[i]);e.el.className=hit?"hit":"";if(hit&&!shown.has(e)){shown.add(e);if(playing)toast(e.text)}})}
function tick(now){const dt=Math.max(0,Math.min(.25,(now-last)/1000));last=now;if(playing){pos+=dt*(+$("spd").value)*(N/40)/2.2;if(pos>=N-1){pos=N-1;playing=false;$("play").textContent="Replay"}}draw();requestAnimationFrame(tick)}
$("play").onclick=()=>{if(pos>=N-1){pos=0;shown.clear()}playing=!playing;$("play").textContent=playing?"Pause":"Play"};
$("rst").onclick=()=>{pos=0;shown.clear();playing=true;$("play").textContent="Pause"};
$("scrub").oninput=e=>{pos=e.target.value/1000*(N-1);playing=false;$("play").textContent="Play"};
const sp=new URL(location).searchParams;if(sp.get("v")&&V[sp.get("v")]){cur=sp.get("v");sel.value=cur;[...$("vb").children].forEach(c=>{if(c.tagName=="BUTTON")c.classList.toggle("on",c.dataset.v===cur)})}
if(["natal","transit","overlay"].includes(sp.get("m"))){mode=sp.get("m");[...$("mb").children].forEach(c=>c.classList.toggle("on",c.dataset.v===mode))}
requestAnimationFrame(tick)})();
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
    import divisional as dv
    pl = _payload(birth_iso, lat, lon, start, end, planets, days)
    facs = dv.parse_charts(charts or "D1,D9,D10")
    if not 2 <= int(frames) <= MAX_FRAMES:
        raise ValueError(f"frames must be between 2 and {MAX_FRAMES}")
    return build_data(pl, facs, int(frames))
