"""divisional.py - varga (divisional) charts D1..D60 by the Parashara (BPHS) rules.

Pure functions, no I/O. A longitude (sidereal degrees 0..360) goes in; the divisional sign,
the amsa number and the position inside that amsa come out.

Conventions (all exposed to callers through CONVENTIONS, never silently changed):
  D2  Hora       odd signs: first half Leo (Sun) then Cancer (Moon); even signs reversed
  D3  Drekkana   1st/5th/9th from the sign
  D4  Chaturthamsa  1st/4th/7th/10th from the sign
  D5  Panchamsa  odd: Ar,Aq,Sg,Ge,Li  even: Ta,Vi,Pi,Cp,Sc
  D6  Shashthamsa odd signs start Aries, even signs start Libra
  D7  Saptamsa   odd start same sign, even start 7th from it
  D8  Ashtamsa   movable start Aries, fixed Sagittarius, dual Leo
  D9  Navamsa    movable same sign, fixed 9th, dual 5th
  D10 Dasamsa    odd same sign, even 9th from it
  D12 Dwadasamsa same sign
  D16 Shodasamsa movable Aries, fixed Leo, dual Sagittarius
  D20 Vimsamsa   movable Aries, fixed Sagittarius, dual Leo
  D24 Siddhamsa  odd start Leo, even start Cancer
  D27 Bhamsa     fire Aries, earth Cancer, air Libra, water Capricorn
  D30 Trimsamsa  unequal parts ruled by Mars/Saturn/Jupiter/Mercury/Venus (odd) and reverse (even)
  D40 Khavedamsa odd start Aries, even start Libra
  D45 Akshavedamsa movable Aries, fixed Leo, dual Sagittarius
  D60 Shashtiamsa counted from the sign itself, 30' per part
D11 and the other vargas are not implemented; asking for them is an explicit error.
"""
from __future__ import annotations

SIGNS = ["Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo", "Libra",
         "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces"]
SUPPORTED = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 16, 20, 24, 27, 30, 40, 45, 60]
NAMES = {1: "Rasi", 2: "Hora", 3: "Drekkana", 4: "Chaturthamsa", 5: "Panchamsa", 6: "Shashthamsa",
         7: "Saptamsa", 8: "Ashtamsa", 9: "Navamsa", 10: "Dasamsa", 12: "Dwadasamsa", 16: "Shodasamsa",
         20: "Vimsamsa", 24: "Siddhamsa", 27: "Bhamsa", 30: "Trimsamsa", 40: "Khavedamsa",
         45: "Akshavedamsa", 60: "Shashtiamsa"}
TOPIC = {1: "body, overall life", 2: "wealth", 3: "siblings, courage", 4: "property, fortune",
         5: "fame, power", 6: "health, debts", 7: "children", 8: "longevity, obstacles",
         9: "marriage, dharma", 10: "career", 12: "parents", 16: "vehicles, comforts",
         20: "spiritual practice", 24: "education", 27: "strengths, general vitality",
         30: "misfortunes, evils", 40: "maternal legacy", 45: "paternal legacy, character",
         60: "past-life karma, fine detail"}

CONVENTIONS = {
    "scheme": "Parashara (BPHS)",
    "d2_hora": "Parashara Sun/Moon hora (Leo/Cancer), not the Parivritti-even/odd cyclic variant",
    "d30": "Trimsamsa Mars 5, Saturn 5, Jupiter 8, Mercury 7, Venus 5 (odd signs); reverse for even signs",
    "d60": "counted from the sign itself in 30-minute parts",
    "not_implemented": "D11 and vargas above D60",
    "divisional_lagna": "the divisional sign of the natal lagna longitude, same rule as the planets",
    "houses": "whole-sign from the divisional lagna",
}

_MOVABLE, _FIXED = {0, 3, 6, 9}, {1, 4, 7, 10}
_ODD_D5, _EVEN_D5 = [0, 10, 8, 2, 6], [1, 5, 11, 9, 7]
# D30: (upper bound in degrees, sign) for odd signs / even signs
_D30_ODD = [(5, 0), (10, 10), (18, 8), (25, 2), (30, 6)]
_D30_EVEN = [(5, 1), (12, 5), (20, 11), (25, 9), (30, 7)]
_D30_LORD = {0: "Mars", 10: "Saturn", 8: "Jupiter", 2: "Mercury", 6: "Venus",
             1: "Venus", 5: "Mercury", 11: "Jupiter", 9: "Saturn", 7: "Mars"}


