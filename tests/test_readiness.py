"""The directory-readiness script runs end to end against a local server and finds nothing failing."""
import json
import os
import subprocess
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


def test_directory_check_passes_locally():
    out = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "directory_check.py"), "--json"],
                         capture_output=True, text=True, timeout=400, cwd=ROOT)
    data = json.loads(out.stdout[out.stdout.index("{"):])
    failed = [r for r in data["results"] if r["status"] == "FAIL"]
    assert not failed, failed
    assert out.returncode == 0 and data["failed"] == 0
    names = {r["check"] for r in data["results"]}
    for must in ("every tool says read-only / destructive", "PKCE (S256) is offered", "/privacy page loads",
                 "no tool defaults to a real birth date or place"):
        assert must in names, must
    assert data["manual"] and any("Logo" in m for m in data["manual"])


def test_directory_check_says_so_when_the_server_cannot_be_reached():
    # Not reachable is not the same as failing: say it once, check nothing, exit 2.
    out = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "directory_check.py"), "--url",
                          "http://127.0.0.1:9"], capture_output=True, text=True, timeout=200, cwd=ROOT)
    assert out.returncode == 2 and "Cannot reach" in out.stdout and "FAIL" not in out.stdout
