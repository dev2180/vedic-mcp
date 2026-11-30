"""api_tools.py - every MCP tool lives here; app.py just calls build().

Each tool imports its engine lazily and registers on its own, so a broken module disables
only its own tools. Add a tool = add a function + one line in TOOLS.
"""
import inspect
import json

import gradio as gr

import core

DEFAULTS = {"datetime_iso": "2004-03-22T20:50:00+05:30", "natal_datetime_iso": "2004-03-22T20:50:00+05:30",
            "latitude": 28.9845, "natal_latitude": 28.9845, "longitude": 77.7064, "natal_longitude": 77.7064}


def _j(result: dict) -> str:
    return json.dumps(result, ensure_ascii=False, indent=1)


def _run(fn, *args, **kwargs) -> str:
    return _j(core.envelope(fn)(*args, **kwargs))


# ------------------------------------------------------------- original tools
def health() -> str:
    """Report which parts of the server are working. Call this first if anything seems off."""
    return _j(core.health())


def planet_positions(datetime_iso: str, latitude: float, longitude: float) -> str:
    """Sidereal (Lahiri, mean node, whole-sign) positions for a moment and place.

    Args:
        datetime_iso: Moment with a UTC offset, e.g. "2004-03-22T20:50:00+05:30".
        latitude: Latitude in decimal degrees (north positive).
        longitude: Longitude in decimal degrees (east positive).
    """
    return _j(core.planet_positions(datetime_iso, latitude, longitude))


def transit_now(natal_datetime_iso: str, natal_latitude: float, natal_longitude: float,
                when_iso: str = "") -> str:
    """Current (or given) transiting planets placed in the natal houses.

    Args:
        natal_datetime_iso: Birth moment with a UTC offset, e.g. "2004-03-22T20:50:00+05:30".
        natal_latitude: Birth latitude in decimal degrees.
        natal_longitude: Birth longitude in decimal degrees.
        when_iso: Optional moment with UTC offset for the transits; empty means now.
    """
    return _j(core.transit_now(natal_datetime_iso, natal_latitude, natal_longitude, when_iso or None))


def chart_data(natal_datetime_iso: str, natal_latitude: float, natal_longitude: float,
               when_iso: str = "") -> str:
    """Full chart bundle: natal + transit placements, graha-drishti aspects (transit to natal and
    natal to natal), dignity, house lords/occupants, and the current Vimshottari dasha.

    Args:
        natal_datetime_iso: Birth moment with a UTC offset, e.g. "2004-03-22T20:50:00+05:30".
        natal_latitude: Birth latitude in decimal degrees.
        natal_longitude: Birth longitude in decimal degrees.
        when_iso: Optional transit date (YYYY-MM-DD) or moment with offset; empty means now.
    """
    def go():
        import chart
        return chart.build(natal_datetime_iso, natal_latitude, natal_longitude, when_iso)
    return _run(go)


# ------------------------------------------------------------ forecast tools
def moon_forecast(natal_datetime_iso: str, natal_latitude: float, natal_longitude: float,
                  start_date: str = "", days: int = 30) -> str:
    """Compute the Moon's future path from the ephemeris: every sign change, nakshatra change and
    tithi change (incl. new/full moon) with exact IST times, plus the house each sign falls in from
    the natal lagna and from the natal Moon. Use this instead of searching websites for Moon
    transits. Max 366 days per call; call again with a later start_date for more.

    Args:
        natal_datetime_iso: Birth moment with a UTC offset, e.g. "2004-03-22T20:50:00+05:30".
        natal_latitude: Birth latitude in decimal degrees.
        natal_longitude: Birth longitude in decimal degrees.
        start_date: First day, YYYY-MM-DD (IST). Empty means today.
        days: Length of the window in days (1-366).
    """
    def go():
        import forecast
        return forecast.moon_forecast(natal_datetime_iso, natal_latitude, natal_longitude, start_date, days)
    return _run(go)


