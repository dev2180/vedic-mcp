"""api_tools.py - every MCP tool lives here; app.py just calls build().

Each tool imports its engine lazily and registers on its own, so a broken module disables
only its own tools. Add a tool = add a function + one line in TOOLS.
"""
import inspect
import json

import gradio as gr

from vedic_mcp import core

# Form/schema defaults. Birth details are deliberately NOT defaulted: a call that leaves them out must use the signed-in
# user's saved profile (or fail clearly), never someone's built-in chart.
DEFAULTS = {"activity": "general", "topic": "general", "tz_offset": "+05:30", "planet": "Saturn", "charts": "D1,D9,D10", "depth": "antar", "sections": "", "year_convention": "julian_365.25"}
EXAMPLE_BIRTH = "2000-01-01T06:30:00+05:30"  # made-up, for descriptions only


def _j(result: dict) -> str:
    """Compact JSON: indentation costs about a quarter of every response and carries no information for a model."""
    return json.dumps(result, ensure_ascii=False, separators=(",", ":"))


def _run(fn, *args, **kwargs) -> str:
    return _j(core.envelope(fn)(*args, **kwargs))


# ------------------------------------------------------------- original tools
def health() -> str:
    """Report which parts of the server are working. Call this first if anything seems off."""
    return _j(core.health())


def planet_positions(datetime_iso: str, latitude: float, longitude: float) -> str:
    """Sidereal (Lahiri, mean node, whole-sign) positions for a moment and place.

    Args:
        datetime_iso: Moment with a UTC offset, e.g. "2000-01-01T06:30:00+05:30".
        latitude: Latitude in decimal degrees (north positive).
        longitude: Longitude in decimal degrees (east positive).
    """
    return _j(core.planet_positions(datetime_iso, latitude, longitude))


def transit_now(natal_datetime_iso: str = "", natal_latitude: float = 0.0, natal_longitude: float = 0.0,
                when_iso: str = "", charts: str = "D9,D10", planets: str = "", token: str = "",
                request: gr.Request = None) -> str:
    """Current (or any past/future) transits for all nine grahas: exact longitude, sign, nakshatra and pada,
    motion, house from natal Lagna and natal Moon, house in natal divisional charts, aspects to natal
    planets and natal houses, conjunctions, and the next sign ingress. Empty birth fields = saved profile.

    Args:
        natal_datetime_iso: Birth moment with UTC offset. Empty = saved profile.
        natal_latitude: Birth latitude, decimal degrees.
        natal_longitude: Birth longitude, decimal degrees.
        when_iso: Date YYYY-MM-DD or moment with offset; empty means now. Historical and future dates work.
        charts: Natal divisional charts to place the transits in, e.g. "D9,D10"; empty for none.
        planets: Optional comma list to limit the planets, e.g. "Saturn,Jupiter".
        token: Leave empty when signed in; otherwise your private token.
    """
    def go():
        from vedic_mcp import jyotisha
        return jyotisha.transit_now(natal_datetime_iso, natal_latitude, natal_longitude, when_iso, charts, planets, token, request)
    return _run(go)


def chart_data(natal_datetime_iso: str, natal_latitude: float, natal_longitude: float,
               when_iso: str = "") -> str:
    """Full chart bundle: natal + transit placements, graha-drishti aspects (transit to natal and
    natal to natal), dignity, house lords/occupants, and the current Vimshottari dasha.

    Args:
        natal_datetime_iso: Birth moment with UTC offset. Empty = saved profile.
        natal_latitude: Birth latitude, decimal degrees.
        natal_longitude: Birth longitude, decimal degrees.
        when_iso: Optional transit date (YYYY-MM-DD) or moment with offset; empty means now.
    """
    def go():
        from vedic_mcp import chart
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
        natal_datetime_iso: Birth moment with UTC offset. Empty = saved profile.
        natal_latitude: Birth latitude, decimal degrees.
        natal_longitude: Birth longitude, decimal degrees.
        start_date: First day, YYYY-MM-DD (IST). Empty means today.
        days: Length of the window in days (1-366).
    """
    def go():
        from vedic_mcp import forecast
        return forecast.moon_forecast(natal_datetime_iso, natal_latitude, natal_longitude, start_date, days)
    return _run(go)


def transit_events(natal_datetime_iso: str, natal_latitude: float, natal_longitude: float,
                   start_date: str = "", days: int = 365, planets: str = "") -> str:
    """Compute future sign changes (ingresses) and retrograde/direct stations of the planets with
    exact IST times and natal houses. Covers months to years (max 3660 days per call). Default
    planets: Sun, Mars, Mercury, Jupiter, Venus, Saturn, Rahu, Ketu (Moon: use moon_forecast).

    Args:
        natal_datetime_iso: Birth moment with UTC offset. Empty = saved profile.
        natal_latitude: Birth latitude, decimal degrees.
        natal_longitude: Birth longitude, decimal degrees.
        start_date: First day, YYYY-MM-DD (IST). Empty means today.
        days: Window length in days (1-3660).
        planets: Optional comma list, e.g. "Saturn,Jupiter,Rahu". Empty means all.
    """
    def go():
        from vedic_mcp import forecast
        return forecast.transit_events(natal_datetime_iso, natal_latitude, natal_longitude,
                                       start_date, days, planets)
    return _run(go)


def transit_series(natal_datetime_iso: str, natal_latitude: float, natal_longitude: float,
                   start_date: str = "", days: int = 90, step_days: int = 7) -> str:
    """Snapshot table of all nine grahas (sign, degree, natal house, retrograde; Moon with
    nakshatra) at regular dates in the future, e.g. weekly for 3 months or monthly for 5 years.
    Max 400 rows.

    Args:
        natal_datetime_iso: Birth moment with UTC offset. Empty = saved profile.
        natal_latitude: Birth latitude, decimal degrees.
        natal_longitude: Birth longitude, decimal degrees.
        start_date: First day, YYYY-MM-DD (IST). Empty means today.
        days: Window length in days.
        step_days: Days between rows (1 = daily, 30 = roughly monthly).
    """
    def go():
        from vedic_mcp import forecast
        return forecast.transit_series(natal_datetime_iso, natal_latitude, natal_longitude,
                                       start_date, days, step_days)
    return _run(go)


def dasha_timeline(natal_datetime_iso: str, start_date: str = "", years: float = 5) -> str:
    """Vimshottari mahadasha/antardasha periods (and pratyantar when years <= 1) that fall inside
    a future window, so dasha changes can be combined with transits.

    Args:
        natal_datetime_iso: Birth moment with UTC offset. Empty = saved profile.
        start_date: First day, YYYY-MM-DD (IST). Empty means today.
        years: Window length in years (up to 120).
    """
    def go():
        from vedic_mcp import forecast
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
        natal_datetime_iso: Birth moment with UTC offset. Empty = saved profile.
        natal_latitude: Birth latitude, decimal degrees.
        natal_longitude: Birth longitude, decimal degrees.
        start_date: First day, YYYY-MM-DD (IST). Empty means today.
        months: Look-ahead in months (1-120). Use 12 for next year, 60 for five years.
    """
    def go():
        from vedic_mcp import combos
        return combos.outlook(natal_datetime_iso, natal_latitude, natal_longitude, start_date, months)
    return _run(go)


def natal_combos(natal_datetime_iso: str, natal_latitude: float, natal_longitude: float) -> str:
    """List the yogas/combinations present in the natal chart (Pancha Mahapurusha, Gajakesari,
    Budhaditya, Raja, Dhana, Viparita Raja, Neecha Bhanga, Parivartana, Sunapha/Anapha/Durudhara,
    Kemadruma, Kala Sarpa, stelliums), each with the planets, houses and the exact rule that
    produced it.

    Args:
        natal_datetime_iso: Birth moment with UTC offset. Empty = saved profile.
        natal_latitude: Birth latitude, decimal degrees.
        natal_longitude: Birth longitude, decimal degrees.
    """
    def go():
        from vedic_mcp import chart
        from vedic_mcp import combos
        return {"combos": combos.natal_combos(chart.build(natal_datetime_iso, natal_latitude, natal_longitude, ""))}
    return _run(go)


