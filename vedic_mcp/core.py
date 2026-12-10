"""Core logic for vedic-mcp (no web/MCP framework imports).

Design rules:
- Every tool returns {"status": "ok"|"degraded"|"failed", "data": ..., "error": ...}.
- Heavy libs are imported lazily inside tools, so a broken dependency disables
  one tool, never the whole server.
- Stateless: nothing is stored. Birth data is passed per call.
"""
from __future__ import annotations

import collections
import functools
import time
import traceback
from datetime import datetime, timezone

from vedic_mcp import __version__ as VERSION

SIGNS = ["Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo", "Libra",
         "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces"]
NAKSHATRAS = [
    "Ashwini", "Bharani", "Krittika", "Rohini", "Mrigashira", "Ardra",
    "Punarvasu", "Pushya", "Ashlesha", "Magha", "Purva Phalguni",
    "Uttara Phalguni", "Hasta", "Chitra", "Swati", "Vishakha", "Anuradha",
    "Jyeshtha", "Mula", "Purva Ashadha", "Uttara Ashadha", "Shravana",
    "Dhanishta", "Shatabhisha", "Purva Bhadrapada", "Uttara Bhadrapada",
    "Revati",
]
PLANET_IDS = {  # name -> swisseph id (resolved lazily)
    "Sun": "SUN", "Moon": "MOON", "Mars": "MARS", "Mercury": "MERCURY",
    "Jupiter": "JUPITER", "Venus": "VENUS", "Saturn": "SATURN",
    "Rahu": "MEAN_NODE",
}


RECENT_ERRORS = collections.deque(maxlen=30)  # newest last; names and messages only, never arguments
STARTED = time.time()


def _note_failure(fn, exc) -> None:
    try:
        RECENT_ERRORS.append({"at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                              "tool": getattr(fn, "__qualname__", "?").split(".")[0],
                              "error": f"{type(exc).__name__}: {exc}"[:300]})
    except Exception:  # noqa: BLE001 - recording must never break a tool
        pass


def envelope(fn):
    """Wrap a tool so any failure becomes a structured result, never a crash."""
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            data = fn(*args, **kwargs)
            status = "ok"
            if isinstance(data, dict) and data.pop("_degraded", False):
                status = "degraded"
            return {"status": status, "data": data, "error": None}
        except Exception as exc:  # noqa: BLE001 - deliberate catch-all
            _note_failure(fn, exc)
            traceback.print_exc(limit=3)  # the server log keeps the traceback; callers only get the message
            return {
                "status": "failed",
                "data": None,
                "error": f"{type(exc).__name__}: {exc}",
            }
    return wrapper


def _parse_dt(value: str) -> datetime:
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("datetime needs a UTC offset, e.g. 2000-01-01T06:30:00+05:30")
    return dt.astimezone(timezone.utc)


def _jd(dt_utc: datetime) -> float:
    import swisseph as swe
    hour = dt_utc.hour + dt_utc.minute / 60 + dt_utc.second / 3600
    return swe.julday(dt_utc.year, dt_utc.month, dt_utc.day, hour)


def _dms(deg_in_sign: float) -> str:
    d = int(deg_in_sign)
    m = int((deg_in_sign - d) * 60)
    s = int(round(((deg_in_sign - d) * 60 - m) * 60))
    if s == 60:
        m, s = m + 1, 0
    if m == 60:
        d, m = d + 1, 0
    return f"{d}°{m:02d}'{s:02d}\""


