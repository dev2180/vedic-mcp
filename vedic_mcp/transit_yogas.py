"""transit_yogas.py - the yogas and doshas the sky itself is forming, and when each began and will end.

Rules are the sign-level ones read from planetary positions alone (sidereal, whole-sign): conjunctions of two planets in a
sign, malefics or benefics on both sides of the Sun or Moon (kartari), Jupiter in a kendra from the Moon, and so on. They
need no birth chart. Where they land in a particular person's chart (which house) is a second step for the caller.
"""
from __future__ import annotations

from datetime import timedelta

from vedic_mcp import transits as T
from vedic_mcp.layouts import SIGNS

MALEFIC = ("Saturn", "Mars", "Rahu", "Ketu", "Sun")
BENEFIC = ("Jupiter", "Venus", "Mercury")
HORIZON_DAYS = 60.0
STEP = 0.25     # days between samples; edges are then refined to about a minute

# name: (kind, meaning). Short on purpose: the AI interprets, this tool reports what is formed and when.
TEXT = {
    "Vish yoga": ("dosha", "Moon with Saturn: heavy, low, anxious or withdrawn mood; delays, cold or fearful state of mind."),
    "Chandra grahan yoga": ("dosha", "Moon with Rahu or Ketu: clouded mind, confusion, emotional turbulence."),
    "Surya grahan yoga": ("dosha", "Sun with Rahu or Ketu: ego or authority matters distorted or obscured."),
    "Guru Chandala yoga": ("dosha", "Jupiter with Rahu: advice, belief or teachers misleading; unconventional thinking."),
    "Angarak yoga": ("dosha", "Mars with Rahu: sudden anger, accidents, impulsive or aggressive action."),
    "Shrapit yoga": ("dosha", "Saturn with Rahu: old karmic blocks, stalled work, fear and heaviness."),
    "Chandra-Mangala yoga": ("yoga", "Moon with Mars: drive and money-making energy, also restlessness."),
    "Budhaditya yoga": ("yoga", "Sun with Mercury: sharp intellect and communication (weak if Mercury is combust)."),
    "Papa kartari on Moon": ("dosha", "Malefics hem in the Moon on both sides: mind squeezed, pressure, feeling boxed in."),
    "Papa kartari on Sun": ("dosha", "Malefics on both sides of the Sun: vitality and authority under pressure."),
    "Shubha kartari on Moon": ("yoga", "Benefics on both sides of the Moon: protected, supported, calmer mind."),
    "Shubha kartari on Sun": ("yoga", "Benefics on both sides of the Sun: protected vitality and standing."),
    "Gajakesari yoga": ("yoga", "Jupiter in a kendra (1, 4, 7, 10) from the Moon: wisdom, support, good standing."),
    "Kemadruma yoga": ("dosha", "No planet beside or in the 2nd and 12th from the Moon: feeling unsupported or alone (cancellations not checked)."),
}


def _deg(p: dict) -> float:
    return p["degree_in_sign"]


def evaluate(S: dict) -> dict:
    """Yogas present in one sky. S maps planet -> {sign_index, degree_in_sign}. Returns {key: event}."""
    sg = {n: S[n]["sign_index"] for n in S}
    out: dict = {}

    def add(name, planets, sign, detail):
        key = f"{name}|{'+'.join(sorted(planets))}|{sign}"
        out[key] = {"yoga": name, "kind": TEXT[name][0], "planets": list(planets), "sign": SIGNS[sign], "detail": detail,
                    "meaning": TEXT[name][1]}

    def pair(a, b, name):
        if sg[a] == sg[b]:
            gap = abs(_deg(S[a]) - _deg(S[b]))
            add(name, (a, b), sg[a], f"{a} {_deg(S[a]):.1f}° and {b} {_deg(S[b]):.1f}° in {SIGNS[sg[a]]} ({gap:.1f}° apart)"
                + (", close" if gap < 6 else ""))

    pair("Moon", "Saturn", "Vish yoga")
    for node in ("Rahu", "Ketu"):
        pair("Moon", node, "Chandra grahan yoga")
        pair("Sun", node, "Surya grahan yoga")
    pair("Jupiter", "Rahu", "Guru Chandala yoga")
    pair("Mars", "Rahu", "Angarak yoga")
    pair("Saturn", "Rahu", "Shrapit yoga")
    pair("Moon", "Mars", "Chandra-Mangala yoga")
    pair("Sun", "Mercury", "Budhaditya yoga")

    for pt, label in (("Moon", "Moon"), ("Sun", "Sun")):
        before, after = (sg[pt] - 1) % 12, (sg[pt] + 1) % 12
        for group, name in ((MALEFIC, "Papa kartari on "), (BENEFIC, "Shubha kartari on ")):
            lo = [n for n in group if n != pt and sg[n] == before]
            hi = [n for n in group if n != pt and sg[n] == after]
            if lo and hi:
                add(name + label, lo + hi, sg[pt], f"{', '.join(lo)} in {SIGNS[before]} and {', '.join(hi)} in {SIGNS[after]} "
                    f"around {label} in {SIGNS[sg[pt]]}")

    k = (sg["Jupiter"] - sg["Moon"]) % 12
    if k in (0, 3, 6, 9):
        add("Gajakesari yoga", ("Jupiter", "Moon"), sg["Moon"], f"Jupiter in {SIGNS[sg['Jupiter']]} is house {k + 1} from the Moon in {SIGNS[sg['Moon']]}")

    near = {(sg["Moon"] - 1) % 12, (sg["Moon"] + 1) % 12, sg["Moon"]}
    if not any(sg[n] in near for n in ("Mars", "Mercury", "Jupiter", "Venus", "Saturn")):
        add("Kemadruma yoga", ("Moon",), sg["Moon"], f"nothing but nodes or the Sun beside the Moon in {SIGNS[sg['Moon']]}")
    return out


