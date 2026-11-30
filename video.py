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

import chart
import combos
import core
import forecast

_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
_PATTERNS = [r"youtu\.be/([A-Za-z0-9_-]{11})", r"[?&]v=([A-Za-z0-9_-]{11})",
             r"/(?:shorts|embed|live|v)/([A-Za-z0-9_-]{11})"]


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
            subs = info.get("requested_subtitles") or {}
            if not subs:
                raise RuntimeError(f"no subtitles via client {clients[0]}")
            sub = next(iter(subs.values()))
            with urllib.request.urlopen(sub["url"], timeout=30) as r:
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
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read().decode("utf-8"))

    status, data = get(f"{base}?{q}")
    if status == 202 and data.get("jobId"):
        for _ in range(40):
            time.sleep(1)
            status, data = get(f"{base}/{data['jobId']}")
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


def apply_video(video_url: str, natal_iso: str, lat: float, lon: float, transcript_text: str = "",
                focus: str = "", part: int = 1, max_chars: int = 12000) -> dict:
    vid = video_id(video_url)
    max_chars = max(2000, min(int(max_chars), 40000))
    part = max(1, int(part))
    tried, text, source = [], "", None
    if (transcript_text or "").strip():
        text, source = transcript_text.strip(), "supplied_by_caller"
    else:
        try:
            text = fetch_captions(vid)
            source = "youtube_captions"
        except Exception as exc:  # noqa: BLE001
            tried.append(f"youtube_captions: {type(exc).__name__}: {str(exc)[:160]}")
        if not text:
            try:
                text = fetch_ytdlp(vid)
                source = "yt_dlp"
            except Exception as exc:  # noqa: BLE001
                tried.append(f"yt_dlp: {type(exc).__name__}: {str(exc)[:200]}")
        if not text:
            try:
                text = fetch_supadata(vid)
                source = "supadata_api"
            except Exception as exc:  # noqa: BLE001
                tried.append(f"supadata_api: {type(exc).__name__}: {str(exc)[:160]}")
    out = {"video_id": vid, "video_url": f"https://www.youtube.com/watch?v={vid}", "focus": focus,
           "transcript_source": source, "how_to_apply": GUIDE}
    if text:
        total = max(1, -(-len(text) // max_chars))
        out.update({"part": part, "total_parts": total,
                    "transcript": text[(part - 1) * max_chars: part * max_chars]})
        if part < total:
            out["next"] = f"call again with part={part + 1} to continue the transcript"
    else:
        out["_degraded"] = True
        out["transcript"] = None
        out["transcript_errors"] = tried
        out["what_to_do"] = ("Server could not fetch captions (YouTube often blocks cloud IPs). Get the "
                             "transcript yourself (e.g. open https://youtubetotranscript.com/transcript?v="
                             f"{vid}&current_language_code=en, or ask the user to paste it) and call this tool "
                             "again with transcript_text.")
    try:
        out["chart_context"] = chart_context(natal_iso, lat, lon)
    except Exception as exc:  # noqa: BLE001
        out["_degraded"] = True
        out["chart_context_error"] = f"{type(exc).__name__}: {exc}"
    return out
