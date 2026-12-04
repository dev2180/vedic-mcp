"""vmap.py - turn a very long transcript into a navigable map (chapters, sub-sections, search, time ranges).

Pure text processing, no network. A 5-hour video is ~270k characters: too much to hand to an AI at once, so the
tool returns a MAP first (chapters from the description, ascendant/sign sub-sections found in the text, estimated
timestamps) and then serves only the slices that are asked for or that match the user's chart.

Timing quality is reported honestly in map["timing"]:
  markers               transcript carried [mm:ss] markers, times are interpolated between them
  chapters_interpolated chapter start times from the description were located in the text, times interpolated
  proportional          no timing at all, time assumed proportional to character position (rough)
"""
from __future__ import annotations

import re
from bisect import bisect_right
from collections import Counter

SIGNS = ["Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo", "Libra", "Scorpio", "Sagittarius", "Capricorn",
         "Aquarius", "Pisces"]
PLANETS = ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu"]
ORD_WORDS = ["first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth",
             "eleventh", "twelfth"]
_MARK = re.compile(r"\[(\d+:\d\d(?::\d\d)?)\]\s*")
_CH = re.compile(r"^\s*(\d+:\d\d(?::\d\d)?)\s+(.+?)\s*$", re.M)
STOP = set("the a an and or of to in on for is it that this you your are as with be by at from but not what which have has "
           "will can so if then there their they them its it's we our when how why do does just also more very about into "
           "than too out up one like get got see here now let's lets for".split())


def to_seconds(stamp: str) -> int:
    parts = [int(x) for x in stamp.split(":")]
    s = 0
    for p in parts:
        s = s * 60 + p
    return s


def stamp(sec: float) -> str:
    sec = int(max(0, sec))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}"


def parse_chapters(description: str) -> list:
    """Chapter lines like '0:25:45 Venus in the 2nd House' (needs at least two, the first at 0:00)."""
    rows = [(to_seconds(a), b.strip()) for a, b in _CH.findall(description or "")]
    rows = [r for r in rows if r[1]]
    rows.sort(key=lambda r: r[0])
    return [{"start_s": s, "title": t} for s, t in rows] if len(rows) >= 2 and rows[0][0] == 0 else []


def strip_markers(text: str):
    """Remove [mm:ss] markers, returning (clean_text, [(char_pos, seconds)])."""
    anchors, out, last = [], [], 0
    for m in _MARK.finditer(text):
        out.append(text[last:m.start()])
        pos = sum(len(x) for x in out)
        anchors.append((pos, to_seconds(m.group(1))))
        last = m.end()
    out.append(text[last:])
    clean = re.sub(r"\s*\n\s*", " ", "".join(out)).strip() if anchors else re.sub(r"\s*\n\s*", " ", text).strip()
    if anchors:                                     # positions were computed before whitespace collapsing: recompute
        anchors, pos, last, out = [], 0, 0, []
        buf = []
        for m in _MARK.finditer(text):
            seg = re.sub(r"\s+", " ", text[last:m.start()])
            buf.append(seg)
            pos = len("".join(buf))
            anchors.append((pos, to_seconds(m.group(1))))
            last = m.end()
        buf.append(re.sub(r"\s+", " ", text[last:]))
        clean = "".join(buf).strip()
    return clean, anchors


def _ord_pattern(title: str):
    """Regex for a chapter title that tolerates 2nd/second and loose punctuation."""
    toks = re.findall(r"[A-Za-z0-9]+", title)
    parts = []
    for t in toks:
        m = re.fullmatch(r"(\d+)(st|nd|rd|th)", t.lower())
        if m and 1 <= int(m.group(1)) <= 12:
            n = int(m.group(1))
            parts.append(rf"(?:{n}(?:st|nd|rd|th)|{ORD_WORDS[n - 1]})")
        else:
            parts.append(re.escape(t))
    return re.compile(r"\W+".join(parts), re.I) if parts else None


def _interp(anchors, x, lo=0):
    """Piecewise-linear lookup in sorted (x, y) anchors."""
    xs = [a[0] for a in anchors]
    i = bisect_right(xs, x)
    if i <= 0:
        return anchors[0][1]
    if i >= len(anchors):
        return anchors[-1][1]
    (x0, y0), (x1, y1) = anchors[i - 1], anchors[i]
    return y0 if x1 == x0 else y0 + (y1 - y0) * (x - x0) / (x1 - x0)


