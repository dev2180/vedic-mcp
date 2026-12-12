"""Size budgets. Everything the server sends is paid for in the user's context window, so growth must be deliberate.

Raise a number here only on purpose, in the same change that adds the tool or data that needs it.
"""
import inspect
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("ORCID_CLIENT_SECRET", "testsecret")
import pytest

from test_toolmeta import _tools
from vedic_mcp import api_tools

BIRTH = dict(natal_datetime_iso="2000-01-01T06:30:00+05:30", natal_latitude=28.6139, natal_longitude=77.209)
MOMENT = dict(datetime_iso="2026-12-10T12:00:00+05:30", latitude=28.6139, longitude=77.209)
SKIP = {"apply_video", "report_issue", "save_profile", "forget_me", "my_updates", "my_profile", "issue_log"}  # need network/account
RESPONSE_LIMIT = 20_000  # characters, about 5,000 tokens
EXCEPTIONS = {"transit_animation_html": 40_000,  # a whole self-contained HTML page
              "transit_animation_data": 30_000,
              "show_transits": 30_000}  # frame data for the card; it travels as page-only _meta, not in the model's text  # raw frames the model can render itself
TOOL_LIST_LIMIT = 68_000   # characters of titles + descriptions + parameter schemas for all tools (raised from 58,000 for the five card tools)
PER_TOOL_LIMIT = 3_000
PNG_LIMIT = 150_000  # bytes at the default width


def test_tool_list_stays_within_budget():
    tools = _tools(None)
    sizes = {t.name: len(t.description or "") + len(json.dumps(t.inputSchema)) + len(json.dumps(t.annotations.model_dump(exclude_none=True)))
             for t in tools}
    assert sum(sizes.values()) <= TOOL_LIST_LIMIT, sum(sizes.values())
    big = {n: s for n, s in sizes.items() if s > PER_TOOL_LIMIT}
    assert not big, big


@pytest.mark.parametrize("name", sorted(fn.__name__ for fn in api_tools.TOOLS if fn.__name__ not in SKIP))
def test_default_response_is_compact_and_within_budget(name):
    fn = getattr(api_tools, name)
    sig = inspect.signature(fn).parameters
    kw = {k: v for k, v in {**BIRTH, **MOMENT}.items() if k in sig}
    if name == "planet_across_charts":
        kw["planet"] = "Saturn"
    out = fn(**kw)
    if getattr(fn, "image_output", False):  # a picture, not JSON: judge it by its PNG size
        import io
        buf = io.BytesIO()
        out.save(buf, format="PNG")
        assert out.format == "PNG" and len(buf.getvalue()) <= PNG_LIMIT, (name, len(buf.getvalue()))
        return
    json.loads(out)  # still valid JSON
    assert "\n" not in out, f"{name}: response is pretty-printed"
    assert len(out) <= EXCEPTIONS.get(name, RESPONSE_LIMIT), (name, len(out))