def _is_odd(sign: int) -> bool:
    return sign % 2 == 0  # Aries (index 0) is the first, odd, sign


def _modality_start(sign: int, movable: int, fixed: int, dual: int) -> int:
    return movable if sign in _MOVABLE else fixed if sign in _FIXED else dual


def amsa(longitude: float, n: int) -> dict:
    """Divisional placement of one longitude in Dn.

    Returns sign_index, amsa (1-based part number inside the natal sign), and
    position_in_amsa (0..1, how far through that part the longitude sits).
    """
    if n not in SUPPORTED:
        raise ValueError(f"D{n} is not implemented; supported: " + ", ".join(f"D{x}" for x in SUPPORTED))
    lon = longitude % 360
    s = int(lon // 30)
    d = lon - s * 30
    if n == 30:
        table = _D30_ODD if _is_odd(s) else _D30_EVEN
        lo = 0.0
        for k, (hi, sign) in enumerate(table):
            if d < hi or k == len(table) - 1:
                return {"sign_index": sign, "amsa": k + 1, "position_in_amsa": round((d - lo) / (hi - lo), 6),
                        "ruler": _D30_LORD[sign]}
            lo = hi
    size = 30 / n
    k = min(int(d / size + 1e-12), n - 1)
    frac = (d - k * size) / size
    odd = _is_odd(s)
    if n == 1:
        sign = s
    elif n == 2:
        sign = (4, 3)[k] if odd else (3, 4)[k]
    elif n == 3:
        sign = (s + 4 * k) % 12
    elif n == 4:
        sign = (s + 3 * k) % 12
    elif n == 5:
        sign = (_ODD_D5 if odd else _EVEN_D5)[k]
    elif n == 6:
        sign = ((0 if odd else 6) + k) % 12
    elif n == 7:
        sign = ((s if odd else s + 6) + k) % 12
    elif n == 8:
        sign = (_modality_start(s, 0, 8, 4) + k) % 12
    elif n == 9:
        sign = (_modality_start(s, s, s + 8, s + 4) + k) % 12
    elif n == 10:
        sign = ((s if odd else s + 8) + k) % 12
    elif n == 12:
        sign = (s + k) % 12
    elif n == 16:
        sign = (_modality_start(s, 0, 4, 8) + k) % 12
    elif n == 20:
        sign = (_modality_start(s, 0, 8, 4) + k) % 12
    elif n == 24:
        sign = ((4 if odd else 3) + k) % 12
    elif n == 27:
        sign = ((0, 3, 6, 9)[s % 4] + k) % 12
    elif n == 40:
        sign = ((0 if odd else 6) + k) % 12
    elif n == 45:
        sign = (_modality_start(s, 0, 4, 8) + k) % 12
    else:  # 60
        sign = (s + k) % 12
    return {"sign_index": sign, "amsa": k + 1, "position_in_amsa": round(frac, 6)}


def div_longitude(longitude: float, n: int) -> float:
    """Longitude (0..360) of the point inside the divisional sign, for nakshatra work (D1, D9...)."""
    a = amsa(longitude, n)
    return a["sign_index"] * 30 + a["position_in_amsa"] * 30


def parse_charts(spec) -> list[int]:
    """'D1,D9,D10' / 'all' / 'priority' / [1, 9] -> sorted list of factors. Explicit errors."""
    if isinstance(spec, (list, tuple)):
        items = [str(x) for x in spec]
    else:
        text = str(spec or "").strip().lower()
        if text in ("", "default"):
            return [1, 9, 10]
        if text == "all":
            return list(SUPPORTED)
        if text == "priority":
            return [1, 2, 3, 4, 7, 9, 10, 12, 16, 20, 24, 27, 30, 40, 45, 60]
        items = [x for x in text.replace(";", ",").replace(" ", ",").split(",") if x]
    out = []
    for it in items:
        it = it.strip().lower().lstrip("d")
        if not it.isdigit():
            raise ValueError(f"cannot read chart '{it}': use names like D9, a list, 'priority' or 'all'")
        n = int(it)
        if n not in SUPPORTED:
            raise ValueError(f"D{n} is not implemented; supported: " + ", ".join(f"D{x}" for x in SUPPORTED))
        if n not in out:
            out.append(n)
    return sorted(out)
