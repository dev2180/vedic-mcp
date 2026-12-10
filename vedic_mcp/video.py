"""video.py - apply_video: fetch a YouTube transcript (fault-isolated) and pair it with chart context.

Transcript sources, tried in order; each failure is recorded and the next is tried:
  1. transcript_text supplied by the caller (ChatGPT/Claude fetched it, or the user pasted it)
  2. YouTube captions via the youtube-transcript-api package (usually blocked from cloud IPs)
  3. yt-dlp subtitles (clients that need no PO token)
  4. Supadata hosted transcript API, only when the SUPADATA_API_KEY secret is set on the Space
If all fail the tool still returns the chart context plus instructions, status degraded.
youtubetotranscript.com sits behind a Cloudflare challenge, so it is NOT fetched from the server;
the AI client or the user can open it and paste the text back as transcript_text.
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.parse
import urllib.request

from vedic_mcp import chart
from vedic_mcp import combos
from vedic_mcp import core
from vedic_mcp import forecast
from vedic_mcp import vmap

_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
_PATTERNS = [r"youtu\.be/([A-Za-z0-9_-]{11})", r"[?&]v=([A-Za-z0-9_-]{11})",
             r"/(?:shorts|embed|live|v)/([A-Za-z0-9_-]{11})"]


_META: dict = {}      # video id -> {title, description, duration_s, channel} when yt-dlp supplied it
_CACHE: dict = {}     # video id -> {"text", "source", "map"} (a few recent videos, so paging does not refetch)


def _remember(vid: str, text: str, source: str, description: str, duration_s) -> dict:
    meta = _META.get(vid, {})
    m = vmap.build(text, description or meta.get("description", ""), duration_s or meta.get("duration_s"))
    _CACHE[vid] = {"text": text, "source": source, "map": m, "meta": meta}
    while len(_CACHE) > 4:
        _CACHE.pop(next(iter(_CACHE)))
    return _CACHE[vid]


def video_id(url: str) -> str:
    url = (url or "").strip()
    if _ID.match(url):
        return url
    for p in _PATTERNS:
        m = re.search(p, url)
        if m:
            return m.group(1)
    raise ValueError("could not find a YouTube video id in the link")


def _stamp(sec: float) -> str:
    sec = int(sec)
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def fetch_captions(vid: str) -> str:
    """Return transcript text with a [mm:ss] marker roughly every 30 seconds."""
    from youtube_transcript_api import YouTubeTranscriptApi  # lazy: missing package only disables this source
    langs = ["en", "en-IN", "en-US", "hi"]
    api = YouTubeTranscriptApi
    try:
        items = api().fetch(vid, languages=langs)  # v1.x
        rows = [(s.start, s.text) for s in items]
    except AttributeError:
        rows = [(d["start"], d["text"]) for d in api.get_transcript(vid, languages=langs)]  # v0.x
    out, last = [], -999
    for start, text in rows:
        text = text.replace("\n", " ").strip()
        if not text:
            continue
        if start - last >= 30:
            out.append(f"\n[{_stamp(start)}] ")
            last = start
        out.append(text + " ")
    return "".join(out).strip()


def fetch_ytdlp(vid: str) -> str:
    """Subtitles through yt-dlp, trying player clients that do not need a PO token."""
    import yt_dlp  # lazy: missing package only disables this source
    last = None
    for clients in (["tv"], ["android_vr"], ["web_creator"], ["mweb"]):
        opts = {"skip_download": True, "writesubtitles": True, "writeautomaticsub": True,
                "subtitleslangs": ["en.*", "hi.*"], "subtitlesformat": "json3", "quiet": True,
                "no_warnings": True, "socket_timeout": 20,
                "extractor_args": {"youtube": {"player_client": clients}}}
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(f"https://www.youtube.com/watch?v={vid}", download=False)
            _META[vid] = {"title": info.get("title"), "description": info.get("description") or "",
                          "duration_s": info.get("duration"), "channel": info.get("channel")}
            subs = info.get("requested_subtitles") or {}
            if not subs:
                raise RuntimeError(f"no subtitles via client {clients[0]}")
            sub = next(iter(subs.values()))
            if not str(sub.get("url", "")).startswith("https://"):
                raise RuntimeError("subtitle link is not https")
            with urllib.request.urlopen(sub["url"], timeout=30) as r:  # nosec B310 - https only, checked above
                data = json.loads(r.read().decode("utf-8"))
            out, last_t = [], -999.0
            for ev in data.get("events", []):
                text = "".join(seg.get("utf8", "") for seg in ev.get("segs", []) or []).replace("\n", " ").strip()
                if not text:
                    continue
                start = (ev.get("tStartMs") or 0) / 1000
                if start - last_t >= 30:
                    out.append(f"\n[{_stamp(start)}] ")
                    last_t = start
                out.append(text + " ")
            if out:
                return "".join(out).strip()
            raise RuntimeError(f"empty subtitle body via client {clients[0]}")
        except Exception as exc:  # noqa: BLE001
            last = f"{clients[0]}: {type(exc).__name__}: {str(exc)[:120]}"
    raise RuntimeError(last or "yt-dlp failed")


def fetch_supadata(vid: str) -> str:
    """Hosted transcript API (handles the YouTube IP blocking). Needs SUPADATA_API_KEY."""
    key = os.environ.get("SUPADATA_API_KEY", "").strip()
    if not key:
        raise RuntimeError("SUPADATA_API_KEY is not set")
    base = "https://api.supadata.ai/v1/transcript"
    q = urllib.parse.urlencode({"url": f"https://www.youtube.com/watch?v={vid}", "text": "false", "lang": "en"})

    def get(url):
        req = urllib.request.Request(url, headers={"x-api-key": key})
        with urllib.request.urlopen(req, timeout=30) as r:  # nosec B310 - url always starts with the fixed https base
            return r.status, json.loads(r.read().decode("utf-8"))

    status, data = get(f"{base}?{q}")
    if status == 202 and data.get("jobId"):
        for _ in range(100):                 # hours-long videos can take a while to transcribe
            time.sleep(1)
            status, data = get(f"{base}/{urllib.parse.quote(str(data['jobId']), safe='')}")
            if data.get("status") in ("completed", "failed"):
                break
        if data.get("status") == "failed":
            raise RuntimeError(f"supadata job failed: {data.get('error')}")
    content = data.get("content")
    if isinstance(content, str):
        return content
    out, last = [], -999.0
    for seg in content or []:
        start = (seg.get("offset") or 0) / 1000
        text = (seg.get("text") or "").replace("\n", " ").strip()
        if not text:
            continue
        if start - last >= 30:
            out.append(f"\n[{_stamp(start)}] ")
            last = start
        out.append(text + " ")
    if not out:
        raise RuntimeError("supadata returned no transcript")
    return "".join(out).strip()


def chart_context(natal_iso: str, lat: float, lon: float) -> dict:
    b = chart.build(natal_iso, lat, lon, "")
    nat = forecast._natal(natal_iso, lat, lon)
    planets = {n: f"{p['sign']} {p['dms']} H{p['house']} {p['dignity']}{' R' if p.get('retrograde') else ''}"
               for n, p in b["natal"].items()}
    ctx = {"lagna": f"{b['lagna']['sign']} {b['lagna']['dms']}",
           "natal_planets": planets,
           "house_lords": {h["house"]: f"{h['sign']} (lord {h['lord']})" for h in b["houses"]},
           "dasha_now": b.get("dasha")}
    try:
        ctx["yogas"] = sorted({c["name"] for c in combos.natal_combos(b)})
    except Exception as exc:  # noqa: BLE001
        ctx["yogas_error"] = str(exc)
    try:
        jd0 = core._jd(forecast._start(""))
        ctx["slow_transits_now"] = [s for n in ("Saturn", "Jupiter", "Rahu")
                                    for s in combos._stays(n, jd0, jd0 + 1, nat)]
    except Exception as exc:  # noqa: BLE001
        ctx["transits_error"] = str(exc)
    return ctx


GUIDE = ("How to apply: (1) list the video's concrete teachings/techniques with their [mm:ss] timestamps; "
         "(2) for each, say which natal planet/house/yoga in chart_context it touches and whether the "
         "chart supports it (cite sign, house, dignity); (3) check the running dasha and slow transits for "
         "timing; (4) say plainly where the video's rule does not fit this chart. Do not invent chart "
         "facts: call outlook, natal_combos, transit_triggers or moon_forecast for anything missing.")


def _planet_houses(natal_iso, lat, lon):
    from vedic_mcp import engine
    c = engine.natal(natal_iso, lat, lon)
    return {n: p["house"] for n, p in c["planets"].items()}, c["lagna"]["sign"]


def _fetch(vid: str, transcript_text: str, description: str, duration_s) -> tuple:
    """Return (entry, tried). Uses the cache; fetches only when nothing is cached or new text is supplied."""
    tried = []
    if (transcript_text or "").strip():
        return _remember(vid, transcript_text.strip(), "supplied_by_caller", description, duration_s), tried
    if vid in _CACHE:
        c = _CACHE[vid]
        if (description or duration_s) and not c["map"]["chapters"]:      # chapters arrived after the transcript: rebuild the map
            c = _remember(vid, c["text"], c["source"], description, duration_s)
        return c, tried
    text, source = "", None
    for name, fn in (("youtube_captions", fetch_captions), ("yt_dlp", fetch_ytdlp), ("supadata_api", fetch_supadata)):
        if text:
            break
        try:
            text, source = fn(vid), {"youtube_captions": "youtube_captions", "yt_dlp": "yt_dlp", "supadata_api": "supadata_api"}[name]
        except Exception as exc:  # noqa: BLE001
            tried.append(f"{name}: {type(exc).__name__}: {str(exc)[:200]}")
    return (_remember(vid, text, source, description, duration_s) if text else None), tried


def apply_video(video_url: str, natal_iso: str, lat: float, lon: float, transcript_text: str = "",
                focus: str = "", part: int = 1, max_chars: int = 12000, mode: str = "auto", query: str = "",
                section: str = "", from_time: str = "", to_time: str = "", description: str = "",
                duration_s: float = 0.0) -> dict:
    """Modes: auto (short video: read; long video: map + the part that fits the chart), map, read, section,
    search, range. See the tool docstring."""
    vid = video_id(video_url)
    max_chars = max(2000, min(int(max_chars), 40000))
    part = max(1, int(part))
    mode = (mode or "auto").lower()
    entry, tried = _fetch(vid, transcript_text, description, duration_s or None)
    out = {"video_id": vid, "video_url": f"https://www.youtube.com/watch?v={vid}", "focus": focus,
           "how_to_apply": GUIDE}
    if entry is None:
        out.update({"_degraded": True, "transcript": None, "transcript_errors": tried,
                    "what_to_do": ("Server could not fetch captions (YouTube often blocks cloud IPs). Get the transcript "
                                   "yourself and call again with transcript_text (and description = the video description so "
                                   "chapters are found). For a very long video, set SUPADATA_API_KEY on the Space instead.")})
    else:
        m, text = entry["map"], entry["map"]["_clean"]
        out["transcript_source"], out["total_chars"] = entry["source"], len(text)
        if entry["meta"].get("title"):
            out["title"] = entry["meta"]["title"]
        long = len(text) > max_chars
        if mode == "auto":
            mode = "map" if long else "read"
        if mode == "read":
            total = max(1, -(-len(text) // max_chars))
            out.update({"part": part, "total_parts": total, "transcript": text[(part - 1) * max_chars: part * max_chars]})
            if part < total:
                out["next"] = f"call again with part={part + 1}; for a long video prefer mode=map then mode=section"
        elif mode == "map":
            out["map"] = vmap.public(m)
            out["how_to_navigate"] = ("This transcript is too long to read at once. Use mode=section with section='<chapter number>' or "
                                      "'<chapter>/<sign>' (e.g. '4/Libra' or '4/overview'), mode=search with query, or mode=range "
                                      "with from_time/to_time (h:mm:ss). Times marked estimate are interpolated, not exact.")
            try:
                ph, lag = _planet_houses(natal_iso, lat, lon)
                hit = vmap.match_for_chart(m, ph, lag, focus.split()[0].capitalize() if focus else "")
            except Exception as exc:  # noqa: BLE001
                hit, out["chart_match_error"] = None, f"{type(exc).__name__}: {exc}"
            if hit and hit["section"]:
                ov_end = hit["section"]["char_start"]
                budget = max_chars // 2
                out["chart_match"] = {"why": f"{hit['planet']} is in house {hit['house']} and the lagna is {hit['lagna']} in this chart",
                                      "chapter": hit["chapter"]["title"], "section": hit["section"]["name"],
                                      "section_start_estimate": hit["section"]["start"],
                                      "overview": vmap.get_slice(m, hit["chapter"]["char_start"], ov_end, budget),
                                      "ascendant_section": vmap.get_slice(m, hit["section"]["char_start"], hit["section"]["char_end"], budget)}
            elif hit is None and "chart_match_error" not in out:
                out["chart_match"] = None
        elif mode == "section":
            f = vmap.find_section(m, section)
            if not f:
                out["error"] = f"section {section!r} not found; use mode=map to list chapters and sections"
            else:
                label, a, b = f
                out["section"] = {"label": label, **vmap.get_slice(m, a, b, max_chars, part)}
        elif mode == "search":
            out["search"] = {"query": query, "hits": vmap.search(m, query)}
        elif mode == "range":
            try:
                a, b = vmap.time_to_char(m, vmap.to_seconds(from_time or "0:00")), vmap.time_to_char(m, vmap.to_seconds(to_time or m["duration"]))
                out["range"] = {"timing": m["timing"], **vmap.get_slice(m, a, max(a, b), max_chars, part)}
            except Exception as exc:  # noqa: BLE001
                out["error"] = f"bad time range: {exc}"
        else:
            out["error"] = f"unknown mode {mode!r}: auto, map, read, section, search, range"
    try:
        out["chart_context"] = chart_context(natal_iso, lat, lon)
    except Exception as exc:  # noqa: BLE001
        out["_degraded"] = True
        out["chart_context_error"] = f"{type(exc).__name__}: {exc}"
    return out
