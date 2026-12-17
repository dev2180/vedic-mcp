"""toolmeta.py - clean tool names, a human title, honest MCP annotations and a short usage guide for every tool.

Why: clients decide what to ask the user about from the annotations. A tool with none is treated as one that may change
or delete data, so ChatGPT listed all 46 tools under "Write actions", and the Claude directory refuses tools without a
title and a read-only or destructive hint. Gradio 6 cannot set annotations on a tool, so install() wraps the server's
tools/list answer and fills them in from TABLE. tests/test_toolmeta.py fails if a tool has no entry here.
"""
from __future__ import annotations

import os

# name -> (title, kind). kind: read | write | destructive. Optional 3rd item: {"open": True} when the tool reaches outside.
_R, _W, _D = "read", "write", "destructive"
TABLE: dict[str, tuple] = {
    "outlook": ("Chart outlook for the coming months", _R),
    "apply_video": ("Apply a YouTube video to a chart", _R, {"open": True}),
    "health": ("Check the server's health", _R),
    "planet_positions": ("Planet positions for a moment", _R),
    "transit_now": ("Transits right now (or on any date)", _R),
    "chart_data": ("Full chart with transits and dasha", _R),
    "natal_combos": ("Natal planet combinations", _R),
    "dasha_outlook": ("Dasha outlook", _R),
    "transit_triggers": ("Transit triggers on natal planets", _R),
    "moon_forecast": ("Moon forecast, day by day", _R),
    "transit_events": ("Transit events in a date range", _R),
    "transit_series": ("Transit positions over time", _R),
    "dasha_timeline": ("Dasha timeline", _R),
    "divisional_charts": ("Divisional charts (vargas)", _R),
    "planet_across_charts": ("One planet across divisional charts", _R),
    "transit_animation": ("Transit animation link", _R),
    "transit_animation_data": ("Transit animation data", _R),
    "transit_animation_html": ("Transit animation page", _R),
    "jyotisha_context": ("Chart context for answering questions", _R),
    "jyotisha_snapshot": ("Chart snapshot by section", _R),
    "vimshottari_dasha": ("Vimshottari dasha periods", _R),
    "ambiguity_report": ("Where the chart depends on convention", _R),
    "transit_timeline": ("Transit timeline", _R),
    "moon_transit": ("Moon transit through the chart", _R),
    "transit_aspects": ("Aspects between transiting and natal planets", _R),
    "transit_dasha": ("Transits read with the running dasha", _R),
    "saturn_cycles": ("Saturn cycles (Sade Sati and returns)", _R),
    "eclipse_analysis": ("Eclipses and the chart", _R),
    "shadbala": ("Shadbala planetary strength", _R),
    "ashtakavarga": ("Ashtakavarga", _R),
    "yoga_analysis": ("Yoga analysis", _R),
    "arudha_analysis": ("Arudha padas", _R),
    "nakshatra_analysis": ("Nakshatra analysis", _R),
    "spiritual_analysis": ("Spiritual indicators", _R),
    "upaya_analysis": ("Remedies (upaya) analysis", _R),
    "panchanga": ("Panchanga for a date and place", _R),
    "muhurta": ("Muhurta: good times for an activity", _R),
    "prashna": ("Prashna (horary) chart", _R),
    "save_profile": ("Save my birth details", _W, {"idempotent": True}),
    "my_profile": ("Show my saved profile", _R),
    "my_updates": ("What's new for my profile", _W),
    "forget_me": ("Erase my saved data", _D, {"idempotent": True}),
    "report_issue": ("Report a problem with this server", _W),
    "issue_log": ("Read filed problem reports", _R),
    "chart_layouts": ("Chart layout geometry", _R),
    "render_chart": ("Draw a chart (SVG)", _R),
    "render_chart_image": ("Draw a chart (PNG image)", _R),
    "show_chart": ("Show a chart in the chat", _R),
    "bhavat_bhavam": ("House from the house (bhavat bhavam)", _R),
    "show_transits": ("Play the transits in the chat", _R),
    "show_dasha": ("Show the dasha timeline in the chat", _R),
    "show_today": ("Show today's panchanga and planets in the chat", _R),
    "show_strength": ("Show planet strength in the chat", _R),
    "show_scene": ("Play a scripted chart sequence", _R),
    "recursive_prashna": ("Predict the topic of a question (recursive prashna)", _R),
    "transit_yogas": ("Yogas and doshas forming in the sky", _R),
}

