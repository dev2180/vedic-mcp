"""Fuzz every tool: bad input must come back as a structured result, never an exception, hang or non-JSON.
Run as a script: python tests/test_robust.py"""
import concurrent.futures as cf, inspect, json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("ORCID_CLIENT_SECRET", "testsecret")
from vedic_mcp import api_tools

SLOW_S = 60
GARBAGE_STR = ["", "   ", "not a date", "2004-13-45T99:99:99+05:30", "2001-07-15T09:20:00", "0000-00-00", "9999-12-31T00:00:00+05:30",
               "1800-01-01T00:00:00+05:30", "Robert'); DROP TABLE users;--", "A" * 5000, "\u0000‮", "[1,2", "-5"]
GARBAGE_NUM = [0.0, -90.0, 90.0, 91.0, -181.0, 360.0, 1e12, -1e12, float("nan"), float("inf")]
SKIP = {"transit_animation_html"}  # big page; covered by test_charts / test_anim


def call(fn, kwargs):
    t = time.time()
    try:
        out = fn(**kwargs)
    except BaseException as exc:  # noqa: BLE001
        if getattr(fn, "image_output", False) and type(exc).__name__ == "Error" and str(exc):
            return "failed", str(exc), time.time() - t  # gradio's Error: the MCP client gets this text with isError
        return "RAISED", f"{type(exc).__name__}: {exc}", time.time() - t
    dt = time.time() - t
    if getattr(fn, "image_output", False):  # an image tool returns a picture; its failures are clean gr.Error messages
        return ("ok", None, dt) if getattr(out, "format", None) == "PNG" else ("NOTIMAGE", str(out)[:120], dt)
    try:
        body = json.loads(out)
    except Exception:  # noqa: BLE001
        return "NOTJSON", str(out)[:120], dt
    if not isinstance(body, dict) or "status" not in body:
        return "NOENVELOPE", str(out)[:120], dt
    return body["status"], body.get("error"), dt


def main():
    problems, slow, n = [], [], 0
    pool = cf.ThreadPoolExecutor(max_workers=4)
    jobs = []
    for fn in api_tools.TOOLS:
        if fn.__name__ in SKIP:
            continue
        params = [p for p in inspect.signature(fn).parameters.values() if p.name != "request"]
        base = {q.name: ("not a url" if q.name == "video_url" else api_tools.DEFAULTS.get(q.name, ""))
                for q in params if q.default is inspect.Parameter.empty}   # required args get a harmless baseline
        cases = [("defaults", dict(base))]
        for p in params:
            if p.annotation is float:
                vals = GARBAGE_NUM
            elif p.annotation is int:
                vals = [0, -1, 10**9]
            elif p.annotation is bool:
                vals = []
            else:
                vals = GARBAGE_STR
            for v in vals:
                cases.append((f"{p.name}={str(v)[:20]!r}", {**base, p.name: v}))
        for label, kw in cases:
            jobs.append((fn, label, kw, pool.submit(call, fn, kw)))
    for fn, label, kw, fut in jobs:
        n += 1
        try:
            status, err, dt = fut.result(timeout=SLOW_S * 5)
        except cf.TimeoutError:
            problems.append((fn.__name__, label, "HUNG", ""))
            continue
        if status in ("RAISED", "NOTJSON", "NOENVELOPE", "NOTIMAGE"):
            problems.append((fn.__name__, label, status, err))
        if dt > SLOW_S:
            slow.append((fn.__name__, label, round(dt, 1)))
    print(f"{n} fuzz calls over {len(api_tools.TOOLS)} tools", flush=True)
    for p in problems[:60]:
        print("PROBLEM", p)
    for s in slow[:20]:
        print("SLOW", s)
    print("ROBUST OK" if not problems and not slow else f"{len(problems)} problems, {len(slow)} slow")
    sys.exit(1 if problems or slow else 0)


if __name__ == "__main__":
    main()
