"""dasha.py - Vimshottari engine: maha, antar, pratyantar with exact timestamps.

Method (stated in every result):
  * The running mahadasha at birth is ruled by the lord of the Moon's nakshatra
    (Ketu, Venus, Sun, Moon, Mars, Rahu, Jupiter, Saturn, Mercury repeating).
  * Birth balance = lord's years x (1 - fraction of the nakshatra already traversed by the Moon).
  * A sub-period of lord X inside a parent period lasts parent_length x years[X] / 120, and sub-periods
    run in dasha order starting from the parent's own lord.
  * One dasha year = `year_days` days (default Julian 365.25). Other conventions are selectable, never silent.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from vedic_mcp import core
from vedic_mcp import engine

ORDER = ["Ketu", "Venus", "Sun", "Moon", "Mars", "Rahu", "Jupiter", "Saturn", "Mercury"]
YEARS = {"Ketu": 7, "Venus": 20, "Sun": 6, "Moon": 10, "Mars": 7, "Rahu": 18, "Jupiter": 16,
         "Saturn": 19, "Mercury": 17}
NAK = 360 / 27
LEVELS = {"maha": 1, "antar": 2, "pratyantar": 3}
LEVEL_NAME = {1: "mahadasha", 2: "antardasha", 3: "pratyantar"}


def year_days(convention: str) -> float:
    if convention not in engine.DASHA_YEAR_CONVENTIONS:
        raise ValueError("year_convention must be one of: " + ", ".join(engine.DASHA_YEAR_CONVENTIONS))
    return engine.DASHA_YEAR_CONVENTIONS[convention]


def _children(lord: str, start: datetime, length: timedelta) -> list[tuple]:
    idx = ORDER.index(lord)
    out, t = [], start
    for i in range(9):
        child = ORDER[(idx + i) % 9]
        span = length * (YEARS[child] / 120)
        out.append((child, t, t + span))
        t += span
    return out


def birth_balance(moon_longitude: float) -> dict:
    nak = int(moon_longitude % 360 // NAK)
    elapsed = (moon_longitude % 360 - nak * NAK) / NAK
    lord = ORDER[nak % 9]
    left_years = YEARS[lord] * (1 - elapsed)
    return {"moon_longitude": round(moon_longitude % 360, 6), "nakshatra": core.NAKSHATRAS[nak],
            "nakshatra_lord": lord, "fraction_elapsed": round(elapsed, 6),
            "balance_years": round(left_years, 6),
            "balance_ymd": _ymd(left_years)}


def _ymd(years: float) -> str:
    y = int(years)
    months = (years - y) * 12
    m = int(months)
    d = round((months - m) * 30.4375)
    if d >= 31:
        m, d = m + 1, 0
    if m >= 12:
        y, m = y + 1, m - 12
    return f"{y}y {m}m {d}d"


def mahadashas(moon_longitude: float, birth: datetime, ydays: float, count: int = 10) -> list[tuple]:
    """Mahadashas from the one running at birth (its true, pre-birth start) onward."""
    nak = int(moon_longitude % 360 // NAK)
    elapsed = (moon_longitude % 360 - nak * NAK) / NAK
    lord0 = ORDER[nak % 9]
    t = birth - timedelta(days=YEARS[lord0] * elapsed * ydays)
    out = []
    for i in range(count):
        lord = ORDER[(nak % 9 + i) % 9]
        end = t + timedelta(days=YEARS[lord] * ydays)
        out.append((lord, t, end))
        t = end
    return out


def _fmt(period: tuple, tz) -> dict:
    lord, s, e = period
    s, e = s.astimezone(tz), e.astimezone(tz)
    return {"lord": lord, "start": s.isoformat(timespec="seconds"), "end": e.isoformat(timespec="seconds"),
            "start_date": s.strftime("%Y-%m-%d"), "end_date": e.strftime("%Y-%m-%d"),
            "length_days": round((e - s).total_seconds() / 86400, 3)}


def _find(periods: list[tuple], when: datetime):
    for p in periods:
        if p[1] <= when < p[2]:
            return p
    return None


def running(mds: list[tuple], when: datetime) -> list[tuple]:
    """[maha, antar, pratyantar] periods running at `when`; empty if outside the computed range."""
    md = _find(mds, when)
    if not md:
        return []
    ad = _find(_children(md[0], md[1], md[2] - md[1]), when)
    pd = _find(_children(ad[0], ad[1], ad[2] - ad[1]), when)
    return [md, ad, pd]


def _expand(mds: list[tuple], depth: int, lo: datetime, hi: datetime) -> list[dict]:
    """All periods down to `depth` that overlap [lo, hi], each with its path (e.g. Venus-Saturn-Mercury)."""
    rows = []
    def visit(path, period, level, tz):
        lord, s, e = period
        if e <= lo or s >= hi:
            return
        if level == depth:
            rows.append({**_fmt(period, tz), "level": LEVEL_NAME[level], "path": "-".join(path + [lord])})
            return
        for ch in _children(lord, s, e - s):
            visit(path + [lord], ch, level + 1, tz)
    for md in mds:
        visit([], md, 1, lo.tzinfo)
    return rows


def _parse_when(value: str | None, tz) -> datetime:
    if not value:
        return datetime.now(tz)
    if len(value) == 10:
        return datetime.fromisoformat(value).replace(tzinfo=tz)
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=tz)


def vimshottari(chart: dict, birth_iso: str, convention: str = engine.DEFAULT_DASHA_YEAR, depth: str = "antar",
                from_date: str = "", to_date: str = "", when_iso: str = "", transitions: int = 6) -> dict:
    ydays = year_days(convention)
    if depth not in LEVELS:
        raise ValueError("depth must be one of: maha, antar, pratyantar")
    birth = core._parse_dt(birth_iso)
    tz = datetime.fromisoformat(birth_iso.replace("Z", "+00:00")).tzinfo
    moon = chart["planets"]["Moon"]["longitude"]
    mds = mahadashas(moon, birth, ydays)
    when = _parse_when(when_iso, tz)
    cur = running(mds, when)
    out = {
        "system": "Vimshottari",
        "conventions": {
            "year": {"name": convention, "days": ydays},
            "moon": "sidereal Lahiri, mean-node chart (D1 Moon longitude)",
            "sub_period_rule": "sub-period = parent length x lord years / 120, starting from the parent lord",
            "dates_in_timezone": birth_iso[-6:] if birth_iso[-6:][0] in "+-" else "UTC",
            "date_labels": "calendar date of the exact instant in that timezone; a UTC-labelled export can read "
                           "one day earlier for periods that start before the offset's midnight",
        },
        "birth_balance": birth_balance(moon),
        "as_of": when.isoformat(timespec="seconds"),
        "mahadashas": [{**_fmt(p, tz), "age_at_start": round((p[1] - birth).total_seconds() / 86400 / ydays, 3)}
                       for p in mds],
    }
    if cur:
        out["running"] = {LEVEL_NAME[i + 1]: _fmt(p, tz) for i, p in enumerate(cur)}
        out["running"]["path"] = "-".join(p[0] for p in cur)
        out["running"]["elapsed_fraction"] = {LEVEL_NAME[i + 1]: round((when - p[1]) / (p[2] - p[1]), 4)
                                              for i, p in enumerate(cur)}
    else:
        out["running"] = None
        out["meta_warning"] = "the requested date is outside the computed 120-year range"
    # next transitions at each level
    nxt = {}
    for lvl, count in ((1, 3), (2, transitions), (3, max(transitions, 8))):
        rows = _expand(mds, lvl, when, when + timedelta(days=ydays * 130))
        rows = [r for r in rows if datetime.fromisoformat(r["start"]) > when][:count]
        nxt[LEVEL_NAME[lvl]] = [{"starts": r["start"], "path": r["path"]} for r in rows]
    out["upcoming_transitions"] = nxt
    # requested window, else the natural default for the depth
    if from_date or to_date:
        lo = _parse_when(from_date, tz) if from_date else birth
        hi = _parse_when(to_date, tz) if to_date else lo + timedelta(days=ydays * 5)
        if hi <= lo:
            raise ValueError("to_date must be after from_date")
        window = {"from": lo.isoformat(timespec="seconds"), "to": hi.isoformat(timespec="seconds")}
    elif cur:
        md_run, ad_run = cur[0], cur[1]
        lo, hi = (md_run[1], md_run[2]) if depth == "antar" else (ad_run[1], ad_run[2])
        window = {"from": lo.astimezone(tz).isoformat(timespec="seconds"),
                  "to": hi.astimezone(tz).isoformat(timespec="seconds"),
                  "note": "default window: the running mahadasha (antar) or antardasha (pratyantar)"}
    else:
        lo, hi, window = when, when, None
    if depth == "maha":
        out["periods"] = None
    else:
        rows = _expand(mds, LEVELS[depth], lo.astimezone(tz), hi.astimezone(tz)) if window else []
        if len(rows) > 400:
            out["meta_warning"] = f"window holds {len(rows)} periods; showing the first 400, narrow from_date/to_date"
            rows = rows[:400]
        out["periods"] = {"depth": depth, "window": window, "rows": rows}
    return out