# name -> (when to use it / what to use instead, example call). Birth details are left out of the examples: leave them
# empty to use the signed-in user's saved profile. Kept short on purpose: this text is sent with every tools/list.
GUIDE: dict[str, tuple[str, str]] = {
    "outlook": ("Broad 'what is coming up for me?' questions. Best first call for a chart reading.", "outlook(months=12)"),
    "apply_video": ("The user shares a YouTube link to apply to their chart. Long videos: use mode map, then section/search.", 'apply_video(video_url="https://youtu.be/VIDEO_ID")'),
    "health": ("A tool errors or results look wrong. Reports server, storage and ephemeris status.", "health()"),
    "planet_positions": ("Planet positions for any moment and place; no birth chart involved. For a person's natal planets use chart_data.", 'planet_positions(datetime_iso="2026-12-10T12:00:00+05:30", latitude=28.61, longitude=77.21)'),
    "transit_now": ("Where the planets are now (or on a date) against the user's chart: houses, aspects, next ingress.", 'transit_now(when_iso="2026-12-10")'),
    "chart_data": ("One-call raw bundle: natal and transit placements, aspects, dignity, house lords and the running dasha.", "chart_data()"),
    "natal_combos": ("Short list of yogas found in the natal chart. For full evidence and not-formed yogas use yoga_analysis.", "natal_combos()"),
    "dasha_outlook": ("Upcoming dashas with each lord's natal meaning attached. For plain dates only use dasha_timeline.", "dasha_outlook(years=10)"),
    "transit_triggers": ("Slow-planet (Saturn, Jupiter, nodes, Mars) effects and exact dates they touch natal planets.", "transit_triggers(days=365)"),
    "moon_forecast": ("Moon sign, nakshatra and tithi changes with exact times for a window up to 366 days. Same data family as moon_transit.", "moon_forecast(days=30)"),
    "transit_events": ("Future ingresses and retrograde/direct stations of planets (not the Moon) over months or years.", "transit_events(days=365)"),
    "transit_series": ("A table of all planets at regular dates (e.g. weekly for 3 months) to see slow movement.", "transit_series(days=90, step_days=7)"),
    "dasha_timeline": ("Dasha periods inside a future window as plain dates. For meaning use dasha_outlook; for any past/future date use vimshottari_dasha.", "dasha_timeline(years=5)"),
    "divisional_charts": ("Varga charts D1-D60: sign, house, dignity per planet. For one planet across charts use planet_across_charts.", 'divisional_charts(charts="D1,D9,D10")'),
    "planet_across_charts": ("Trace a single planet through several vargas and see where it is strong or weak.", 'planet_across_charts(planet="Saturn", charts="D1,D9,D10")'),
    "transit_animation": ("A link the user can open to watch transits move on a live chart. Use when they want to watch, not read.", 'transit_animation(start_date="2026-12-10", end_date="2027-03-10")'),
    "transit_animation_data": ("Raw frames so YOU can build your own transit animation. Large output; prefer transit_animation for a link.", "transit_animation_data(frames=60)"),
    "transit_animation_html": ("Complete animation page to show in an artifact/canvas. Large output; prefer transit_animation for a link.", "transit_animation_html(chart='D1')"),
    "jyotisha_context": ("Compact (about 2 KB) orientation for answering any chart question: start here, then call detail tools.", "jyotisha_context()"),
    "jyotisha_snapshot": ("Pick only the sections you need (natal, dasha, transits, upcoming...) in one call.", 'jyotisha_snapshot(sections="natal,dasha")'),
    "vimshottari_dasha": ("Precise dasha engine: exact instants, any window, past or future, selectable year length.", 'vimshottari_dasha(depth="antar", from_date="2026-01-01")'),
    "ambiguity_report": ("How reliable the chart is: birth-time sensitivity and convention choices. Use when results disagree with other software.", "ambiguity_report()"),
    "transit_timeline": ("Chronological transit events between two dates, including planet-planet conjunctions.", 'transit_timeline(start_date="2026-12-10", end_date="2027-06-10")'),
    "moon_transit": ("Moon path by sign, nakshatra and tithi for a window. Same data family as moon_forecast.", "moon_transit(days=30)"),
    "transit_aspects": ("Which transiting planets aspect natal planets right now and how tightly (orb).", "transit_aspects(orb=5)"),
    "transit_dasha": ("Correlate the running dasha lords with where they and Jupiter/Saturn/nodes are in transit.", "transit_dasha()"),
    "saturn_cycles": ("Sade Sati, Ashtama and Kantaka phases and Saturn return dates.", "saturn_cycles()"),
    "eclipse_analysis": ("Upcoming eclipses and how they touch the natal chart (global eclipses; no local visibility).", "eclipse_analysis(years=2)"),
    "shadbala": ("Six-fold planetary strength numbers. Meaning is for you to interpret.", "shadbala()"),
    "ashtakavarga": ("Bindu counts by sign and house (Bhinna and Sarva ashtakavarga).", "ashtakavarga()"),
    "yoga_analysis": ("Detailed yoga report with the rule, evidence and weakening factors, formed or not.", "yoga_analysis()"),
    "arudha_analysis": ("Arudha padas A1-A12 (image/perception points) with derivations.", "arudha_analysis()"),
    "nakshatra_analysis": ("Nakshatra, pada, lord and traditions for the Lagna and each planet.", "nakshatra_analysis()"),
    "spiritual_analysis": ("Atmakaraka, Karakamsha and spiritually relevant houses: data for interpretation.", "spiritual_analysis()"),
    "upaya_analysis": ("Traditional remedies for weak planets and dasha lords. Tradition, not prescription.", "upaya_analysis()"),
    "panchanga": ("Almanac for a date and place: tithi, nakshatra, yoga, karana, sunrise, Rahu kaala. No birth data needed.", 'panchanga(when_iso="2026-12-10", latitude=28.61, longitude=77.21)'),
    "muhurta": ("Rank days for starting an activity (travel, business, marriage, study, housewarming). No birth data needed.", 'muhurta(activity="travel", days=7, latitude=28.61, longitude=77.21)'),
    "prashna": ("Horary chart for the moment a question is asked. No birth data needed.", 'prashna(topic="career", latitude=28.61, longitude=77.21)'),
    "save_profile": ("Once per user: store birth details so later calls need none. Needs sign-in.", 'save_profile(natal_datetime_iso="2000-01-01T06:30:00+05:30", natal_latitude=28.61, natal_longitude=77.21)'),
    "my_profile": ("Check whether a profile is saved and how current the update feed is.", "my_profile()"),
    "my_updates": ("Only what is NEW since the last call (Moon and planet events) for the saved profile. Changes saved progress.", "my_updates(horizon_days=30)"),
    "forget_me": ("User asks to erase their data. Destructive and permanent; confirm with the user first.", 'forget_me(confirm="DELETE")'),
    "report_issue": ("A tool errored, was wrong or confusing. Files a report to the owner; avoid birth details.", 'report_issue(summary="shadbala returned an error", tool_name="shadbala")'),
    "issue_log": ("Read back filed reports (your own, or all for the owner).", 'issue_log(status="open")'),
    "chart_layouts": ("Geometry and rules to draw a chart yourself. To get a finished drawing use render_chart.", 'chart_layouts(style="north")'),
    "render_chart_image": ("PNG picture of one chart, for apps that display images (Claude). ChatGPT does NOT display it: there use show_chart.", 'render_chart_image(chart="D9")'),
    "show_chart": ("DEFAULT for any request to see, show or draw a chart, in ChatGPT and Claude: draws it as a card in the chat with a placements table. Do not redraw it.", 'show_chart(charts="D9")'),
    "bhavat_bhavam": ("User asks bhavat bhavam / Nth from the Nth: facts per house. To DRAW a rotated chart use show_chart reference.", "bhavat_bhavam(house=7)"),
    "show_transits": ("The user wants to WATCH transits move (a window of days to years): plays an animated chart card in the chat. For a plain list of transit facts use transit_now.", 'show_transits(start_date="2026-12-10", end_date="2027-03-10")'),
    "show_dasha": ("The user wants to SEE their dasha periods: timeline card with today marked. For exact dates in data form use vimshottari_dasha.", "show_dasha()"),
    "show_today": ("'How is today?': card with panchanga and the planets against the birth chart. Pass the user's current latitude/longitude.", 'show_today(latitude=28.61, longitude=77.21, place="New Delhi")'),
    "show_scene": ("User wants a directed show: rotate, compare, sweep, dasha steps, highlights. You write the JSON script.", 'show_scene(script="[{\\"do\\":\\"chart\\"}]")'),
    "recursive_prashna": ("Person has no chart: read this moment and place to predict what they will ask. Pass asked_house later.", "recursive_prashna(levels=3)"),
    "transit_yogas": ("User asks what yogas or doshas (Vish, kartari, grahan) the current sky forms, and when they start or end.", "transit_yogas(days_back=3)"),
    "show_strength": ("The user wants to SEE planet strength: bars for shadbala and ashtakavarga. For the full numbers use shadbala or ashtakavarga.", "show_strength()"),
    "render_chart": ("Finished chart as SVG (north, south or wheel) with logic-checked placements. Show the svg as returned; do not redraw.", 'render_chart(style="north", charts="D10")'),
}


