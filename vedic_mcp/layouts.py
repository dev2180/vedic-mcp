"""layouts.py - one source of truth for how a Vedic chart is laid out, in every style.

Styles:  north  (diamond, houses fixed, signs rotate)
         south  (4x4 frame, signs fixed, houses rotate)
         wheel  (circle, houses fixed anticlockwise from the left, signs rotate)

geometry(style) gives plain data (canvas, cells as SVG path strings, anchor points, capacities) so an AI client can
draw its own chart; svg() draws a clean one from the same data; the animation page reads the same geometry.
A "cell" is a house in north/wheel and a sign in south: cell_key() maps a sign + lagna to the right cell.
"""
from __future__ import annotations

import html
import math

STYLES = ("north", "south", "wheel")
SIGNS = ["Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo", "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces"]
SIGN3 = [s[:3] for s in SIGNS]
GOLD, DIM, INK = "#e8c872", "rgba(232,200,114,.55)", "#e9ecff"

# ---------------------------------------------------------------------------------------------- north
_NORTH = {
    1: ([(200, 0), (300, 100), (200, 200), (100, 100)], (200, 64), (200, 186), 3),
    2: ([(0, 0), (200, 0), (100, 100)], (100, 30), (100, 84), 3),
    3: ([(0, 0), (100, 100), (0, 200)], (30, 100), (84, 104), 2),
    4: ([(0, 200), (100, 100), (200, 200), (100, 300)], (64, 200), (116, 205), 3),
    5: ([(0, 200), (100, 300), (0, 400)], (30, 300), (84, 304), 2),
    6: ([(0, 400), (100, 300), (200, 400)], (100, 370), (100, 322), 3),
    7: ([(200, 400), (100, 300), (200, 200), (300, 300)], (200, 336), (200, 222), 3),
    8: ([(200, 400), (300, 300), (400, 400)], (300, 370), (300, 322), 3),
    9: ([(400, 400), (300, 300), (400, 200)], (370, 300), (316, 304), 2),
    10: ([(400, 200), (300, 300), (200, 200), (300, 100)], (336, 200), (284, 205), 3),
    11: ([(400, 200), (300, 100), (400, 0)], (370, 100), (316, 104), 2),
    12: ([(400, 0), (300, 100), (200, 0)], (300, 30), (300, 84), 3),
}


def _poly(pts) -> str:
    return "M" + " L".join(f"{x:g},{y:g}" for x, y in pts) + " Z"


def _north() -> dict:
    cells = {str(h): {"house": h, "d": _poly(p), "text_at": list(t), "label_at": list(l), "cap": c}
             for h, (p, t, l, c) in _NORTH.items()}
    return {"style": "north", "canvas": [400, 400], "cell_kind": "house", "cells": cells,
            "frame": [{"rect": [0, 0, 400, 400]}],
            "rule": "house h shows sign ((lagna_sign + h - 1) % 12) + 1; house 1 is the top kite, others follow anticlockwise"}


# ---------------------------------------------------------------------------------------------- south
_SOUTH_CELL = {11: (0, 0), 0: (1, 0), 1: (2, 0), 2: (3, 0), 3: (3, 1), 4: (3, 2), 5: (3, 3),
               6: (2, 3), 7: (1, 3), 8: (0, 3), 9: (0, 2), 10: (0, 1)}


def _south() -> dict:
    cells = {}
    for s, (c, r) in _SOUTH_CELL.items():
        x, y = c * 100, r * 100
        cells[str(s)] = {"sign": s, "d": _poly([(x, y), (x + 100, y), (x + 100, y + 100), (x, y + 100)]),
                         "text_at": [x + 50, y + 58], "label_at": [x + 17, y + 13], "cap": 3, "origin": [x, y]}
    return {"style": "south", "canvas": [400, 400], "cell_kind": "sign", "cells": cells,
            "frame": [{"rect": [0, 0, 400, 400]}],
            "rule": "each cell is a fixed sign: Pisces top-left, Aries next, then clockwise; the lagna sign's cell is house 1 and houses count clockwise from it"}


# ---------------------------------------------------------------------------------------------- wheel
CX = CY = 200
R_OUT, R_IN = 190, 66


