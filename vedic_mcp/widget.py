"""widget.py - show a chart as a card inside the chat (MCP Apps / ChatGPT Apps SDK).

Why: ChatGPT does not draw image results from MCP tools, so a picture sent by render_chart_image never appears there.
The supported way to draw in the chat is a small HTML page ("UI resource") that the server lists, and a tool that points
at it. The host loads the page in a frame and hands it the tool result; the page draws the chart.

Pieces:
  * chart_card.html   the page. No outside requests; it only draws the SVG the server already checked.
  * show_chart tool   (api_tools.py) returns a summary for the model plus the checked drawing for the page.
  * install()         adds the page to resources/list and resources/read, and turns the tool's JSON into a result with
                      text for the model (content) and the drawing for the page (structuredContent).
Everything degrades quietly: a client that knows nothing about cards still gets the text summary.
"""
from __future__ import annotations

import json
import os

CHART_URI = "ui://vedic/chart-card-v1.html"      # bump the suffix when the page changes: hosts cache pages by address
MIME = "text/html;profile=mcp-app"
TOOL = "show_chart"
MAX_CHARTS = 4

_HERE = os.path.dirname(os.path.abspath(__file__))

# Linking the tool to the page: the standard key first, ChatGPT's older alias beside it.
TOOL_META = {
    "ui": {"resourceUri": CHART_URI},
    "openai/outputTemplate": CHART_URI,
    "openai/toolInvocation/invoking": "Drawing the chart",
    "openai/toolInvocation/invoked": "Chart ready",
}
RESOURCE_META = {
    "ui": {"prefersBorder": True, "csp": {"connectDomains": [], "resourceDomains": []}},
    "openai/widgetPrefersBorder": True,
    "openai/widgetDescription": "A chart of the planets by house and sign, with a table of the same placements.",
    "openai/widgetCSP": {"connect_domains": [], "resource_domains": []},
}


def chart_html() -> str:
    with open(os.path.join(_HERE, "chart_card.html"), encoding="utf-8") as fh:
        return fh.read()


# ----------------------------------------------------------------------------- tool payload
def _deg(longitude: float) -> float:
    return round(float(longitude) % 30, 2)


def _rows(placements: list[dict]) -> list[dict]:
    return [{"set": p.get("set", "natal"), "planet": p["planet"], "sign": p["sign"], "house": p["house"],
             "degree": _deg(p["longitude"]), "nakshatra": p.get("nakshatra", ""), "pada": p.get("pada"),
             "retrograde": bool(p.get("retrograde"))} for p in placements]


def summary_line(c: dict, style: str, reference: str) -> str:
    parts = []
    for r in c["rows"]:
        tag = "" if r["set"] == "natal" else f"{r['set']} "
        parts.append(f"{tag}{r['planet']} {r['sign']} h{r['house']} {r['degree']}°{' R' if r['retrograde'] else ''}")
    return (f"{c['chart']} {c['name']} ({style} style, houses counted from {reference}: {c['reference_sign']} is house 1). "
            + "; ".join(parts) + ".")


def chart_payload(r: dict) -> dict:
    """Turn render_chart's answer into {"summary", "view"}: text for the model, the drawing and table for the card."""
    charts = r["charts"]
    if not charts:
        raise ValueError("no chart was drawn")
    if len(charts) > MAX_CHARTS:
        raise ValueError(f"show at most {MAX_CHARTS} charts in one card; use render_chart for more")
    view_charts = [{"chart": c["chart"], "name": c["name"], "reference_sign": c["reference_sign"],
                    "checks": c.get("checks", ""), "svg": c["svg"], "rows": _rows(c["placements"])} for c in charts]
    view = {"kind": "chart-card", "style": r["style"], "reference": r["reference"], "layers": r["layers"],
            "transit_moment": r.get("transit_moment"), "charts": view_charts}
    text = " ".join(summary_line(c, r["style"], r["reference"]) for c in view_charts)
    text += (" The chart is already drawn for the user as a card in this chat. Do not redraw it or paste SVG; "
             "describe it from these placements.")
    return {"summary": text, "view": view}


# ----------------------------------------------------------------------------- server wiring
def split_tool_result(result):
    """The show_chart tool returns the usual envelope whose data is {"summary", "view"}. Make the MCP result: summary as text for the model, view as
    structuredContent for the page. Anything else is returned unchanged."""
    from mcp import types
    try:
        if getattr(result, "isError", False) or len(result.content) != 1:
            return result
        data = json.loads(result.content[0].text)
        if data.get("status") == "failed":      # a failed call is an error for the model and shows no empty card
            return types.CallToolResult(content=[types.TextContent(type="text", text=str(data.get("error") or "failed"))],
                                        isError=True)
        if data.get("status") not in ("ok", "degraded"):
            return result
        data = data["data"]
        summary, view = data["summary"], data["view"]
    except Exception:  # noqa: BLE001 - not our payload
        return result
    if not isinstance(summary, str) or not isinstance(view, dict) or view.get("kind") != "chart-card":
        return result
    return types.CallToolResult(content=[types.TextContent(type="text", text=summary)], structuredContent=view,
                                _meta=dict(TOOL_META))  # type: ignore[call-arg]


def install(server, key_for) -> None:
    """Add the card page to a Gradio MCP server and split show_chart results. Safe to call on any server object."""
    from mcp import types

    if getattr(server, "_vedic_widget", False):
        return
    server._vedic_widget = True

    call = server.request_handlers.get(types.CallToolRequest)
    if call is not None:
        async def wrapped_call(req):
            res = await call(req)
            if key_for(req.params.name) == TOOL:
                return types.ServerResult(split_tool_result(res.root))
            return res
        server.request_handlers[types.CallToolRequest] = wrapped_call

    lst = server.request_handlers.get(types.ListResourcesRequest)

    async def wrapped_list(req):
        res = await lst(req) if lst is not None else types.ServerResult(types.ListResourcesResult(resources=[]))
        if not any(str(r.uri) == CHART_URI for r in res.root.resources):
            res.root.resources.append(types.Resource(
                uri=CHART_URI, name="chart_card", title="Chart card", mimeType=MIME,
                description="Page that draws a chart inside the chat. Used by the show_chart tool.",
                _meta=RESOURCE_META))  # type: ignore[call-arg]
        return res
    server.request_handlers[types.ListResourcesRequest] = wrapped_list

    read = server.request_handlers.get(types.ReadResourceRequest)

    async def wrapped_read(req):
        if str(req.params.uri) == CHART_URI:
            return types.ServerResult(types.ReadResourceResult(contents=[types.TextResourceContents(
                uri=CHART_URI, mimeType=MIME, text=chart_html(), _meta=RESOURCE_META)]))  # type: ignore[call-arg]
        if read is None:
            raise ValueError(f"Resource not found: {req.params.uri}")
        return await read(req)
    server.request_handlers[types.ReadResourceRequest] = wrapped_read