def annotations_for(name: str) -> dict:
    title, kind, *extra = TABLE[name]
    opts = extra[0] if extra else {}
    read = kind == "read"
    return {"title": title, "readOnlyHint": read,
            # destructiveHint only means something for tools that change data
            "destructiveHint": kind == "destructive",
            "idempotentHint": True if read else bool(opts.get("idempotent")),
            "openWorldHint": bool(opts.get("open"))}


def key_for(name: str) -> str | None:
    """Our tool name from a served name. On a Space Gradio prefixes it with the Space name, and the prefix reaches
    clients in a sanitised form (hyphens become underscores), so match on the ending, longest key first."""
    if name in TABLE:
        return name
    for key in sorted(TABLE, key=len, reverse=True):
        if name.endswith("_" + key):
            return key
    return None


MARK = "WHEN TO USE: "


def describe(name: str, original: str) -> str:
    """Original description with a short when-to-use line and an example call in front (once)."""
    key = key_for(name)
    if key is None or key not in GUIDE or (original or "").startswith(MARK):
        return original
    when, example = GUIDE[key]
    return f"{MARK}{when}\nEXAMPLE: {example}\n\n{original or ''}".rstrip()


def decorate(tools: list) -> list:
    """Fill title, annotations and the guide line on MCP Tool objects."""
    for t in tools:
        key = key_for(t.name)
        if key is None:
            continue
        a = annotations_for(key)
        t.title = a["title"]
        t.annotations = _ann(**a)
        t.description = describe(t.name, t.description)
    return tools