def transit_events(natal_datetime_iso: str, natal_latitude: float, natal_longitude: float,
                   start_date: str = "", days: int = 365, planets: str = "") -> str:
    """Compute future sign changes (ingresses) and retrograde/direct stations of the planets with
    exact IST times and natal houses. Covers months to years (max 3660 days per call). Default
    planets: Sun, Mars, Mercury, Jupiter, Venus, Saturn, Rahu, Ketu (Moon: use moon_forecast).

    Args:
        natal_datetime_iso: Birth moment with a UTC offset, e.g. "2004-03-22T20:50:00+05:30".
        natal_latitude: Birth latitude in decimal degrees.
        natal_longitude: Birth longitude in decimal degrees.
        start_date: First day, YYYY-MM-DD (IST). Empty means today.
        days: Window length in days (1-3660).
        planets: Optional comma list, e.g. "Saturn,Jupiter,Rahu". Empty means all.
    """
    def go():
        import forecast
        return forecast.transit_events(natal_datetime_iso, natal_latitude, natal_longitude,
                                       start_date, days, planets)
    return _run(go)


def transit_series(natal_datetime_iso: str, natal_latitude: float, natal_longitude: float,
                   start_date: str = "", days: int = 90, step_days: int = 7) -> str:
    """Snapshot table of all nine grahas (sign, degree, natal house, retrograde; Moon with
    nakshatra) at regular dates in the future, e.g. weekly for 3 months or monthly for 5 years.
    Max 400 rows.

    Args:
        natal_datetime_iso: Birth moment with a UTC offset, e.g. "2004-03-22T20:50:00+05:30".
        natal_latitude: Birth latitude in decimal degrees.
        natal_longitude: Birth longitude in decimal degrees.
        start_date: First day, YYYY-MM-DD (IST). Empty means today.
        days: Window length in days.
        step_days: Days between rows (1 = daily, 30 = roughly monthly).
    """
    def go():
        import forecast
        return forecast.transit_series(natal_datetime_iso, natal_latitude, natal_longitude,
                                       start_date, days, step_days)
    return _run(go)


def dasha_timeline(natal_datetime_iso: str, start_date: str = "", years: float = 5) -> str:
    """Vimshottari mahadasha/antardasha periods (and pratyantar when years <= 1) that fall inside
    a future window, so dasha changes can be combined with transits.

    Args:
        natal_datetime_iso: Birth moment with a UTC offset, e.g. "2004-03-22T20:50:00+05:30".
        start_date: First day, YYYY-MM-DD (IST). Empty means today.
        years: Window length in years (up to 120).
    """
    def go():
        import forecast
        return forecast.dasha_timeline(natal_datetime_iso, start_date, years)
    return _run(go)


# ------------------------------------------------------- chart-specific tools
def outlook(natal_datetime_iso: str, natal_latitude: float, natal_longitude: float,
            start_date: str = "", months: int = 12) -> str:
    """START HERE for "what is coming up for me". One call returns, for this specific chart:
    natal yogas/combinations, upcoming mahadasha/antardasha periods annotated with the lords'
    natal houses, dignity and combos, Saturn/Jupiter/Rahu/Ketu house-stays (Sade Sati status,
    gochar from Moon), exact dates when slow planets and Mars conjoin natal planets or lagna, and
    the Moon's sign stays for the next 30 days. Computed locally; do not search the web.

    Args:
        natal_datetime_iso: Birth moment with a UTC offset, e.g. "2004-03-22T20:50:00+05:30".
        natal_latitude: Birth latitude in decimal degrees.
        natal_longitude: Birth longitude in decimal degrees.
        start_date: First day, YYYY-MM-DD (IST). Empty means today.
        months: Look-ahead in months (1-120). Use 12 for next year, 60 for five years.
    """
    def go():
        import combos
        return combos.outlook(natal_datetime_iso, natal_latitude, natal_longitude, start_date, months)
    return _run(go)


def natal_combos(natal_datetime_iso: str, natal_latitude: float, natal_longitude: float) -> str:
    """List the yogas/combinations present in the natal chart (Pancha Mahapurusha, Gajakesari,
    Budhaditya, Raja, Dhana, Viparita Raja, Neecha Bhanga, Parivartana, Sunapha/Anapha/Durudhara,
    Kemadruma, Kala Sarpa, stelliums), each with the planets, houses and the exact rule that
    produced it.

    Args:
        natal_datetime_iso: Birth moment with a UTC offset, e.g. "2004-03-22T20:50:00+05:30".
        natal_latitude: Birth latitude in decimal degrees.
        natal_longitude: Birth longitude in decimal degrees.
    """
    def go():
        import chart
        import combos
        return {"combos": combos.natal_combos(chart.build(natal_datetime_iso, natal_latitude, natal_longitude, ""))}
    return _run(go)


