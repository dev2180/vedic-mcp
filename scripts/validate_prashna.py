"""Test the recursive prashna scoring on charts whose real question subject is known.

Usage:  python scripts/validate_prashna.py cases.json [weights.json] [depth]

cases.json is a list of {"when_iso": "2024-03-02T10:15:00+05:30", "lat": 28.61, "lon": 77.21, "house": 10}
where "house" is the house (1-12 of the lagna chart) the question really belonged to: 7 partner, 10 career, 2 money, 6 health/work...
weights.json (optional) is a JSON object overriding scoring weights, e.g. {"moon_in": 8}.
Prints top-1 / top-3 accuracy, mean rank of the real house, how often the chain names it, stability, and baselines.
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from vedic_mcp import engine, prashna_rec  # noqa: E402


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    cases = [{"chart": engine.natal(c["when_iso"], float(c["lat"]), float(c["lon"])), "house": int(c["house"])}
             for c in json.load(open(sys.argv[1]))]
    weights = open(sys.argv[2]).read() if len(sys.argv) > 2 else ""
    depth = int(sys.argv[3]) if len(sys.argv) > 3 else 3
    print(json.dumps(prashna_rec.validate(cases, weights, depth), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