def _pt(r: float, a: float) -> tuple[float, float]:
    return CX + r * math.cos(math.radians(a)), CY + r * math.sin(math.radians(a))


def _sector(a1: float, a2: float) -> str:
    x1, y1 = _pt(R_OUT, a1)
    x2, y2 = _pt(R_OUT, a2)
    x3, y3 = _pt(R_IN, a2)
    x4, y4 = _pt(R_IN, a1)
    return (f"M{x1:.1f},{y1:.1f} A{R_OUT},{R_OUT} 0 0 0 {x2:.1f},{y2:.1f} L{x3:.1f},{y3:.1f} "
            f"A{R_IN},{R_IN} 0 0 1 {x4:.1f},{y4:.1f} Z")


def _wheel() -> dict:
    cells = {}
    for h in range(1, 13):
        a1, a2 = 180 - (h - 1) * 30, 180 - h * 30          # screen angles; house 1 sits just below the left horizon
        mid = (a1 + a2) / 2
        tx, ty = _pt(R_IN + (R_OUT - R_IN) * 0.42, mid)
        lx, ly = _pt(R_OUT - 11, mid)
        cells[str(h)] = {"house": h, "d": _sector(a1, a2), "text_at": [round(tx, 1), round(ty, 1)],
                         "label_at": [round(lx, 1), round(ly, 1)], "cap": 3}
    return {"style": "wheel", "canvas": [400, 400], "cell_kind": "house", "cells": cells,
            "frame": [{"circle": [CX, CY, R_IN]}],
            "rule": "house 1 starts at the left horizon and houses run anticlockwise; the outer label of each sector is its sign"}


_BUILD = {"north": _north, "south": _south, "wheel": _wheel}
_CACHE: dict = {}


def geometry(style: str = "north") -> dict:
    if style not in STYLES:
        raise ValueError(f"style must be one of {', '.join(STYLES)}")
    if style not in _CACHE:
        _CACHE[style] = _BUILD[style]()
    return _CACHE[style]


def all_geometry() -> dict:
    return {s: geometry(s) for s in STYLES}


def cell_key(style: str, lagna_sign: int, sign_index: int) -> str:
    """Which cell shows this sign, given the chart's lagna sign (0-11)."""
    if geometry(style)["cell_kind"] == "sign":
        return str(sign_index % 12)
    return str((sign_index - lagna_sign) % 12 + 1)


def sign_of_cell(style: str, lagna_sign: int, key: str) -> int:
    g = geometry(style)
    return int(key) if g["cell_kind"] == "sign" else (lagna_sign + int(key) - 1) % 12


def house_of_sign(lagna_sign: int, sign_index: int) -> int:
    return (sign_index - lagna_sign) % 12 + 1


# ---------------------------------------------------------------------------------------------- svg
def _lines(items: list, cap: int) -> list:
    """Pack short items side by side, give long ones (with nakshatra text) a row of their own."""
    rows, cur = [], []
    for it in items:
        if len(it["t"]) > 5:
            if cur:
                rows.append(cur)
                cur = []
            rows.append([it])
        else:
            cur.append(it)
            if len(cur) >= cap:
                rows.append(cur)
                cur = []
    if cur:
        rows.append(cur)
    return rows


