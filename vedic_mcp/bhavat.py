"""bhavat.py - bhavat bhavam: "the house from the house".

The Nth house counted from the Nth house is house 2N-1 from the lagna (7th from the 7th is the 1st, 10th from the 10th is
the 7th). It is read as a second layer on a house's matters. This module only computes the facts: signs, lords, occupants.
Rotating a drawn chart is chartkit's `reference` ("house:N" or "bhavat:N").
"""
from __future__ import annotations

from vedic_mcp import chartkit
from vedic_mcp import divisional as dv
from vedic_mcp.engine import SIGN_LORD
from vedic_mcp.layouts import SIGNS

PLANETS = chartkit.ORDER


def analyze(chart: dict, house: int = 0, chart_name: str = "D1") -> dict:
    nums = dv.parse_charts(chart_name or "D1")
    if len(nums) != 1:
        raise ValueError('chart must be one chart such as "D1" or "D9"')
    n = nums[0]
    if house and not 1 <= int(house) <= 12:
        raise ValueError("house must be 1 to 12, or 0 for all twelve")
    sign = lambda lon: dv.amsa(lon, n)["sign_index"]  # noqa: E731
    lag = sign(chart["lagna"]["longitude"])
    where = {p: sign(chart["planets"][p]["longitude"]) for p in PLANETS}                # planet -> sign index
    house_of = {p: (s - lag) % 12 + 1 for p, s in where.items()}                         # planet -> house from lagna
    at = lambda h: [p for p in PLANETS if house_of[p] == h]  # noqa: E731
    rows = []
    for N in ([int(house)] if house else range(1, 13)):
        B = (2 * N - 2) % 12 + 1
        sN, sB = (lag + N - 1) % 12, (lag + B - 1) % 12
        lord = SIGN_LORD[sB]
        row = {"house": N, "signifies": chartkit.HOUSE_SENSE[N], "sign": SIGNS[sN], "occupants": at(N),
               "bhavat_bhavam": {"house": B, "sign": SIGNS[sB], "lord": lord, "lord_in_house": house_of[lord],
                                 "lord_in_sign": SIGNS[where[lord]], "occupants": at(B)},
               "draw_it": f'show_chart(reference="house:{N}") draws the chart from house {N}; reference="bhavat:{N}" from house {B}'}
        if house:
            row["planets_counted_from_this_house"] = [{"planet": p, "house": (house_of[p] - N) % 12 + 1} for p in PLANETS]
        rows.append(row)
    return {"chart": f"D{n}", "lagna": SIGNS[lag], "houses": rows,
            "rule": "bhavat bhavam of house N = the Nth house counted from house N = house (2N-1) from the lagna, wrapping past 12",
            "how_to_read": ("Judge a house's matters twice: from the house itself, then from the house it points to. Look at the "
                            "sign, its lord and where the lord sits, and the occupants of both houses. The calculation is "
                            "exact; how much weight it carries is a matter of tradition and judgment.")}