def dasha_outlook(natal_datetime_iso: str, natal_latitude: float, natal_longitude: float,
                  start_date: str = "", years: float = 10) -> str:
    """Upcoming Vimshottari mahadasha/antardasha periods, each lord annotated with its natal sign,
    house, dignity, houses ruled and the natal combos it takes part in, plus where the antardasha
    lord sits from the mahadasha lord.

    Args:
        natal_datetime_iso: Birth moment with UTC offset. Empty = saved profile.
        natal_latitude: Birth latitude, decimal degrees.
        natal_longitude: Birth longitude, decimal degrees.
        start_date: First day, YYYY-MM-DD (IST). Empty means today.
        years: Window length in years (default 10).
    """
    def go():
        from vedic_mcp import combos
        return combos.dasha_outlook(natal_datetime_iso, natal_latitude, natal_longitude, start_date, years)
    return _run(go)


def transit_triggers(natal_datetime_iso: str, natal_latitude: float, natal_longitude: float,
                     start_date: str = "", days: int = 365, planets: str = "") -> str:
    """Slow-planet transit effects on this chart: Saturn/Jupiter/Rahu/Ketu stays by sign with
    houses from lagna and Moon (Sade Sati phases, Ashtama Shani, classical gochar), and exact
    IST dates when Saturn, Jupiter, Rahu, Ketu or Mars conjoin each natal planet or the lagna.

    Args:
        natal_datetime_iso: Birth moment with UTC offset. Empty = saved profile.
        natal_latitude: Birth latitude, decimal degrees.
        natal_longitude: Birth longitude, decimal degrees.
        start_date: First day, YYYY-MM-DD (IST). Empty means today.
        days: Window length in days (1-3660).
        planets: Optional comma list of transiting planets; default Saturn,Jupiter,Rahu,Ketu,Mars.
    """
    def go():
        from vedic_mcp import combos
        return combos.transit_triggers(natal_datetime_iso, natal_latitude, natal_longitude,
                                       start_date, days, planets)
    return _run(go)

def apply_video(video_url: str, natal_datetime_iso: str, natal_latitude: float, natal_longitude: float,
                transcript_text: str = "", focus: str = "", part: int = 1, mode: str = "auto", query: str = "",
                section: str = "", from_time: str = "", to_time: str = "", description: str = "") -> str:
    """Use when the user shares a YouTube link and wants its teachings applied to their chart.
    Fetches the video's captions (or uses transcript_text you pass) and returns them with
    [mm:ss] timestamps together with this chart's context (planets, houses, yogas, current dasha,
    slow transits) and steps for applying the video. If captions cannot be fetched from the server,
    status is degraded: get the transcript yourself or ask the user to paste it, then call again with
    transcript_text (plus description so chapters are found). LONG VIDEOS (hours): the default returns a MAP
    (chapters, sub-sections, estimated times) and the section that matches this chart; then use mode=section
    ('4/Libra', '4/overview'), mode=search (query) or mode=range (from_time/to_time) to read only what is needed.

    Args:
        video_url: YouTube link or 11-character video id.
        natal_datetime_iso: Birth moment with UTC offset. Empty = saved profile.
        natal_latitude: Birth latitude, decimal degrees.
        natal_longitude: Birth longitude, decimal degrees.
        transcript_text: Optional transcript you already have; skips the server-side fetch.
        focus: Optional topic to concentrate on, e.g. "career" or "Saturn".
        part: Part number to return (1 = first). Use the next value when told to continue.
        mode: auto (default), map, read, section, search or range.
        query: Search words for mode=search.
        section: For mode=section: chapter number, '<chapter>/<sign or overview>', or a sign name.
        from_time: Start for mode=range as h:mm:ss.
        to_time: End for mode=range as h:mm:ss.
        description: The video description (with chapter lines like '0:25:45 Title') when you pass transcript_text.
    """
    def go():
        from vedic_mcp import video
        return video.apply_video(video_url, natal_datetime_iso, natal_latitude, natal_longitude,
                                 transcript_text, focus, part, 12000, mode, query, section, from_time, to_time, description)
    return _run(go)



# ------------------------------------------------------------- account tools

def save_profile(natal_datetime_iso: str, natal_latitude: float, natal_longitude: float,
                 label: str = "", place: str = "", token: str = "", request: gr.Request = None) -> str:
    """Save the user's birth details to their account so later calls need nothing else. Works for a
    signed-in connector, or with the private token from the Account tab.

    Args:
        natal_datetime_iso: Birth moment with UTC offset. Empty = saved profile.
        natal_latitude: Birth latitude, decimal degrees.
        natal_longitude: Birth longitude, decimal degrees.
        label: Optional short name for this profile.
        place: Optional birth place text.
        token: Leave empty when signed in; otherwise your private token.
    """
    def go():
        from vedic_mcp import account
        return account.save_profile(natal_datetime_iso, natal_latitude, natal_longitude, label, place,
                                    token=token, request=request)
    return _run(go)


def my_profile(token: str = "", request: gr.Request = None) -> str:
    """Show the saved birth details and how far the saved update feed has been computed.

    Args:
        token: Leave empty when signed in; otherwise your private token.
    """
    def go():
        from vedic_mcp import account
        return account.my_profile(token, request=request)
    return _run(go)


def my_updates(token: str = "", horizon_days: int = 30, include_stored: bool = False, reset: bool = False,
               request: gr.Request = None) -> str:
    """Moon and planet events (sign changes, nakshatra and tithi changes, stations) for the saved
    profile, returning ONLY what is new since the last call, so repeat calls are small. Computed
    locally from the ephemeris; do not search the web for transits. Use include_stored to also get
    the still-upcoming events returned earlier.

    Args:
        token: Leave empty when signed in; otherwise your private token.
        horizon_days: How far ahead to cover, 1-90 days.
        include_stored: Also return earlier-saved events that have not happened yet.
        reset: Forget the saved progress and recompute the whole horizon.
    """
    def go():
        from vedic_mcp import account
        return account.my_updates(token, horizon_days, include_stored, reset, request=request)
    return _run(go)


def forget_me(token: str = "", confirm: str = "", request: gr.Request = None) -> str:
    """Erase the saved profile, caches and sign-in for this account. Pass confirm="DELETE" to proceed.

    Args:
        token: Leave empty when signed in; otherwise your private token.
        confirm: Must be exactly DELETE.
    """
    def go():
        from vedic_mcp import account
        return account.forget_me(token, confirm, request=request)
    return _run(go)


# --------------------------------------------------- jyotisha engine tools (v1)
def jyotisha_snapshot(natal_datetime_iso: str = "", natal_latitude: float = 0.0, natal_longitude: float = 0.0,
                      sections: str = "", when_iso: str = "", charts: str = "D9,D10",
                      year_convention: str = "julian_365.25", token: str = "", request: gr.Request = None) -> str:
    """One call, only the sections you ask for, versioned JSON. Sections: natal, positions, aspects, dignity,
    retro_combust, houses, divisional, dasha, transits, upcoming (next 12 months of ingresses, stations,
    eclipses, dasha changes), panchanga, ambiguity. Default: natal, dasha, transits, ambiguity. "all" returns
    everything. Natal work is cached, so repeat calls are cheap.

    Args:
        natal_datetime_iso: Birth moment with UTC offset. Empty = saved profile.
        natal_latitude: Birth latitude, decimal degrees.
        natal_longitude: Birth longitude, decimal degrees.
        sections: Comma list of sections, "all", or empty for the default set.
        when_iso: "As of" date or moment for dasha, transits, upcoming and panchanga; empty means now.
        charts: Divisional charts for the divisional section and transit houses, e.g. "D9,D10,D60".
        year_convention: Dasha year convention (julian_365.25 default).
        token: Leave empty when signed in; otherwise your private token.
    """
    def go():
        from vedic_mcp import jyotisha
        return jyotisha.jyotisha_snapshot(natal_datetime_iso, natal_latitude, natal_longitude, sections, when_iso,
                                          charts, year_convention, token, request)
    return _run(go)


