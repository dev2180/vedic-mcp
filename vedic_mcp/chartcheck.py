"""chartcheck.py - logic checks that run before a chart is returned.

A wrong chart is worse than no chart, so every check raises ChartCheckError (a ValueError) and the tool then
returns an error with the reasons instead of an SVG. The checks work in layers:

  1. input     - every planet has a finite longitude in 0-360, all nine are present, the nodes are opposite
  2. mapping   - each placement's sign and house agree with an independent calculation (D1, D9, D10 are re-derived here
                 from first principles, not through divisional.py) and house = (sign - reference sign) % 12 + 1
  3. cells     - the layout's anchors sit inside their own cells, and cell <-> sign <-> house is one-to-one and consistent
  4. drawing   - the finished SVG is read back: every planet and every house/sign label is found inside the cell the data says
"""
from __future__ import annotations

import math
import re
from collections import Counter

from vedic_mcp import layouts

PLANETS = ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu")
ABBR2 = {"Sun": "Su", "Moon": "Mo", "Mars": "Ma", "Mercury": "Me", "Jupiter": "Ju", "Venus": "Ve", "Saturn": "Sa",
         "Rahu": "Ra", "Ketu": "Ke"}


class ChartCheckError(ValueError):
    def __init__(self, problems: list[str]):
        self.problems = list(problems)
        shown = "; ".join(self.problems[:6]) + (f"; +{len(self.problems) - 6} more" if len(self.problems) > 6 else "")
        super().__init__(f"chart failed its logic checks, so no picture was produced: {shown}")


# ------------------------------------------------------------------ 1. input
def _lon_problem(label: str, lon) -> str | None:
    if not isinstance(lon, (int, float)) or isinstance(lon, bool) or not math.isfinite(lon):
        return f"{label} longitude is not a finite number ({lon!r})"
    if not 0 <= lon < 360:
        return f"{label} longitude {lon} is outside 0-360"
    return None


def check_input(chart: dict, planets: tuple | list = PLANETS) -> None:
    probs = []
    N = chart.get("planets") or {}
    for p in planets:
        if p not in N:
            probs.append(f"{p} is missing from the calculated chart")
            continue
        m = _lon_problem(p, N[p].get("longitude"))
        if m:
            probs.append(m)
    lag = (chart.get("lagna") or {}).get("longitude")
    m = _lon_problem("lagna", lag)
    if m:
        probs.append(m)
    if not probs and "Rahu" in N and "Ketu" in N:
        gap = abs((N["Rahu"]["longitude"] - N["Ketu"]["longitude"]) % 360 - 180)
        if gap > 1e-3:
            probs.append(f"Rahu and Ketu are not opposite (off by {gap:.4f} degrees)")
    if probs:
        raise ChartCheckError(probs)