def _place(lon: float, speed: float | None = None) -> dict:
    lon %= 360
    sign = int(lon // 30)
    deg = lon - sign * 30
    nak_span = 360 / 27
    nak = int(lon // nak_span)
    pada = int((lon % nak_span) // (nak_span / 4)) + 1
    out = {
        "longitude": round(lon, 4),
        "sign": SIGNS[sign],
        "sign_index": sign,
        "degree_in_sign": round(deg, 4),
        "dms": _dms(deg),
        "nakshatra": NAKSHATRAS[nak],
        "pada": pada,
    }
    if speed is not None:
        out["retrograde"] = speed < 0
    return out


def _planets(jd: float) -> dict:
    import swisseph as swe
    swe.set_sid_mode(swe.SIDM_LAHIRI)
    flags = swe.FLG_MOSEPH | swe.FLG_SIDEREAL | swe.FLG_SPEED
    result = {}
    for name, const in PLANET_IDS.items():
        pos, _ = swe.calc_ut(jd, getattr(swe, const), flags)
        speed = pos[3]
        if name == "Rahu":
            speed = -abs(speed)  # mean node is always retrograde
        result[name] = _place(pos[0], speed)
    ketu_lon = (result["Rahu"]["longitude"] + 180) % 360
    result["Ketu"] = _place(ketu_lon, -1.0)
    return result


def _lagna(jd: float, lat: float, lon: float) -> dict:
    import swisseph as swe
    swe.set_sid_mode(swe.SIDM_LAHIRI)
    _, ascmc = swe.houses_ex(jd, lat, lon, b"W", swe.FLG_SIDEREAL)
    return _place(ascmc[0])


def _with_houses(planets: dict, lagna_sign: int) -> None:
    for p in planets.values():
        p["house"] = (p["sign_index"] - lagna_sign) % 12 + 1


@envelope
def health() -> dict:
    """Report which parts of the server are working. Call this first if anything seems off."""
    checks = {}
    try:
        import swisseph as swe
        jd = swe.julday(2000, 1, 1, 12.0)
        swe.calc_ut(jd, swe.SUN, swe.FLG_MOSEPH)
        checks["swisseph"] = {"ok": True, "version": swe.version}
    except Exception as exc:  # noqa: BLE001
        checks["swisseph"] = {"ok": False, "error": str(exc)}
    import os
    checks["storage"] = {"ok": bool(os.environ.get("SUPABASE_URL") and os.environ.get("SUPABASE_SERVICE_KEY")),
                         "note": "needed for sign-in, saved profile, issue log"}
    checks["sign_in"] = {"ok": bool(os.environ.get("ORCID_CLIENT_SECRET")), "note": "ORCID_CLIENT_SECRET"}
    checks["video_transcripts"] = {"ok": True, "supadata_key_set": bool(os.environ.get("SUPADATA_API_KEY")),
                                   "note": "without the key, server-side YouTube fetch usually fails; pass transcript_text instead"}
    degraded = not all(checks[k]["ok"] for k in ("swisseph",))
    errs = list(RECENT_ERRORS)
    extra = {"uptime_s": int(time.time() - STARTED), "recent_error_count": len(errs), "recent_errors": errs[-5:]}
    return {"version": VERSION, "checks": checks, **extra, "_degraded": degraded}


@envelope
def planet_positions(datetime_iso: str, latitude: float, longitude: float) -> dict:
    """Sidereal (Lahiri, mean node, whole-sign) positions for a moment and place.

    datetime_iso must include a UTC offset, e.g. "2000-01-01T06:30:00+05:30".
    Returns lagna, nine grahas (sign, degree, nakshatra, pada, retrograde, house).
    """
    dt = _parse_dt(datetime_iso)
    jd = _jd(dt)
    planets = _planets(jd)
    lagna = _lagna(jd, latitude, longitude)
    _with_houses(planets, lagna["sign_index"])
    return {
        "settings": {"ayanamsa": "Lahiri", "nodes": "mean", "houses": "whole-sign",
                     "ephemeris": "Moshier (built-in)"},
        "julian_day_ut": round(jd, 6),
        "lagna": lagna,
        "planets": planets,
    }


@envelope
def transit_now(natal_datetime_iso: str, natal_latitude: float, natal_longitude: float,
                when_iso: str | None = None) -> dict:
    """Current (or given) transiting planets placed in the natal houses.

    Works with natal birth data passed in; if the natal lagna cannot be computed
    the transits are still returned, without house numbers (degraded).
    """
    when = _parse_dt(when_iso) if when_iso else datetime.now(timezone.utc)
    transit = _planets(_jd(when))
    degraded = False
    natal_lagna = None
    try:
        natal_lagna = _lagna(_jd(_parse_dt(natal_datetime_iso)), natal_latitude, natal_longitude)
        _with_houses(transit, natal_lagna["sign_index"])
    except Exception:  # noqa: BLE001
        degraded = True
    return {
        "as_of_utc": when.isoformat(),
        "natal_lagna": natal_lagna,
        "transits": transit,
        "_degraded": degraded,
    }