def jyotisha_context(natal_datetime_iso: str = "", natal_latitude: float = 0.0, natal_longitude: float = 0.0,
                     when_iso: str = "", year_convention: str = "julian_365.25", token: str = "",
                     request: gr.Request = None) -> str:
    """Start here. A compact (about 2 KB) context for an AI: conventions, Lagna, nine planets, D9 and D10
    signs, running dasha with end dates and the next changes, slow-planet transits with houses from Lagna and
    Moon, Sade Sati status, and the high-severity ambiguities. Facts only; follow with other tools for detail.

    Args:
        natal_datetime_iso: Birth moment with UTC offset. Empty = saved profile.
        natal_latitude: Birth latitude, decimal degrees.
        natal_longitude: Birth longitude, decimal degrees.
        when_iso: "As of" date or moment; empty means now.
        year_convention: Dasha year convention (julian_365.25 default).
        token: Leave empty when signed in; otherwise your private token.
    """
    def go():
        from vedic_mcp import jyotisha
        return jyotisha.jyotisha_context(natal_datetime_iso, natal_latitude, natal_longitude, when_iso, year_convention, token, request)
    return _run(go)


def transit_animation_data(natal_datetime_iso: str = "", natal_latitude: float = 0.0, natal_longitude: float = 0.0,
                           start_date: str = "", end_date: str = "", planets: str = "", charts: str = "D1,D9,D10",
                           frames: int = 60, token: str = "", request: gr.Request = None) -> str:
    """Raw animation material so you can build the transit animation yourself: evenly spaced frames with
    every transiting planet's longitude and retrograde flag, the natal and transit sign of each planet in each
    requested divisional chart, ingress/station/conjunction events, the North Indian chart geometry (house
    polygons and label points) and a short render guide. Facts only; draw them in whatever way the client
    supports.

    Args:
        natal_datetime_iso: Birth moment with UTC offset. Empty = saved profile.
        natal_latitude: Birth latitude, decimal degrees.
        natal_longitude: Birth longitude, decimal degrees.
        start_date: Window start, YYYY-MM-DD; empty means now.
        end_date: Window end; empty means 120 days after the start. Up to 3660 days (90 with the Moon).
        planets: Comma list, e.g. "Saturn,Jupiter". Empty = Sun, Mars, Mercury, Jupiter, Venus, Saturn, Rahu, Ketu.
        charts: Divisional charts to include, e.g. "D1,D9,D10" (D1 is always added). More charts = more data.
        frames: Number of frames, 2 to 700. Default 60 (raise for smoother motion; output grows with it).
        token: Leave empty when signed in; otherwise your private token.
    """
    def go():
        from vedic_mcp import jyotisha
        return jyotisha.transit_animation_data(natal_datetime_iso, natal_latitude, natal_longitude, start_date, end_date,
                                               planets, charts, frames, token, request)
    return _run(go)


def transit_animation_html(natal_datetime_iso: str = "", natal_latitude: float = 0.0, natal_longitude: float = 0.0,
                           start_date: str = "", end_date: str = "", planets: str = "", charts: str = "D1,D9,D10",
                           frames: int = 60, chart: str = "D1", mode: str = "overlay", style: str = "north", layers: str = "",
                           token: str = "", request: gr.Request = None) -> str:
    """A complete, self-contained HTML page (no network needed) that animates the transits on a North Indian
    diamond chart: switchable divisional charts, natal / transit / overlay modes, play/pause, speed, scrubber,
    live house table and event pop-ups. Put the returned `html` verbatim into an artifact, canvas or HTML
    widget so the user watches it play in the chat. Use this whenever transits are discussed and the client
    can show HTML; otherwise use transit_animation (link).

    Args:
        natal_datetime_iso: Birth moment with UTC offset. Empty = saved profile.
        natal_latitude: Birth latitude, decimal degrees.
        natal_longitude: Birth longitude, decimal degrees.
        start_date: Window start, YYYY-MM-DD; empty means now.
        end_date: Window end; empty means 120 days after the start. Up to 3660 days (90 with the Moon).
        planets: Comma list, e.g. "Saturn,Jupiter". Empty = Sun, Mars, Mercury, Jupiter, Venus, Saturn, Rahu, Ketu.
        charts: Divisional charts the page can switch between, e.g. "D1,D9,D10". Fewer = smaller page.
        frames: Number of frames, 2 to 700. Default 60 keeps the page small.
        chart: Divisional chart shown first (must be one of `charts`).
        mode: "natal", "transit" or "overlay". Default overlay.
        style: Chart style to open with: north (diamond, default), south (grid) or wheel. The user can switch on the page.
        layers: Comma list to switch on at start: lines (aspect lines, both sets), lines_transit, lines_natal, nakshatra, degrees. Default none.
        token: Leave empty when signed in; otherwise your private token.
    """
    def go():
        from vedic_mcp import jyotisha
        return jyotisha.transit_animation_html(natal_datetime_iso, natal_latitude, natal_longitude, start_date, end_date,
                                               planets, charts, frames, chart, mode, token, request, style, layers)
    return _run(go)


def transit_animation(natal_datetime_iso: str = "", natal_latitude: float = 0.0, natal_longitude: float = 0.0,
                      start_date: str = "", end_date: str = "", planets: str = "", chart: str = "D1",
                      mode: str = "overlay", style: str = "north", layers: str = "", token: str = "",
                      request: gr.Request = None) -> str:
    """Returns a link to a live North Indian chart animation of transits over a window: switchable divisional charts,
    natal planets with moving transit planets overlaid, retrograde marks, a live house table, event pop-ups, play/pause,
    speed and scrubber. Share the link whenever transits are discussed; every transit tool also returns one in its
    `animation` field.

    Args:
        natal_datetime_iso: Birth moment with UTC offset. Empty = saved profile.
        natal_latitude: Birth latitude, decimal degrees.
        natal_longitude: Birth longitude, decimal degrees.
        start_date: Window start, YYYY-MM-DD; empty means now.
        end_date: Window end; empty means 120 days after the start. Up to 3660 days (90 with the Moon).
        planets: Comma list, e.g. "Saturn,Jupiter,Rahu". Empty = Sun, Mars, Mercury, Jupiter, Venus, Saturn, Rahu, Ketu.
        chart: Divisional chart to open first, e.g. "D1", "D9", "D10" (the user can switch on the page).
        mode: "natal", "transit" or "overlay" (natal planets plus transits). Default overlay.
        style: north (diamond, default), south (grid) or wheel; switchable on the page.
        layers: Comma list to switch on at start: lines, lines_transit, lines_natal, nakshatra, degrees. Default none.
        token: Leave empty when signed in; otherwise your private token.
    """
    def go():
        from vedic_mcp import jyotisha
        return jyotisha.transit_animation(natal_datetime_iso, natal_latitude, natal_longitude, start_date, end_date, planets, chart, mode, token, request, style, layers)
    return _run(go)


