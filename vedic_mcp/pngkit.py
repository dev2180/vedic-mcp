"""SVG to PNG on the server.

Fonts are bundled (DejaVu Serif, see fonts/LICENSE-DejaVu.txt) and system fonts are ignored, so a chart looks the same on
every machine, including a bare container with no fonts installed.
"""
from __future__ import annotations

import io
import os

FONT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")
FONT_FILES = [os.path.join(FONT_DIR, n) for n in ("DejaVuSerif.ttf", "DejaVuSerif-Bold.ttf")]
FAMILY = "DejaVu Serif"
MIN_WIDTH, MAX_WIDTH, DEFAULT_WIDTH = 400, 1600, 900


def clamp_width(width) -> int:
    try:
        w = int(width)
    except (TypeError, ValueError):
        return DEFAULT_WIDTH
    return max(MIN_WIDTH, min(MAX_WIDTH, w)) if w else DEFAULT_WIDTH


def to_png(svg: str, width=DEFAULT_WIDTH) -> bytes:
    """PNG bytes for an SVG string, `width` pixels wide (kept between 400 and 1600)."""
    import resvg_py
    missing = [f for f in FONT_FILES if not os.path.exists(f)]
    if missing:
        raise RuntimeError("bundled chart font is missing; the server install is incomplete")
    return bytes(resvg_py.svg_to_bytes(svg_string=svg, width=clamp_width(width), skip_system_fonts=True,
                                       font_files=FONT_FILES, font_family=FAMILY, serif_family=FAMILY,
                                       sans_serif_family=FAMILY))


def to_image(svg: str, width=DEFAULT_WIDTH):
    """The same picture as a PIL image, which is what Gradio turns into an image block for MCP clients."""
    from PIL import Image
    img = Image.open(io.BytesIO(to_png(svg, width)))
    img.load()
    return img