def _locate_chapters(clean: str, chapters: list, duration: float) -> list:
    n = len(clean)
    pos = [0]
    for k in range(1, len(chapters)):
        exp = int(chapters[k]["start_s"] / duration * n)
        w = max(2000, int(n * 0.05))
        rx = _ord_pattern(chapters[k]["title"])
        cands = [m.start() for m in rx.finditer(clean) if abs(m.start() - exp) < w] if rx else []
        if not cands and rx:                         # looser: drop the leading words, keep the last three tokens
            toks = re.findall(r"[A-Za-z0-9]+", chapters[k]["title"])[-3:]
            rx2 = re.compile(r"\W+".join(re.escape(t) for t in toks), re.I)
            cands = [m.start() for m in rx2.finditer(clean) if abs(m.start() - exp) < w]
        p = min(cands, key=lambda x: abs(x - exp)) if cands else exp
        pos.append(max(p, pos[-1] + 1))
    return pos


def _sub_sections(clean: str, a: int, b: int) -> list:
    """Sign-named sub-sections ('Libra ascendant ...') in chapter [a,b): first occurrence after the previous one."""
    seg = clean[a:b]
    m0 = re.search(r"find yours|Starting with Aries", seg)
    last = m0.start() if m0 else 0
    out = []
    for s in SIGNS:
        m = re.compile(rf"\b{s}\s+ascendant\b", re.I).search(seg, last)
        if not m:
            return out if len(out) >= 6 else []     # a partial list is more confusing than none
        out.append({"name": f"{s} ascendant", "sign": s, "char_start": a + m.start()})
        last = m.start() + 1
    return out


def top_terms(text: str, n: int = 8) -> list:
    c = Counter(w for w in re.findall(r"[a-z][a-z'-]{3,}", text.lower()) if w not in STOP)
    return [w for w, _ in c.most_common(n)]


def build(text: str, description: str = "", duration_s: float | None = None, block_chars: int = 4000) -> dict:
    clean, anchors = strip_markers(text)
    n = len(clean)
    chapters = parse_chapters(description)
    dur = duration_s or (anchors[-1][1] * 1.02 if anchors else (chapters[-1]["start_s"] * 1.1 if chapters else n / 15.0))
    timing = "proportional"
    out_ch = []
    if chapters:
        cpos = _locate_chapters(clean, chapters, dur)
        time_anchors = [(p, c["start_s"]) for p, c in zip(cpos, chapters)] + [(n, dur)]
        timing = "chapters_interpolated"
    else:
        cpos, time_anchors = [], [(0, 0), (n, dur)]
    if anchors:
        time_anchors, timing = sorted(set(anchors + [(n, dur)])), "markers"
    tm = lambda p: _interp(time_anchors, p)
    if chapters:
        bounds = cpos + [n]
        for k, c in enumerate(chapters):
            a, b = bounds[k], bounds[k + 1]
            subs = _sub_sections(clean, a, b)
            for j, s in enumerate(subs):
                s["char_end"] = subs[j + 1]["char_start"] if j + 1 < len(subs) else b
                s["start"], s["start_is_estimate"] = stamp(tm(s["char_start"])), timing != "markers"
            out_ch.append({"n": k, "title": c["title"], "start": stamp(c["start_s"]), "start_s": c["start_s"],
                           "char_start": a, "char_end": b, "chars": b - a,
                           "overview_chars": (subs[0]["char_start"] - a) if subs else None,
                           "sections": subs, "top_terms": top_terms(clean[a:b])})
    blocks = []
    for i in range(0, n, block_chars):
        blocks.append({"char_start": i, "start": stamp(tm(i)), "top_terms": top_terms(clean[i:i + block_chars], 6)})
    return {"total_chars": n, "duration": stamp(dur), "duration_s": int(dur), "timing": timing,
            "chapters": out_ch, "blocks": blocks, "block_chars": block_chars,
            "_clean": clean, "_time_anchors": time_anchors}


def time_to_char(m: dict, seconds: float) -> int:
    inv = [(t, p) for p, t in m["_time_anchors"]]
    return int(_interp(sorted(inv), seconds))


def public(m: dict, include_blocks: bool = False) -> dict:
    out = {k: v for k, v in m.items() if not k.startswith("_") and (include_blocks or k != "blocks")}
    if not m["chapters"]:
        out["note"] = "no chapters in the description: use search, range, or blocks (set include_blocks)"
    return out