def svg(style: str, lagna_sign: int, items_by_sign: dict, title: str = "", subtitle: str = "",
        lines: list | None = None, show_signs: bool = True, show_house_numbers: bool = True) -> str:
    """Clean chart. items_by_sign: sign_index -> [{"t": "Ju", "c": "#hex", "b": bold, "r": retrograde}].
    lines: optional [{"from": sign, "to": sign, "c": "#hex"}] drawn behind the text (off by default)."""
    g = geometry(style)
    aria = html.escape(title or f"{style} chart")
    out = [f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='-6 -44 412 450' width='100%' role='img' "
           f"aria-label='{aria}' font-family='Georgia,serif'>",
           "<rect x='-6' y='-44' width='412' height='450' rx='14' fill='#0b1030'/>"]
    for key, c in g["cells"].items():
        sign = sign_of_cell(style, lagna_sign, key)
        is_lagna = (sign == lagna_sign)
        fill = "rgba(232,200,114,.14)" if is_lagna else ("rgba(255,255,255,.035)" if sign % 2 == 0 else "rgba(255,255,255,.012)")
        out.append(f"<path d='{c['d']}' fill='{fill}' stroke='{DIM}' stroke-width='1.2' stroke-linejoin='round'/>")
        if style == "south" and is_lagna:
            ox, oy = c["origin"]
            out.append(f"<path d='M{ox + 2},{oy + 22} L{ox + 22},{oy + 2}' stroke='{GOLD}' stroke-width='2'/>")
    for f in g["frame"]:
        if "rect" in f:
            x, y, w, h = f["rect"]
            out.append(f"<rect x='{x}' y='{y}' width='{w}' height='{h}' fill='none' stroke='{GOLD}' stroke-width='1.8' rx='2'/>")
        if "circle" in f:
            x, y, r = f["circle"]
            out.append(f"<circle cx='{x}' cy='{y}' r='{r}' fill='#0b1030' stroke='{DIM}' stroke-width='1.2'/>")
    if title:
        out.append(f"<text x='200' y='-24' text-anchor='middle' font-size='16' fill='{GOLD}'>{html.escape(title)}</text>")
        if subtitle:
            out.append(f"<text x='200' y='-8' text-anchor='middle' font-size='10.5' fill='#8d94bf'>{html.escape(subtitle)}</text>")
    # optional lines first so text sits on top
    for ln in lines or []:
        a = g["cells"].get(cell_key(style, lagna_sign, ln["from"]))
        b = g["cells"].get(cell_key(style, lagna_sign, ln["to"]))
        if a and b:
            out.append(f"<line x1='{a['text_at'][0]}' y1='{a['text_at'][1]}' x2='{b['text_at'][0]}' y2='{b['text_at'][1]}' "
                       f"stroke='{ln.get('c', GOLD)}' stroke-width='1.3' stroke-opacity='.55'/>"
                       f"<circle cx='{b['text_at'][0]}' cy='{b['text_at'][1]}' r='3.2' fill='{ln.get('c', GOLD)}' fill-opacity='.8'/>")
    for key, c in g["cells"].items():
        sign = sign_of_cell(style, lagna_sign, key)
        lx, ly = c["label_at"]
        label = []
        if show_house_numbers and style != "north":
            label.append(str(house_of_sign(lagna_sign, sign)))
        if show_signs:
            label.append(str(sign + 1) if style == "north" else SIGN3[sign])
        if label:
            txt = " · ".join(label) if style != "north" else label[-1]
            out.append(f"<text x='{lx}' y='{ly}' text-anchor='middle' dominant-baseline='middle' font-size='10.5' fill='rgba(232,200,114,.75)'>{html.escape(txt)}</text>")
        rows = _lines(items_by_sign.get(sign, []), c["cap"])
        tx, ty = c["text_at"]
        crowded = len(rows) > 3
        lh = 13.5 if crowded else 16
        fs = 11.5 if crowded else 13
        if len(rows) > 1 and (len(rows) - 1) * lh > 44:   # a very crowded cell: shrink so every line stays inside it
            lh = 44 / (len(rows) - 1)
            fs = max(6.5, min(fs, lh * 1.05))
        for i, row in enumerate(rows):
            y = ty + (i - (len(rows) - 1) / 2) * lh
            spans = []
            for k, it in enumerate(row):
                w = "700" if it.get("b") else "400"
                dec = " text-decoration='underline'" if it.get("u") else ""
                dx = " dx='5'" if k else ""
                rr = f"<tspan font-size='8' dy='-5' font-weight='700'>R</tspan><tspan dy='5'></tspan>" if it.get("r") else ""
                spans.append(f"<tspan{dx} fill='{it.get('c', INK)}' font-weight='{w}'{dec}>{html.escape(it['t'])}{rr}</tspan>")
            out.append(f"<text x='{tx}' y='{y:.1f}' text-anchor='middle' dominant-baseline='middle' font-size='{fs}'>{''.join(spans)}</text>")
    if style == "north":
        out.append(f"<text x='200' y='-0.5' text-anchor='middle' font-size='8' fill='{GOLD}' opacity='.7'>ASC</text>")
    out.append("</svg>")
    return "".join(out)