def dasha_outlook(natal_datetime_iso: str, natal_latitude: float, natal_longitude: float,
                  start_date: str = "", years: float = 10) -> str:
    """Upcoming Vimshottari mahadasha/antardasha periods, each lord annotated with its natal sign,
    house, dignity, houses ruled and the natal combos it takes part in, plus where the antardasha
    lord sits from the mahadasha lord.

    Args:
        natal_datetime_iso: Birth moment with a UTC offset, e.g. "2004-03-22T20:50:00+05:30".
        natal_latitude: Birth latitude in decimal degrees.
        natal_longitude: Birth longitude in decimal degrees.
        start_date: First day, YYYY-MM-DD (IST). Empty means today.
        years: Window length in years (default 10).
    """
    def go():
        import combos
        return combos.dasha_outlook(natal_datetime_iso, natal_latitude, natal_longitude, start_date, years)
    return _run(go)


def transit_triggers(natal_datetime_iso: str, natal_latitude: float, natal_longitude: float,
                     start_date: str = "", days: int = 365, planets: str = "") -> str:
    """Slow-planet transit effects on this chart: Saturn/Jupiter/Rahu/Ketu stays by sign with
    houses from lagna and Moon (Sade Sati phases, Ashtama Shani, classical gochar), and exact
    IST dates when Saturn, Jupiter, Rahu, Ketu or Mars conjoin each natal planet or the lagna.

    Args:
        natal_datetime_iso: Birth moment with a UTC offset, e.g. "2004-03-22T20:50:00+05:30".
        natal_latitude: Birth latitude in decimal degrees.
        natal_longitude: Birth longitude in decimal degrees.
        start_date: First day, YYYY-MM-DD (IST). Empty means today.
        days: Window length in days (1-3660).
        planets: Optional comma list of transiting planets; default Saturn,Jupiter,Rahu,Ketu,Mars.
    """
    def go():
        import combos
        return combos.transit_triggers(natal_datetime_iso, natal_latitude, natal_longitude,
                                       start_date, days, planets)
    return _run(go)

def apply_video(video_url: str, natal_datetime_iso: str, natal_latitude: float, natal_longitude: float,
                transcript_text: str = "", focus: str = "", part: int = 1) -> str:
    """Use when the user shares a YouTube link and wants its teachings applied to their chart.
    Fetches the video's captions (or uses transcript_text you pass) and returns them with
    [mm:ss] timestamps together with this chart's context (planets, houses, yogas, current dasha,
    slow transits) and steps for applying the video. If captions cannot be fetched from the server,
    status is degraded: get the transcript yourself (e.g. youtubetotranscript.com) or ask the user
    to paste it, then call again with transcript_text. Long transcripts come in parts.

    Args:
        video_url: YouTube link or 11-character video id.
        natal_datetime_iso: Birth moment with a UTC offset, e.g. "2004-03-22T20:50:00+05:30".
        natal_latitude: Birth latitude in decimal degrees.
        natal_longitude: Birth longitude in decimal degrees.
        transcript_text: Optional transcript you already have; skips the server-side fetch.
        focus: Optional topic to concentrate on, e.g. "career" or "Saturn".
        part: Transcript part to return (1 = first). Use the next value when told to continue.
    """
    def go():
        import video
        return video.apply_video(video_url, natal_datetime_iso, natal_latitude, natal_longitude,
                                 transcript_text, focus, part)
    return _run(go)



TOOLS = [outlook, apply_video, health, planet_positions, transit_now, chart_data,
         natal_combos, dasha_outlook, transit_triggers,
         moon_forecast, transit_events, transit_series, dasha_timeline]


def _inputs(fn):
    comps = []
    for p in inspect.signature(fn).parameters.values():
        default = DEFAULTS.get(p.name, None if p.default is inspect.Parameter.empty else p.default)
        if p.annotation is int:
            comps.append(gr.Number(label=p.name, value=default, precision=0))
        elif p.annotation is float and p.name in DEFAULTS:
            comps.append(gr.Number(label=p.name, value=default))
        elif p.annotation is float:
            comps.append(gr.Number(label=p.name, value=default))
        else:
            comps.append(gr.Textbox(label=p.name, value=default or ""))
    return comps


def build():
    """Create one gr.Interface per tool inside the current Blocks context."""
    for fn in TOOLS:
        try:
            gr.Interface(fn, _inputs(fn), gr.Code(language="json"), api_name=fn.__name__)
        except Exception as exc:  # noqa: BLE001 - one bad tool must not block the others
            gr.Markdown(f"**{fn.__name__}** unavailable: {exc}")
