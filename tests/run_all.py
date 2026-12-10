"""Run the whole suite: pytest-style files through pytest, script-style files as scripts. Exit code 0 only if all pass."""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from conftest import SCRIPTS  # noqa: E402

env = dict(os.environ, PYTHONPATH=ROOT, ORCID_CLIENT_SECRET=os.environ.get("ORCID_CLIENT_SECRET", "testsecret"))
bad = []
if subprocess.run([sys.executable, "-m", "pytest", "-q", HERE], env=env, cwd=ROOT).returncode:
    bad.append("pytest")
for name in SCRIPTS:
    r = subprocess.run([sys.executable, os.path.join(HERE, name)], env=env, cwd=ROOT, capture_output=True, text=True)
    print(f"{name}: {'ok' if r.returncode == 0 else 'FAILED'}")
    if r.returncode:
        print(r.stdout[-1500:], r.stderr[-1500:])
        bad.append(name)
print("ALL TESTS PASSED" if not bad else "FAILED: " + ", ".join(bad))
sys.exit(1 if bad else 0)