def ambiguity_report(natal_datetime_iso: str = "", natal_latitude: float = 0.0, natal_longitude: float = 0.0,
                     year_convention: str = "julian_365.25", token: str = "", request: gr.Request = None) -> str:
    """Where this chart's results are uncertain or convention-dependent, measured by recomputing: how many
    minutes of birth-time error flip the Lagna in D1/D9/D10/D60, dasha-date shift per minute, planets that
    change sign under other ayanamshas, mean vs true node, house-system and dasha-year differences, and
    borderline varga or combustion cases. Each item says what the AI should do. Read this before stating
    Lagna-, varga- or dasha-date-specific claims with confidence.

    Args:
        natal_datetime_iso: Birth moment with UTC offset. Empty = saved profile.
        natal_latitude: Birth latitude, decimal degrees.
        natal_longitude: Birth longitude, decimal degrees.
        year_convention: Dasha year convention used for the dasha comparison (julian_365.25 default).
        token: Leave empty when signed in; otherwise your private token.
    """
    def go():
        from vedic_mcp import jyotisha
        return jyotisha.ambiguity_report(natal_datetime_iso, natal_latitude, natal_longitude, year_convention, token, request)
    return _run(go)


def vimshottari_dasha(natal_datetime_iso: str = "", natal_latitude: float = 0.0, natal_longitude: float = 0.0,
                      depth: str = "antar", from_date: str = "", to_date: str = "", when_iso: str = "",
                      year_convention: str = "julian_365.25", token: str = "", request: gr.Request = None) -> str:
    """Vimshottari dasha engine: mahadasha, antardasha and pratyantar with exact start/end instants, birth
    balance, the running period, upcoming transitions, and any historical or future window. The year-length
    convention is reported and selectable (julian_365.25, savana_360, sidereal_365.25636, gregorian_365.2425).

    Args:
        natal_datetime_iso: Birth moment with UTC offset. Empty = saved profile.
        natal_latitude: Birth latitude, decimal degrees.
        natal_longitude: Birth longitude, decimal degrees.
        depth: "maha", "antar" or "pratyantar": how deep to list periods. Default antar.
        from_date: Start of the window to list (YYYY-MM-DD or with offset). Empty = the running period's span.
        to_date: End of the window. Empty = five years after from_date when from_date is given.
        when_iso: "As of" date for the running period; empty means now. Any date within 120 years of birth.
        year_convention: Dasha year length convention, see above. Default julian_365.25.
        token: Leave empty when signed in; otherwise your private token.
    """
    def go():
        from vedic_mcp import jyotisha
        return jyotisha.vimshottari_dasha(natal_datetime_iso, natal_latitude, natal_longitude, depth, from_date,
                                          to_date, when_iso, year_convention, token, request)
    return _run(go)


def transit_timeline(natal_datetime_iso: str = "", natal_latitude: float = 0.0, natal_longitude: float = 0.0,
                     start_date: str = "", end_date: str = "", planets: str = "", include_moon: bool = False,
                     token: str = "", request: gr.Request = None) -> str:
    """Chronological transit events between two dates: sign ingresses, retrograde/direct stations and
    planet-planet conjunctions, each with the natal house from Lagna and from the Moon. Up to 3660 days.

    Args:
        natal_datetime_iso: Birth moment with UTC offset. Empty = saved profile.
        natal_latitude: Birth latitude, decimal degrees.
        natal_longitude: Birth longitude, decimal degrees.
        start_date: Window start, YYYY-MM-DD or with offset; empty means now.
        end_date: Window end; empty means one year after the start.
        planets: Optional comma list, e.g. "Saturn,Jupiter,Rahu". Default: all but the Moon.
        include_moon: Also list Moon sign changes (many events; narrow the window).
        token: Leave empty when signed in; otherwise your private token.
    """
    def go():
        from vedic_mcp import jyotisha
        return jyotisha.transit_timeline(natal_datetime_iso, natal_latitude, natal_longitude, start_date, end_date,
                                         planets, include_moon, token, request)
    return _run(go)


def moon_transit(natal_datetime_iso: str = "", natal_latitude: float = 0.0, natal_longitude: float = 0.0,
                 start_date: str = "", days: int = 30, token: str = "", request: gr.Request = None) -> str:
    """The Moon's path from the ephemeris: every sign change, nakshatra change, tithi change, with houses
    from natal Lagna and natal Moon. Computed locally, do not search the web for it.

    Args:
        natal_datetime_iso: Birth moment with UTC offset. Empty = saved profile.
        natal_latitude: Birth latitude, decimal degrees.
        natal_longitude: Birth longitude, decimal degrees.
        start_date: First day YYYY-MM-DD (IST day); empty means today.
        days: How many days, 1 to 120.
        token: Leave empty when signed in; otherwise your private token.
    """
    def go():
        from vedic_mcp import jyotisha
        return jyotisha.moon_transit(natal_datetime_iso, natal_latitude, natal_longitude, start_date, days, token, request)
    return _run(go)


def transit_aspects(natal_datetime_iso: str = "", natal_latitude: float = 0.0, natal_longitude: float = 0.0,
                    when_iso: str = "", orb: float = 5.0, planets: str = "", token: str = "",
                    request: gr.Request = None) -> str:
    """Aspects from transiting grahas to natal grahas: whole-sign graha drishti and conjunctions, the exact
    angular separation, and which are within orb, sorted tightest first.

    Args:
        natal_datetime_iso: Birth moment with UTC offset. Empty = saved profile.
        natal_latitude: Birth latitude, decimal degrees.
        natal_longitude: Birth longitude, decimal degrees.
        when_iso: Date or moment for the transits; empty means now.
        orb: Orb in degrees for the within_orb flag. Default 5.
        planets: Optional comma list of transiting planets to include.
        token: Leave empty when signed in; otherwise your private token.
    """
    def go():
        from vedic_mcp import jyotisha
        return jyotisha.transit_aspects(natal_datetime_iso, natal_latitude, natal_longitude, when_iso, orb, planets, token, request)
    return _run(go)


def transit_dasha(natal_datetime_iso: str = "", natal_latitude: float = 0.0, natal_longitude: float = 0.0,
                  when_iso: str = "", year_convention: str = "julian_365.25", charts: str = "D9", token: str = "",
                  request: gr.Request = None) -> str:
    """Running mahadasha, antardasha and pratyantar lords, each with its natal placement (sign, house,
    dignity, houses ruled) and its transit placement, plus Jupiter, Saturn and the nodes by transit and
    the upcoming dasha changes. Structured facts for correlating dasha with transit.

    Args:
        natal_datetime_iso: Birth moment with UTC offset. Empty = saved profile.
        natal_latitude: Birth latitude, decimal degrees.
        natal_longitude: Birth longitude, decimal degrees.
        when_iso: Date or moment; empty means now.
        year_convention: Dasha year convention (julian_365.25 default).
        charts: Natal divisional charts to show transit houses in, e.g. "D9,D10".
        token: Leave empty when signed in; otherwise your private token.
    """
    def go():
        from vedic_mcp import jyotisha
        return jyotisha.transit_dasha(natal_datetime_iso, natal_latitude, natal_longitude, when_iso, year_convention, charts, token, request)
    return _run(go)


def saturn_cycles(natal_datetime_iso: str = "", natal_latitude: float = 0.0, natal_longitude: float = 0.0,
                  when_iso: str = "", years_back: float = 30.0, years_forward: float = 35.0, token: str = "",
                  request: gr.Request = None) -> str:
    """Saturn's path sign by sign with Sade Sati, Kantaka and Ashtama phases from the natal Moon, the
    running phase, and every crossing of natal Saturn (Saturn return).

    Args:
        natal_datetime_iso: Birth moment with UTC offset. Empty = saved profile.
        natal_latitude: Birth latitude, decimal degrees.
        natal_longitude: Birth longitude, decimal degrees.
        when_iso: Reference date; empty means now.
        years_back: Years before the reference date to include, 0 to 90.
        years_forward: Years after the reference date to include, 1 to 90.
        token: Leave empty when signed in; otherwise your private token.
    """
    def go():
        from vedic_mcp import jyotisha
        return jyotisha.saturn_cycles(natal_datetime_iso, natal_latitude, natal_longitude, when_iso, years_back, years_forward, token, request)
    return _run(go)