# ------------------------------------------------------------------ 2. mapping
def reference_sign(lon: float, n: int) -> int | None:
    """Independent sign for D1, D9 and D10 (None for charts this module does not re-derive)."""
    lon %= 360
    s = int(lon // 30)
    d = lon - s * 30
    if n == 1:
        return s
    if n in (9, 10):
        k = min(int(d / (30 / n) + 1e-12), n - 1)
        if n == 9:   # movable: same sign, fixed: 9th from it, dual: 5th from it
            start = s + (0, 8, 4)[s % 3]
        else:        # odd sign: same sign, even sign: 9th from it
            start = s if s % 2 == 0 else s + 8
        return (start + k) % 12
    return None


def house_of(base: int, sign: int) -> int:
    return (sign - base) % 12 + 1


def check_rows(base: int, rows: list[dict], n_v: int) -> None:
    probs = []
    if not 0 <= base <= 11:
        raise ChartCheckError([f"reference sign index {base} is not 0-11"])
    for r in rows:
        tag = f"D{n_v} {r.get('set', '')} {r.get('planet')}"
        s = r.get("sign_index")
        if r.get("planet") not in PLANETS:
            probs.append(f"{tag}: unknown planet")
        if not isinstance(s, int) or not 0 <= s <= 11:
            probs.append(f"{tag}: sign index {s!r} is not 0-11")
            continue
        m = _lon_problem(tag, r.get("longitude"))
        if m:
            probs.append(m)
        elif (ref := reference_sign(r["longitude"], n_v)) is not None and ref != s:
            probs.append(f"{tag}: drawn in {layouts.SIGNS[s]} but longitude {r['longitude']} gives {layouts.SIGNS[ref]} in D{n_v}")
        if r.get("sign") != layouts.SIGNS[s]:
            probs.append(f"{tag}: sign name {r.get('sign')!r} does not match index {s}")
        if r.get("house") != house_of(base, s):
            probs.append(f"{tag}: house {r.get('house')} but {layouts.SIGNS[s]} is house {house_of(base, s)} "
                         f"with {layouts.SIGNS[base]} as house 1")
    if probs:
        raise ChartCheckError(probs)


# ------------------------------------------------------------------ 3. cells
def _poly_points(d: str) -> list[tuple[float, float]]:
    return [(float(x), float(y)) for x, y in re.findall(r"(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?)", d)]


def _in_poly(x: float, y: float, pts: list) -> bool:
    inside = False
    for i in range(len(pts)):
        (x1, y1), (x2, y2) = pts[i], pts[(i + 1) % len(pts)]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside


def in_cell(style: str, key: str, cell: dict, x: float, y: float) -> bool:
    if style == "wheel":
        dx, dy = x - layouts.CX, y - layouts.CY
        r = math.hypot(dx, dy)
        if not layouts.R_IN <= r <= layouts.R_OUT:
            return False
        ang = math.degrees(math.atan2(dy, dx)) % 360
        h = int(key)
        a1 = (180 - (h - 1) * 30) % 360
        return (a1 - ang) % 360 <= 30
    return _in_poly(x, y, _poly_points(cell["d"]))


def check_cells(style: str, base: int) -> None:
    g = layouts.geometry(style)
    probs = []
    signs = []
    for key, c in g["cells"].items():
        sign = layouts.sign_of_cell(style, base, key)
        signs.append(sign)
        for what in ("text_at", "label_at"):
            x, y = c[what]
            if not in_cell(style, key, c, x, y):
                probs.append(f"{style}: {what} of cell {key} lies outside that cell")
        if layouts.cell_key(style, base, sign) != key:
            probs.append(f"{style}: cell {key} and sign {layouts.SIGNS[sign]} do not round-trip")
        if g["cell_kind"] == "house" and int(key) != house_of(base, sign):
            probs.append(f"{style}: cell {key} shows {layouts.SIGNS[sign]} which is house {house_of(base, sign)}")
    if sorted(signs) != list(range(12)):
        probs.append(f"{style}: the 12 cells do not show 12 different signs")
    if style == "south" and layouts.cell_key("south", base, base) != str(base):
        probs.append("south: the lagna sign is not in its own fixed cell")
    if probs:
        raise ChartCheckError(probs)


# ------------------------------------------------------------------ 4. drawing
_TEXT = re.compile(r"<text x='(-?[\d.]+)' y='(-?[\d.]+)'[^>]*>(.*?)</text>", re.S)
_R = re.compile(r"<tspan font-size='8'[^>]*>R</tspan><tspan dy='5'></tspan>")
_SPAN = re.compile(r"<tspan[^>]*>([^<]*)</tspan>")


def check_svg(style: str, base: int, rows: list[dict], svg: str) -> None:
    g = layouts.geometry(style)
    probs = []
    cells = g["cells"]
    seen_planets: dict[str, Counter] = {k: Counter() for k in cells}
    seen_label: dict[str, str] = {}
    for x, y, body in (( float(a), float(b), c) for a, b, c in _TEXT.findall(svg)):
        if x == 200 and y in (-24, -8, -0.5):
            continue  # title, subtitle and the ASC caption sit at these fixed spots
        owner = next((k for k, c in cells.items() if in_cell(style, k, c, x, y)), None)
        if "<tspan" in body:
            names = [t.strip()[:2] for t in _SPAN.findall(_R.sub("", body))]
            if owner is None:
                probs.append(f"planet text {names} at ({x:g},{y:g}) is outside every cell")
            else:
                seen_planets[owner].update(names)
        else:
            if owner is None:
                probs.append(f"label {body!r} at ({x:g},{y:g}) is outside every cell")
            else:
                seen_label[owner] = body
    want: dict[str, Counter] = {k: Counter() for k in cells}
    for r in rows:
        want[layouts.cell_key(style, base, r["sign_index"])][ABBR2[r["planet"]]] += 1
    for k in cells:
        if seen_planets[k] != want[k]:
            probs.append(f"{style} cell {k} ({layouts.SIGNS[layouts.sign_of_cell(style, base, k)]}) shows "
                         f"{dict(seen_planets[k])} but the data says {dict(want[k])}")
        sign = layouts.sign_of_cell(style, base, k)
        exp = str(sign + 1) if style == "north" else f"{house_of(base, sign)} · {layouts.SIGN3[sign]}"
        if seen_label.get(k) != exp:
            probs.append(f"{style} cell {k} is labelled {seen_label.get(k)!r}, expected {exp!r}")
    if probs:
        raise ChartCheckError(probs)


def verify(style: str, base: int, n_v: int, rows: list[dict], svg: str) -> None:
    """Run the mapping, cell and drawing checks for one finished chart."""
    check_rows(base, rows, n_v)
    check_cells(style, base)
    check_svg(style, base, rows, svg)
