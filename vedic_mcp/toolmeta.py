"""toolmeta.py - a human title and honest MCP annotations for every tool.

Why: clients decide what to ask the user about from the annotations. A tool with none is treated as one that may change
or delete data, so ChatGPT listed all 46 tools under "Write actions", and the Claude directory refuses tools without a
title and a read-only or destructive hint. Gradio 6 cannot set annotations on a tool, so install() wraps the server's
tools/list answer and fills them in from TABLE. tests/test_toolmeta.py fails if a tool has no entry here.
"""
from __future__ import annotations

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


def decorate(tools: list) -> list:
    """Fill title and annotations on MCP Tool objects."""
    for t in tools:
        key = key_for(t.name)
        if key is None:
            continue
        a = annotations_for(key)
        t.title = a["title"]
        t.annotations = _ann(**a)
    return tools


def _ann(**kw):
    from mcp.types import ToolAnnotations
    return ToolAnnotations(**kw)


def install() -> bool:
    """Wrap Gradio's MCP server so tools/list carries titles and annotations. Safe to call twice; False if unsupported."""
    try:
        import gradio.mcp as gm
        from mcp import types
    except Exception:  # noqa: BLE001
        return False
    cls = gm.GradioMCPServer
    if getattr(cls, "_vedic_toolmeta", False):
        return True
    original = cls.create_mcp_server

    def create(self, *a, **kw):
        server = original(self, *a, **kw)
        handler = server.request_handlers.get(types.ListToolsRequest)
        if handler is None:
            return server

        async def wrapped(req):
            res = await handler(req)
            decorate(res.root.tools)
            return res
        server.request_handlers[types.ListToolsRequest] = wrapped
        return server

    cls.create_mcp_server = create
    cls._vedic_toolmeta = True
    return True