def eclipse_analysis(natal_datetime_iso: str = "", natal_latitude: float = 0.0, natal_longitude: float = 0.0,
                     start_date: str = "", years: float = 2.0, token: str = "", request: gr.Request = None) -> str:
    """Solar and lunar eclipses in a window: maximum time, type, sidereal eclipse point with nakshatra,
    the natal house from Lagna and Moon, and contacts with natal planets. Global eclipses; local
    visibility is not computed.

    Args:
        natal_datetime_iso: Birth moment with UTC offset. Empty = saved profile.
        natal_latitude: Birth latitude, decimal degrees.
        natal_longitude: Birth longitude, decimal degrees.
        start_date: Window start; empty means now.
        years: Length of the window in years, up to 20.
        token: Leave empty when signed in; otherwise your private token.
    """
    def go():
        from vedic_mcp import jyotisha
        return jyotisha.eclipse_analysis(natal_datetime_iso, natal_latitude, natal_longitude, start_date, years, token, request)
    return _run(go)


def divisional_charts(natal_datetime_iso: str = "", natal_latitude: float = 0.0, natal_longitude: float = 0.0,
                      charts: str = "D1,D9,D10", token: str = "", request: gr.Request = None) -> str:
    """Divisional (varga) charts D1 to D60 by Parashara rules: divisional lagna, every graha's sign,
    house, dignity and amsa, and a planet-by-planet comparison across charts. Leave birth fields
    empty to use your saved profile (signed-in connector). Conventions are returned, never silent.

    Args:
        natal_datetime_iso: Birth moment with UTC offset. Empty = saved profile.
        natal_latitude: Birth latitude, decimal degrees.
        natal_longitude: Birth longitude, decimal degrees.
        charts: Which charts: names like "D1,D9,D10", "priority" (16 main vargas) or "all". Default D1,D9,D10.
        token: Leave empty when signed in; otherwise your private token.
    """
    def go():
        from vedic_mcp import jyotisha
        return jyotisha.divisional_charts(natal_datetime_iso, natal_latitude, natal_longitude, charts, token, request)
    return _run(go)


def planet_across_charts(planet: str, natal_datetime_iso: str = "", natal_latitude: float = 0.0,
                         natal_longitude: float = 0.0, charts: str = "D1,D9,D10,D20,D60", token: str = "",
                         request: gr.Request = None) -> str:
    """One graha traced across several divisional charts in a single call (for example Saturn in D1,
    D9, D10): sign, house, dignity per chart, plus where it is strong, debilitated or vargottama.

    Args:
        planet: Sun, Moon, Mars, Mercury, Jupiter, Venus, Saturn, Rahu or Ketu.
        natal_datetime_iso: Birth moment with UTC offset. Empty = saved profile.
        natal_latitude: Birth latitude, decimal degrees.
        natal_longitude: Birth longitude, decimal degrees.
        charts: Charts to compare, e.g. "D1,D9,D10" or "priority" or "all".
        token: Leave empty when signed in; otherwise your private token.
    """
    def go():
        from vedic_mcp import jyotisha
        return jyotisha.planet_across_charts(planet, natal_datetime_iso, natal_latitude, natal_longitude,
                                             charts, token, request)
    return _run(go)


def shadbala(natal_datetime_iso: str = "", natal_latitude: float = 0.0, natal_longitude: float = 0.0,
 token: str = "", request: gr.Request = None) -> str:
    """Six-fold planetary strength (Shadbala, BPHS): sthana, dig, kala, cheshta, naisargika, drik bala in virupas/rupas, ratio to the required minimum, Ishta/Kashta phala, rank. Strength is calculation; what it means is for the AI to interpret. Formula choices are listed in conventions (other software differs).

    Args:
        natal_datetime_iso: Birth moment with UTC offset. Empty = saved profile.
        natal_latitude: Birth latitude, decimal degrees.
        natal_longitude: Birth longitude, decimal degrees.
        token: Leave empty when signed in; otherwise your private token.
    """
    def go():
        from vedic_mcp import jyotisha
        return jyotisha.shadbala(natal_datetime_iso, natal_latitude, natal_longitude, token, request)
    return _run(go)


def ashtakavarga(natal_datetime_iso: str = "", natal_latitude: float = 0.0, natal_longitude: float = 0.0,
 token: str = "", request: gr.Request = None) -> str:
    """Parashari Bhinnashtakavarga for the seven planets and Sarvashtakavarga by sign and house, with each planet's own bindus and strongest/weakest houses. Reductions (shodhana) are not computed.

    Args:
        natal_datetime_iso: Birth moment with UTC offset. Empty = saved profile.
        natal_latitude: Birth latitude, decimal degrees.
        natal_longitude: Birth longitude, decimal degrees.
        token: Leave empty when signed in; otherwise your private token.
    """
    def go():
        from vedic_mcp import jyotisha
        return jyotisha.ashtakavarga(natal_datetime_iso, natal_latitude, natal_longitude, token, request)
    return _run(go)


def yoga_analysis(natal_datetime_iso: str = "", natal_latitude: float = 0.0, natal_longitude: float = 0.0,
 token: str = "", request: gr.Request = None) -> str:
    """Classical yogas (Pancha Mahapurusha, Gaja Kesari, Budha-Aditya, Raja, Dhana, Viparita Raja, Neecha Bhanga, Parivartana, Moon yogas, Kala Sarpa...). Each entry shows the rule, whether it is formed, the exact evidence, weakening factors and D9 placement. Both formed and not-formed yogas are listed.

    Args:
        natal_datetime_iso: Birth moment with UTC offset. Empty = saved profile.
        natal_latitude: Birth latitude, decimal degrees.
        natal_longitude: Birth longitude, decimal degrees.
        token: Leave empty when signed in; otherwise your private token.
    """
    def go():
        from vedic_mcp import jyotisha
        return jyotisha.yoga_analysis(natal_datetime_iso, natal_latitude, natal_longitude, token, request)
    return _run(go)


def arudha_analysis(natal_datetime_iso: str = "", natal_latitude: float = 0.0, natal_longitude: float = 0.0,
 token: str = "", request: gr.Request = None) -> str:
    """Arudha padas A1-A12 (Arudha Lagna, Dara Pada A7, Upapada A12) with the derivation and the exception rule applied, occupants, and house from lagna and from AL.

    Args:
        natal_datetime_iso: Birth moment with UTC offset. Empty = saved profile.
        natal_latitude: Birth latitude, decimal degrees.
        natal_longitude: Birth longitude, decimal degrees.
        token: Leave empty when signed in; otherwise your private token.
    """
    def go():
        from vedic_mcp import jyotisha
        return jyotisha.arudha_analysis(natal_datetime_iso, natal_latitude, natal_longitude, token, request)
    return _run(go)


def nakshatra_analysis(natal_datetime_iso: str = "", natal_latitude: float = 0.0, natal_longitude: float = 0.0,
 token: str = "", request: gr.Request = None) -> str:
    """Nakshatra of the Lagna and every planet: pada, navamsa, lord and its placement, plus traditional deity, gana, yoni and symbol (labelled tradition).

    Args:
        natal_datetime_iso: Birth moment with UTC offset. Empty = saved profile.
        natal_latitude: Birth latitude, decimal degrees.
        natal_longitude: Birth longitude, decimal degrees.
        token: Leave empty when signed in; otherwise your private token.
    """
    def go():
        from vedic_mcp import jyotisha
        return jyotisha.nakshatra_analysis(natal_datetime_iso, natal_latitude, natal_longitude, token, request)
    return _run(go)