def _at(jd: float) -> dict:
    return evaluate(T.sky(jd))


def _refine(jd_absent: float, jd_present: float, key: str) -> float:
    """Edge between a sample without the yoga and one with it, to about a minute."""
    a, b = jd_absent, jd_present
    for _ in range(9):
        m = (a + b) / 2
        if key in _at(m):
            b = m
        else:
            a = m
    return b


def scan(when: str, tz, days_back: float = 3, days_forward: float = 3) -> dict:
    now = T.to_jd(T.when_dt(when, tz))
    lo, hi = now - days_back - HORIZON_DAYS, now + days_forward + HORIZON_DAYS
    n = int((hi - lo) / STEP) + 1
    jds = [lo + i * STEP for i in range(n)]
    states = [_at(j) for j in jds]
    keys = {k: v for s in states for k, v in s.items()}
    iv: dict[str, list] = {}
    for k in keys:
        cur = None
        for i, s in enumerate(states):
            if k in s and cur is None:
                cur = i
            if (k not in s or i == n - 1) and cur is not None:
                last = i if k in s else i - 1
                iv.setdefault(k, []).append((cur, last))
                cur = None
    iso = lambda jd: T.iso(T.from_jd(jd, tz))  # noqa: E731
    items = []
    for k, spans in iv.items():
        for a, b in spans:
            start_open, end_open = a == 0, b == n - 1
            start = jds[a] if start_open else _refine(jds[a - 1], jds[a], k)
            end = jds[b] if end_open else _refine(jds[b + 1], jds[b], k)      # last moment is just before jds[b+1]
            if end < now - days_back or start > now + days_forward:
                continue
            items.append({**{x: keys[k][x] for x in ("yoga", "kind", "planets", "sign", "detail", "meaning")},
                          "from": ("before " + iso(jds[0]) if start_open else iso(start)),
                          "to": ("after " + iso(jds[-1]) if end_open else iso(end)),
                          "_s": start, "_e": end})
    for it in items:
        it["status"] = "active now" if it["_s"] <= now <= it["_e"] else ("ended" if it["_e"] < now else "starts soon")
        it["days"] = round(it["_e"] - it["_s"], 2) if not (it["from"].startswith("before") or it["to"].startswith("after")) else None
    order = {"active now": 0, "starts soon": 1, "ended": 2}
    items.sort(key=lambda x: (order[x["status"]], x["_s"]))
    by_day = []
    d0 = T.when_dt(when, tz)
    for dd in range(-int(days_back), int(days_forward) + 1):
        day = (d0 + timedelta(days=dd)).replace(hour=12, minute=0, second=0, microsecond=0)
        ev = _at(T.to_jd(day))
        by_day.append({"date": day.date().isoformat(), "at_noon": sorted({e["yoga"] for e in ev.values()})})
    for it in items:
        it.pop("_s"), it.pop("_e")
    return {"as_of": iso(now), "window": {"days_back": days_back, "days_forward": days_forward}, "formations": items, "by_day": by_day,
            "how_to_read": ("'active now' formations are in force at as_of; 'from' and 'to' are exact to about a minute (a bound written "
                            f"'before' or 'after' means it lasts longer than the {HORIZON_DAYS:.0f}-day search). Yogas here come from "
                            "positions in the sky alone, by sign. Which part of a person's life they touch depends on the house they "
                            "fall in from that person's lagna or Moon, which is a separate step."),
            "rules": sorted(TEXT)}
