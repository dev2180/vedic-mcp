"""render_chart_image: every style and chart draws to a PNG, bad input fails with a clear message, fonts are bundled."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from vedic_mcp import api_tools, pngkit  # noqa: E402

BIRTH = dict(natal_datetime_iso="2001-07-15T09:20:00+05:30", natal_latitude=28.6139, natal_longitude=77.2090)
WHEN = "2026-12-10T12:00:00+00:00"


@pytest.mark.parametrize("style", ["north", "south", "wheel"])
@pytest.mark.parametrize("chart", ["D1", "D9", "D10"])
def test_every_style_and_chart_draws_a_png(style, chart):
    img = api_tools.render_chart_image(**BIRTH, chart=chart, style=style, when_iso=WHEN)
    assert img.format == "PNG" and img.size[0] == 900 and img.size[1] > 400


def test_width_is_clamped():
    assert pngkit.clamp_width(10) == 400 and pngkit.clamp_width(99999) == 1600
    assert pngkit.clamp_width("abc") == 900 and pngkit.clamp_width(0) == 900
    img = api_tools.render_chart_image(**BIRTH, chart="D1", width=5000, when_iso=WHEN)
    assert img.size[0] == 1600


@pytest.mark.parametrize("chart", ["D1,D9", "all", "D11", "nonsense"])
def test_bad_chart_fails_with_a_clear_message(chart):
    with pytest.raises(Exception) as e:
        api_tools.render_chart_image(**BIRTH, chart=chart, when_iso=WHEN)
    assert type(e.value).__name__ == "Error" and str(e.value)  # gradio Error: MCP clients receive the text


def test_no_birth_data_fails_clearly():
    with pytest.raises(Exception) as e:
        api_tools.render_chart_image()
    assert "No birth data" in str(e.value)


def test_fonts_are_bundled_and_used_not_the_system_ones():
    assert all(os.path.getsize(f) > 100_000 for f in pngkit.FONT_FILES)
    assert os.path.exists(os.path.join(pngkit.FONT_DIR, "LICENSE-DejaVu.txt"))
    # same input, same picture: the render does not depend on which fonts the machine has
    a = pngkit.to_png("<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 40'><text x='5' y='25' "
                      "font-family='Georgia,serif' font-size='20'>Ma Su</text></svg>", 400)
    b = pngkit.to_png("<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 40'><text x='5' y='25' "
                      "font-family='Georgia,serif' font-size='20'>Ma Su</text></svg>", 400)
    assert a == b and a[:8] == b"\x89PNG\r\n\x1a\n"


def test_image_tool_is_marked_for_the_form_and_registered():
    assert api_tools.render_chart_image.image_output is True
    assert "render_chart_image" in {f.__name__ for f in api_tools.TOOLS}


def test_over_mcp_returns_one_image_block_and_no_file_link():
    """Through a real MCP client: an image/png block, no 'Image URL' text pointing at a file on the server, and a failed
    call comes back as an error with the message."""
    import asyncio
    import base64
    import socket
    import subprocess
    import time

    from mcp import ClientSession
    from mcp.client.streamable_http import streamablehttp_client

    root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    env = dict(os.environ, PYTHONPATH=root, SYSTEM="spaces", SPACE_ID="dev2180/vedic-mcp-space")
    p = subprocess.Popen([sys.executable, "-c", f"from vedic_mcp.app import main; main(local=True, port={port})"],
                         env=env, cwd=root, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    async def go():
        async with streamablehttp_client(f"http://127.0.0.1:{port}/gradio_api/mcp/") as (r, w, _):
            async with ClientSession(r, w) as c:
                await c.initialize()
                args = {**BIRTH, "chart": "D9", "when_iso": WHEN}
                ok = await c.call_tool("render_chart_image", args)
                bad = await c.call_tool("render_chart_image", {**args, "chart": "D1,D9"})
                return ok, bad
    try:
        for _ in range(120):
            try:
                socket.create_connection(("127.0.0.1", port), 1).close()
                break
            except OSError:
                time.sleep(1)
        ok, bad = asyncio.run(go())
    finally:
        p.terminate()
        p.wait(10)
    assert not ok.isError and [b.type for b in ok.content] == ["image"], [(b.type, getattr(b, "text", "")) for b in ok.content]
    assert ok.content[0].mimeType == "image/png" and base64.b64decode(ok.content[0].data)[:8] == b"\x89PNG\r\n\x1a\n"
    assert bad.isError and "ONE chart" in bad.content[0].text