def spiritual_analysis(natal_datetime_iso: str = "", natal_latitude: float = 0.0, natal_longitude: float = 0.0,
 token: str = "", request: gr.Request = None) -> str:
    """Atmakaraka and chara karakas (7- and 8-karaka schemes), Karakamsha, and the 4th/5th/8th/9th/12th houses with lords and occupants, plus Jupiter, Ketu and Saturn. Data for interpretation only.

    Args:
        natal_datetime_iso: Birth moment with UTC offset. Empty = saved profile.
        natal_latitude: Birth latitude, decimal degrees.
        natal_longitude: Birth longitude, decimal degrees.
        token: Leave empty when signed in; otherwise your private token.
    """
    def go():
        from vedic_mcp import jyotisha
        return jyotisha.spiritual_analysis(natal_datetime_iso, natal_latitude, natal_longitude, token, request)
    return _run(go)


def upaya_analysis(natal_datetime_iso: str = "", natal_latitude: float = 0.0, natal_longitude: float = 0.0,
 token: str = "", request: gr.Request = None) -> str:
    """Traditional remedies (deity, mantra, day, gemstone, charity, fast) for planets that are debilitated, combust, in a dusthana, retrograde malefics, or the running dasha lords. Remedies are tradition, not calculation or prescription.

    Args:
        natal_datetime_iso: Birth moment with UTC offset. Empty = saved profile.
        natal_latitude: Birth latitude, decimal degrees.
        natal_longitude: Birth longitude, decimal degrees.
        token: Leave empty when signed in; otherwise your private token.
    """
    def go():
        from vedic_mcp import jyotisha
        return jyotisha.upaya_analysis(natal_datetime_iso, natal_latitude, natal_longitude, token, request)
    return _run(go)


def panchanga(when_iso: str = "", latitude: float = 28.6139, longitude: float = 77.2090, tz_offset: str = "+05:30",
              request: gr.Request = None) -> str:
    """Full panchanga for a place and moment: sunrise-based vara, sunrise/sunset, tithi, nakshatra, yoga, karana at sunrise and at the
    requested time with their end times, Rahu kaala, Yamaganda, Gulika, Abhijit muhurta. Empty when_iso = now.

    Args:
        when_iso: Moment with UTC offset (empty = now in tz_offset).
        latitude: Place latitude in decimal degrees (default New Delhi).
        longitude: Place longitude in decimal degrees (default New Delhi).
        tz_offset: UTC offset such as +05:30, used when when_iso is empty and for local times.
    """
    def go():
        from vedic_mcp import jyotisha
        return jyotisha.panchanga(when_iso, latitude, longitude, tz_offset, request)
    return _run(go)


def muhurta(activity: str = "general", start_date: str = "", days: int = 7, latitude: float = 28.6139,
            longitude: float = 77.2090, tz_offset: str = "+05:30", request: gr.Request = None) -> str:
    """Rank days for starting an activity (general, travel, business, marriage, study, housewarming) from classical rules:
    weekday, nakshatra, tithi, yoga, karana, with avoid periods and the Abhijit window. Every score line names the rule used.

    Args:
        activity: general, travel, business, marriage, study or housewarming.
        start_date: First day (YYYY-MM-DD or ISO with offset); empty = today.
        days: Number of days to scan (1-31).
        latitude: Place latitude in decimal degrees.
        longitude: Place longitude in decimal degrees.
        tz_offset: UTC offset such as +05:30.
    """
    def go():
        from vedic_mcp import jyotisha
        return jyotisha.muhurta(activity, start_date, days, latitude, longitude, tz_offset, request)
    return _run(go)


def prashna(question_iso: str = "", latitude: float = 28.6139, longitude: float = 77.2090, topic: str = "general",
            tz_offset: str = "+05:30", request: gr.Request = None) -> str:
    """Horary (Prashna) chart for the moment a question is asked: lagna, Moon, lagna lord, lord and occupants of the topic house and
    their link. Topics: career, money, marriage, health, education, children, travel, property, legal, general.

    Args:
        question_iso: Moment of the question with UTC offset (empty = now).
        latitude: Latitude where the question is asked.
        longitude: Longitude where the question is asked.
        topic: career, money, marriage, health, education, children, travel, property, legal or general.
        tz_offset: UTC offset such as +05:30 when question_iso is empty.
    """
    def go():
        from vedic_mcp import jyotisha
        return jyotisha.prashna(question_iso, latitude, longitude, topic, tz_offset, request)
    return _run(go)


def report_issue(summary: str, tool_name: str = "", severity: str = "bug", details: str = "", expected: str = "",
                 client: str = "", token: str = "", request: gr.Request = None) -> str:
    """File a complaint about this server so the owner can fix it. Call this when a Vedic MCP tool errors,
    returns something wrong or surprising, is confusing, or is missing something. Do not include birth
    details unless needed. The last server errors are attached automatically.

    Args:
        summary: One or two sentences: what went wrong.
        tool_name: Which tool it concerns, e.g. "shadbala".
        severity: bug, wrong_result, confusing, missing_feature, slow or other.
        details: What you passed in and what came back (trim long outputs).
        expected: What you expected instead.
        client: Which assistant is reporting, e.g. "ChatGPT" or "Claude".
        token: Leave empty when signed in; otherwise your private token.
    """
    def go():
        from vedic_mcp import debug
        return debug.report_issue(summary, tool_name, severity, details, expected, client, token, request)
    return _run(go)


def issue_log(limit: int = 20, status: str = "open", token: str = "", request: gr.Request = None) -> str:
    """Read back filed complaints, newest first (open, closed or all). You see your own reports; the owner
    (ADMIN_ORCID) sees everyone's.

    Args:
        limit: How many to return, 1-100.
        status: open, closed or all.
        token: Leave empty when signed in; otherwise your private token.
    """
    def go():
        from vedic_mcp import debug
        return debug.issue_log(limit, status, token, request)
    return _run(go)


def chart_layouts(style: str = "all") -> str:
    """Everything needed to draw a Vedic chart yourself, in any style: geometry for the North Indian diamond,
    South Indian grid and circular wheel (each cell as an SVG path with text and label anchor points), how signs and
    houses map onto cells, aspect (drishti) rules, nakshatra list and rule, planet colours. Plain data; no drawing.

    Args:
        style: all, north, south or wheel.
    """
    def go():
        from vedic_mcp import jyotisha
        return jyotisha.chart_layouts(style)
    return _run(go)


def render_chart(natal_datetime_iso: str = "", natal_latitude: float = 0.0, natal_longitude: float = 0.0,
                 style: str = "north", charts: str = "D1", reference: str = "lagna", when_iso: str = "",
                 layers: str = "natal,transit,retro", planets: str = "", token: str = "",
                 request: gr.Request = None) -> str:
    """Clean, readable charts as SVG plus the same placements as data. Any style (north diamond, south grid, wheel), any
    divisional chart (D1 ... D60, or "all"), lagna / Moon / Sun / any planet / any house / bhavat bhavam as the reference, natal and/or transit planets. Aspect lines are
    a layer that is OFF unless you ask for it. Show the `svg` directly (artifact or image), or draw your own from `placements`.

    Args:
        natal_datetime_iso: Birth moment with UTC offset. Empty = saved profile.
        natal_latitude: Birth latitude, decimal degrees.
        natal_longitude: Birth longitude, decimal degrees.
        style: north (diamond, default), south or wheel.
        charts: Divisional charts, e.g. "D1", "D1,D9,D10" or "all" (up to 19).
        reference: lagna (default), moon, sun, a planet (e.g. Jupiter), house:N (house N as house 1) or bhavat:N (Nth from the Nth).
        when_iso: Transit moment, date or full ISO; empty = now. Only used when the transit layer is on.
        layers: Comma list of natal, transit, retro, degrees, nakshatra, lines. Default "natal,transit,retro".
        planets: Limit to these planets, e.g. "Saturn,Jupiter"; this also limits the aspect lines. Empty = all nine.
        token: Leave empty when signed in; otherwise your private token.
    """
    def go():
        from vedic_mcp import jyotisha
        return jyotisha.render_chart(natal_datetime_iso, natal_latitude, natal_longitude, style, charts, reference,
                                     when_iso, layers, planets, token, request)
    return _run(go)