def _ann(**kw):
    from mcp.types import ToolAnnotations
    return ToolAnnotations(**kw)


def install() -> bool:
    """Wrap Gradio's MCP server: drop the Space-name prefix from tool names (VEDIC_TOOL_PREFIX overrides) and make
    tools/list carry titles, annotations and the guide line. Safe to call twice; False if this Gradio is unsupported."""
    try:
        import gradio.mcp as gm
        from mcp import types
    except Exception:  # noqa: BLE001
        return False
    cls = gm.GradioMCPServer
    if getattr(cls, "_vedic_toolmeta", False):
        return True
    original_create = cls.create_mcp_server
    original_init = cls.__init__

    def init(self, *a, **kw):
        original_init(self, *a, **kw)
        # Gradio prefixes every tool with the Space name ("vedic_mcp_space_outlook"). The client already shows which
        # app a tool belongs to, so the prefix only adds noise to the name the model reads. The same prefix is used to
        # list and to call tools, so resetting it here keeps both consistent.
        self.tool_prefix = os.environ.get("VEDIC_TOOL_PREFIX", "")
        self.tool_to_endpoint = self.get_tool_to_endpoint()

    def create(self, *a, **kw):
        server = original_create(self, *a, **kw)
        handler = server.request_handlers.get(types.ListToolsRequest)
        if handler is None:
            return server

        async def wrapped(req):
            res = await handler(req)
            decorate(res.root.tools)
            return res
        server.request_handlers[types.ListToolsRequest] = wrapped
        try:
            from vedic_mcp import widget
            widget.install(server, key_for)
        except Exception:  # noqa: BLE001 - a client without cards still gets every tool
            import traceback
            traceback.print_exc(limit=2)
        return server

    original_post = cls.postprocess_output_data

    def post(self, data, root_url):
        # Gradio adds a text block "Image URL: <server>/gradio_api/file=..." after every image. That is a link to the
        # chart file on this server, which holds someone's birth data; the image block already carries the picture.
        items = original_post(self, data, root_url)
        return [c for c in items if not (getattr(c, "type", "") == "text"
                                         and str(getattr(c, "text", "")).startswith(("Image URL: ", "SVG Image URL: ")))]

    cls.__init__ = init
    cls.postprocess_output_data = post
    cls.create_mcp_server = create
    cls._vedic_toolmeta = True
    return True