def get_slice(m: dict, a: int, b: int, max_chars: int, part: int = 1) -> dict:
    a2 = a + (part - 1) * max_chars
    b2 = min(b, a2 + max_chars)
    txt = m["_clean"][a2:b2]
    return {"char_start": a2, "char_end": b2, "time_start": stamp(_interp(m["_time_anchors"], a2)),
            "time_end": stamp(_interp(m["_time_anchors"], b2)), "text": txt,
            "more_parts": b2 < b, **({"next_part": part + 1} if b2 < b else {})}


def find_section(m: dict, spec: str):
    """'9' / '9/Libra' / 'Libra' / '9/overview' / chapter title words -> (label, char_start, char_end) or None."""
    spec = (spec or "").strip()
    if not spec:
        return None
    ch_part, _, sub_part = spec.partition("/")
    chapters = m["chapters"]
    ch = None
    if ch_part.strip().isdigit():
        k = int(ch_part)
        ch = next((c for c in chapters if c["n"] == k), None)
    elif sub_part == "":
        sub_part, ch_part = ch_part, ""
    if ch is None and ch_part.strip():
        ch = next((c for c in chapters if ch_part.lower() in c["title"].lower()), None)
    if ch is None:
        cands = [c for c in chapters if any(sub_part.lower() in s["name"].lower() for s in c["sections"])]
        ch = cands[0] if len(cands) == 1 else None
        if ch is None:
            return None
    if not sub_part:
        return f"chapter {ch['n']}: {ch['title']}", ch["char_start"], ch["char_end"]
    if sub_part.lower() == "overview":
        end = ch["sections"][0]["char_start"] if ch["sections"] else ch["char_end"]
        return f"chapter {ch['n']} overview", ch["char_start"], end
    s = next((s for s in ch["sections"] if sub_part.lower() in s["name"].lower()), None)
    return (f"chapter {ch['n']}: {ch['title']} / {s['name']}", s["char_start"], s["char_end"]) if s else None


def match_for_chart(m: dict, planet_house: dict, lagna_sign: str, focus: str = ""):
    """Pick the overview + ascendant section that fit the chart. planet_house = {'Venus': 4, ...}."""
    names = Counter(p for c in m["chapters"] for p in PLANETS if re.search(rf"\b{p}\b", c["title"]))
    planet = focus if focus in PLANETS else (names.most_common(1)[0][0] if names else None)
    if not planet or planet not in planet_house:
        return None
    house = planet_house[planet]
    want = _ord_pattern(f"{house}th")
    for c in m["chapters"]:
        if planet in c["title"] and re.search(rf"\b{house}(?:st|nd|rd|th)\b", c["title"], re.I):
            sub = next((s for s in c["sections"] if s["sign"].lower() == lagna_sign.lower()), None)
            return {"planet": planet, "house": house, "lagna": lagna_sign, "chapter": c, "section": sub}
    return None


def search(m: dict, query: str, k: int = 6, window: int = 700) -> list:
    """Rank 1500-char windows by query-term hits (phrase bonus), de-duplicated, with time estimates."""
    clean = m["_clean"]
    terms = [t for t in re.findall(r"[a-z0-9']+", query.lower()) if t not in STOP]
    if not terms:
        return []
    step, size = 750, 1500
    scored = []
    low = clean.lower()
    phrase = query.lower().strip()
    for i in range(0, max(1, len(clean) - 200), step):
        w = low[i:i + size]
        score = sum(min(w.count(t), 5) for t in terms) + (6 if phrase and phrase in w else 0)
        if score:
            scored.append((score, i))
    scored.sort(reverse=True)
    picked = []
    for score, i in scored:
        if all(abs(i - j) >= size for _, j in picked):
            picked.append((score, i))
        if len(picked) >= k:
            break
    out = []
    for score, i in picked:
        ch = next((c for c in m["chapters"] if c["char_start"] <= i < c["char_end"]), None)
        sub = next((s for s in (ch["sections"] if ch else []) if s["char_start"] <= i < s["char_end"]), None)
        out.append({"score": score, "char_start": i, "time_estimate": stamp(_interp(m["_time_anchors"], i)),
                    "chapter": ch["title"] if ch else None, "section": sub["name"] if sub else None,
                    "snippet": clean[i:i + window]})
    return out