def render_chart_image(natal_datetime_iso: str = "", natal_latitude: float = 0.0, natal_longitude: float = 0.0,
                       chart: str = "D1", style: str = "north", reference: str = "lagna", when_iso: str = "",
                       layers: str = "natal,transit,retro", planets: str = "", width: int = 900, token: str = "",
                       request: gr.Request = None):
    """One chart as a PNG picture. ChatGPT cannot display images from tools; use show_chart there. Same logic-checked drawing as render_chart, but returned as an image, so
    nothing has to be converted. One chart per call (D1 ... D60); for several charts or the placement data use render_chart.

    Args:
        natal_datetime_iso: Birth moment with UTC offset. Empty = saved profile.
        natal_latitude: Birth latitude, decimal degrees.
        natal_longitude: Birth longitude, decimal degrees.
        chart: ONE divisional chart, e.g. "D1" (default), "D9" or "D10".
        style: north (diamond, default), south or wheel.
        reference: lagna (default), moon, sun, a planet (e.g. Jupiter), house:N (house N as house 1) or bhavat:N (Nth from the Nth).
        when_iso: Transit moment, date or full ISO; empty = now. Only used when the transit layer is on.
        layers: Comma list of natal, transit, retro, degrees, nakshatra, lines. Default "natal,transit,retro".
        planets: Limit to these planets, e.g. "Saturn,Jupiter". Empty = all nine.
        width: Picture width in pixels, 400 to 1600 (default 900).
        token: Leave empty when signed in; otherwise your private token.
    """
    def go():
        from vedic_mcp import jyotisha, pngkit
        one = (chart or "D1").replace(" ", "")
        if not one or "," in one or one.lower() == "all":
            raise ValueError('chart must be ONE chart such as "D9"; use render_chart for several charts')
        r = jyotisha.render_chart(natal_datetime_iso, natal_latitude, natal_longitude, style, one, reference,
                                  when_iso, layers, planets, token, request)
        if len(r["charts"]) != 1:
            raise ValueError("chart must be ONE chart such as \"D9\"")
        return pngkit.to_image(r["charts"][0]["svg"], width)
    out = core.envelope(go)()
    if out["status"] == "failed":
        raise gr.Error(out["error"])
    return out["data"]


render_chart_image.image_output = True  # the form and MCP show this tool's result as an image, not JSON


def bhavat_bhavam(house: int = 0, chart: str = "D1", natal_datetime_iso: str = "", natal_latitude: float = 0.0,
                  natal_longitude: float = 0.0, token: str = "", request: gr.Request = None) -> str:
    """Bhavat bhavam, the house from the house: for house N, the Nth house counted from it (house 2N-1 from lagna), with its sign, lord, where that lord sits and the occupants. To draw a chart from any house, planet or bhavat bhavam use the `reference` of show_chart.

    Args:
        house: House 1 to 12, or 0 for all twelve (default).
        chart: One chart, D1 (default), D9, D10 and so on.
        natal_datetime_iso: Birth moment with UTC offset. Empty = saved profile.
        natal_latitude: Birth latitude, decimal degrees.
        natal_longitude: Birth longitude, decimal degrees.
        token: Leave empty when signed in; otherwise your private token.
    """
    def go():
        from vedic_mcp import jyotisha
        return jyotisha.bhavat_bhavam(house, chart, natal_datetime_iso, natal_latitude, natal_longitude, token, request)
    return _run(go)


def show_scene(natal_datetime_iso: str = "", natal_latitude: float = 0.0, natal_longitude: float = 0.0, script: str = "",
               style: str = "north", theme: str = "midnight", colors: str = "", speed: float = 1.0, token: str = "",
               request: gr.Request = None) -> str:
    """Play a scripted sequence of charts as a card in the chat. You write the script; the server draws and checks every frame. Use it to rotate a chart (lagna, Moon, house, bhavat bhavam), compare D1/D9, sweep transits, step through dasha periods, or build a chart up layer by layer.

    Args:
        natal_datetime_iso: Birth moment with UTC offset. Empty = saved profile.
        natal_latitude: Birth latitude, decimal degrees.
        natal_longitude: Birth longitude, decimal degrees.
        script: JSON list of steps, up to 24 frames in all. Each step is an object with "do" = chart | rotate | compare | sweep | dasha | reveal | pause. Fields: chart{charts,reference,layers,planets,when,lines}; rotate{refs:["moon","house:7","bhavat:7","Jupiter"]}; compare{charts:"D1,D9"}; sweep{from,to,frames}; dasha{level:"maha"|"antar",frames}; reveal{lines}; pause{seconds}. On any step: caption (text), seconds, transition (fade|slide|flip|zoom|none), highlight (["Jupiter","transit:Saturn","house:7","sign:Leo"]), zoom (same tokens), style. Example: [{"do":"chart","highlight":["Jupiter"]},{"do":"rotate","refs":["house:7"],"transition":"flip"}]
        style: north (default), south or wheel.
        theme: midnight (default), parchment, mono or neon.
        colors: Optional JSON of planet colours, e.g. {"Saturn":"#8da2ff"}.
        speed: Playback speed, 0.25 to 4 (default 1). The viewer can change it.
        token: Leave empty when signed in; otherwise your private token.
    """
    def go():
        from vedic_mcp import cards
        return cards.scene_payload(natal_datetime_iso, natal_latitude, natal_longitude, script, style, theme, colors, speed,
                                   token, request)
    return _run(go)


def show_chart(natal_datetime_iso: str = "", natal_latitude: float = 0.0, natal_longitude: float = 0.0,
               charts: str = "D1", style: str = "north", reference: str = "lagna", when_iso: str = "",
               layers: str = "natal,transit,retro", planets: str = "", token: str = "",
               request: gr.Request = None) -> str:
    """Draw a chart as a card inside the chat, with a table of the placements. Use it when the user wants to SEE a chart.

    Args:
        natal_datetime_iso: Birth moment with UTC offset. Empty = saved profile.
        natal_latitude: Birth latitude, decimal degrees.
        natal_longitude: Birth longitude, decimal degrees.
        charts: Up to 4 divisional charts, e.g. "D1" or "D1,D9,D10".
        style: north (diamond, default), south or wheel.
        reference: lagna (default), moon, sun, a planet, house:N or bhavat:N (Nth from the Nth).
        when_iso: Transit moment, date or full ISO; empty = now.
        layers: Comma list of natal, transit, retro, degrees, nakshatra, lines.
        planets: Limit to these planets, e.g. "Saturn,Jupiter". Empty = all nine.
        token: Leave empty when signed in; otherwise your private token.
    """
    def go():
        from vedic_mcp import jyotisha, widget
        r = jyotisha.render_chart(natal_datetime_iso, natal_latitude, natal_longitude, style, charts, reference,
                                  when_iso, layers, planets, token, request)
        return widget.chart_payload(r)
    return _run(go)


# Links the tool to the chart card page; Gradio sends this as the tool's _meta in tools/list.
from vedic_mcp import widget as _widget  # noqa: E402
show_chart._mcp_meta = _widget.tool_meta("show_chart")


def show_transits(natal_datetime_iso: str = "", natal_latitude: float = 0.0, natal_longitude: float = 0.0,
                  start_date: str = "", end_date: str = "", planets: str = "", chart: str = "D1", frames: int = 0,
                  mode: str = "overlay", style: str = "north", layers: str = "", token: str = "",
                  request: gr.Request = None) -> str:
    """Play the transits as an animation card inside the chat: planets moving over the birth chart, with play, speed and scrubber.

    Args:
        natal_datetime_iso: Birth moment with UTC offset. Empty = saved profile.
        natal_latitude: Birth latitude, decimal degrees.
        natal_longitude: Birth longitude, decimal degrees.
        start_date: Window start, YYYY-MM-DD; empty = today.
        end_date: Window end; empty = 120 days after the start (up to 3660; 90 with the Moon).
        planets: Comma list, e.g. "Saturn,Jupiter". Empty = Sun, Mars, Mercury, Jupiter, Venus, Saturn, Rahu, Ketu.
        chart: Divisional chart shown first: D1 (default), D9 or D10 or any other single chart.
        frames: 0 (default) = one frame per day (every 6 hours with the Moon), so the day buttons show exactly that day; or 2 to 700.
        mode: overlay (default), natal or transit.
        style: north (default), south or wheel.
        layers: Comma list to switch on: lines, lines_transit, lines_natal, nakshatra, degrees.
        token: Leave empty when signed in; otherwise your private token.
    """
    def go():
        from vedic_mcp import cards
        return cards.transits_payload(natal_datetime_iso=natal_datetime_iso, natal_latitude=natal_latitude,
                                      natal_longitude=natal_longitude, start_date=start_date, end_date=end_date,
                                      planets=planets, chart=chart, frames=frames, mode=mode, style=style, layers=layers,
                                      token=token, request=request)
    return _run(go)


def show_dasha(natal_datetime_iso: str = "", natal_latitude: float = 0.0, natal_longitude: float = 0.0, when_iso: str = "",
               token: str = "", request: gr.Request = None) -> str:
    """Show the Vimshottari dasha as a timeline card inside the chat: all mahadashas, the antardashas of the running one, today marked.

    Args:
        natal_datetime_iso: Birth moment with UTC offset. Empty = saved profile.
        natal_latitude: Birth latitude, decimal degrees.
        natal_longitude: Birth longitude, decimal degrees.
        when_iso: Moment to mark as "today"; empty = now.
        token: Leave empty when signed in; otherwise your private token.
    """
    def go():
        from vedic_mcp import cards
        return cards.dasha_payload(natal_datetime_iso, natal_latitude, natal_longitude, when_iso, token, request)
    return _run(go)


def show_today(natal_datetime_iso: str = "", natal_latitude: float = 0.0, natal_longitude: float = 0.0, when_iso: str = "",
               latitude: float = 28.6139, longitude: float = 77.2090, place: str = "New Delhi", token: str = "",
               request: gr.Request = None) -> str:
    """Show today's panchanga and the planets against the birth chart as one card inside the chat.

    Args:
        natal_datetime_iso: Birth moment with UTC offset. Empty = saved profile.
        natal_latitude: Birth latitude, decimal degrees.
        natal_longitude: Birth longitude, decimal degrees.
        when_iso: Moment with UTC offset, e.g. "2026-12-10T12:00:00+05:30"; empty = now.
        latitude: Latitude of where the user is now (sunrise, Rahu kaala). Default New Delhi.
        longitude: Longitude of where the user is now. Default New Delhi.
        place: Name of that place, shown on the card.
        token: Leave empty when signed in; otherwise your private token.
    """
    def go():
        from vedic_mcp import cards
        return cards.today_payload(natal_datetime_iso, natal_latitude, natal_longitude, when_iso, latitude, longitude,
                                   place, token, request)
    return _run(go)


def show_strength(natal_datetime_iso: str = "", natal_latitude: float = 0.0, natal_longitude: float = 0.0, token: str = "",
                  request: gr.Request = None) -> str:
    """Show planetary strength (shadbala) and ashtakavarga points as bars inside the chat.

    Args:
        natal_datetime_iso: Birth moment with UTC offset. Empty = saved profile.
        natal_latitude: Birth latitude, decimal degrees.
        natal_longitude: Birth longitude, decimal degrees.
        token: Leave empty when signed in; otherwise your private token.
    """
    def go():
        from vedic_mcp import cards
        return cards.strength_payload(natal_datetime_iso, natal_latitude, natal_longitude, token, request)
    return _run(go)


for _name in ("show_transits", "show_dasha", "show_today", "show_strength", "show_scene"):
    globals()[_name]._mcp_meta = _widget.tool_meta(_name)


TOOLS = [outlook, apply_video, health, planet_positions, transit_now, chart_data,
         natal_combos, dasha_outlook, transit_triggers,
         moon_forecast, transit_events, transit_series, dasha_timeline,
         divisional_charts, planet_across_charts, transit_animation, transit_animation_data, transit_animation_html, jyotisha_context, jyotisha_snapshot, vimshottari_dasha, ambiguity_report, transit_timeline, moon_transit,
         transit_aspects, transit_dasha, saturn_cycles, eclipse_analysis,
         shadbala, ashtakavarga, yoga_analysis, arudha_analysis, nakshatra_analysis, spiritual_analysis,
         upaya_analysis, panchanga, muhurta, prashna,
         save_profile, my_profile, my_updates, forget_me, report_issue, issue_log, chart_layouts, render_chart, render_chart_image, bhavat_bhavam, show_chart,
         show_transits, show_dasha, show_today, show_strength, show_scene]


def _inputs(fn):
    comps = []
    for p in inspect.signature(fn).parameters.values():
        if p.name == "request":
            continue
        default = DEFAULTS.get(p.name, None if p.default is inspect.Parameter.empty else p.default)
        if p.name == "token":
            comps.append(gr.Textbox(label=p.name, value="", type="password"))
        elif p.annotation is bool:
            comps.append(gr.Checkbox(label=p.name, value=bool(default)))
        elif p.annotation is int:
            comps.append(gr.Number(label=p.name, value=default, precision=0))
        elif p.annotation is float and p.name in DEFAULTS:
            comps.append(gr.Number(label=p.name, value=default))
        elif p.annotation is float:
            comps.append(gr.Number(label=p.name, value=default))
        else:
            comps.append(gr.Textbox(label=p.name, value=default or ""))
    return comps


def _blurb(fn) -> str:
    """Docstring summary (before Args:) cut to about two sentences so the form stays compact."""
    text = " ".join((fn.__doc__ or "").split("Args:")[0].split())
    if len(text) <= 240:
        return text
    cut = text[:240]
    end = cut.rfind(". ")
    return cut[:end + 1] if end > 60 else cut.rsplit(" ", 1)[0] + "..."


def _flag_kw() -> dict:
    params = inspect.signature(gr.Interface.__init__).parameters
    if "flagging_mode" in params:
        return {"flagging_mode": "never"}
    return {"allow_flagging": "never"} if "allow_flagging" in params else {}


def build():
    """One tool picker + one form at a time (every tool is still registered for MCP/API)."""
    gr.Markdown("Pick a tool, fill the fields, press **Run**. Birth details are pre-filled with the "
                "defaults. These are the same tools AI assistants call over MCP.")
    picker = gr.Dropdown(label="Tool", choices=[fn.__name__ for fn in TOOLS], value=TOOLS[0].__name__,
                         interactive=True, filterable=False)
    panels = {}
    for fn in TOOLS:
        try:
            with gr.Column(visible=fn is TOOLS[0]) as col:
                gr.Markdown(f"### {fn.__name__}\n{_blurb(fn)}")
                result = (gr.Image(format="png", label="Chart", type="pil") if getattr(fn, "image_output", False)
                          else gr.Code(language="json", label="Result", lines=10, max_lines=40))
                gr.Interface(fn, _inputs(fn), result,
                             api_name=fn.__name__, submit_btn="Run", clear_btn=None, **_flag_kw())
            panels[fn.__name__] = col
        except Exception as exc:  # noqa: BLE001 - one bad tool must not block the others
            gr.Markdown(f"**{fn.__name__}** unavailable: {exc}")
    names = list(panels)
    picker.change(lambda v: [gr.update(visible=(n == v)) for n in names], picker,
                  [panels[n] for n in names], api_name=False)
