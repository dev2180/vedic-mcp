"""Repo-level safety rules: no secrets committed, workflows least-privilege, security files present."""
import os
import re
import subprocess

import pytest
import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
THIS = os.path.abspath(__file__)

# Shapes of real keys. Dummy values used only by tests are allowed explicitly below.
SECRET_SHAPES = [
    r"hf_[A-Za-z0-9]{30,}",
    r"gh[pousr]_[A-Za-z0-9]{30,}",
    r"github_pat_[A-Za-z0-9_]{30,}",
    r"pypi-[A-Za-z0-9_-]{50,}",
    r"sb_secret_[A-Za-z0-9_-]{20,}",
    r"sk-[A-Za-z0-9]{32,}",
    r"AKIA[0-9A-Z]{16}",
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    r"eyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{20,}",
    r"(?i)(client_secret|api_key|secret_key|password)\w*\s*[:=]\s*['\"][A-Za-z0-9_/+=-]{24,}['\"]",
]
DUMMY_OK = ("testsecret", "directory-check-signing-key")


def _tracked_files():
    try:
        out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
        files = [f for f in out.splitlines() if f]
    except (OSError, subprocess.CalledProcessError):
        files = []
        for base, dirs, names in os.walk(ROOT):
            dirs[:] = [d for d in dirs if d not in (".git", "__pycache__", ".pytest_cache")]
            files += [os.path.relpath(os.path.join(base, n), ROOT) for n in names]
    return [f for f in files if os.path.abspath(os.path.join(ROOT, f)) != THIS]


def _text(path):
    try:
        with open(os.path.join(ROOT, path), "rb") as fh:
            raw = fh.read()
    except OSError:
        return ""
    if b"\x00" in raw[:2000]:
        return ""
    return raw.decode("utf-8", "ignore")


def test_no_secret_shaped_strings_in_tracked_files():
    hits = []
    for f in _tracked_files():
        text = _text(f)
        for shape in SECRET_SHAPES:
            for m in re.finditer(shape, text):
                if not any(d in m.group(0) for d in DUMMY_OK):
                    hits.append(f"{f}: {m.group(0)[:12]}...")
    assert not hits, "secret-looking strings committed: " + "; ".join(hits)


def test_no_secret_files_tracked():
    bad = [f for f in _tracked_files()
           if re.search(r"(^|/)(\.env(\..+)?|.*\.(pem|key|p12|pfx)|\.pypirc|\.hf_token)$", f)
           and not f.endswith(".env.example")]
    assert not bad, f"secret-type files are tracked: {bad}"


def _workflows():
    d = os.path.join(ROOT, ".github", "workflows")
    out = {}
    for name in sorted(os.listdir(d)):
        if name.endswith((".yml", ".yaml")):
            with open(os.path.join(d, name), encoding="utf-8") as fh:
                out[name] = (yaml.safe_load(fh), fh.name)
    return out


@pytest.mark.parametrize("name", sorted(_workflows()))
def test_workflow_is_least_privilege(name):
    wf, path = _workflows()[name]
    raw = open(path, encoding="utf-8").read()
    assert "permissions" in wf, f"{name}: set top-level permissions (contents: read)"
    top = wf["permissions"]
    assert isinstance(top, dict) and top.get("contents") == "read", f"{name}: top-level permissions must be contents: read"
    assert "id-token" not in top and not any(v == "write" for v in top.values()), f"{name}: no write rights at top level"
    triggers = wf.get("on", wf.get(True))
    assert "pull_request_target" not in (triggers if isinstance(triggers, (dict, list)) else [triggers]), \
        f"{name}: pull_request_target runs untrusted code with secrets"
    assert "PYPI_API_TOKEN" not in raw, f"{name}: publishing uses trusted publishing, no stored token"
    assert "${{ github.event.pull_request.title" not in raw and "${{ github.head_ref" not in raw, \
        f"{name}: do not put untrusted text straight into a shell command"
    for job, spec in wf["jobs"].items():
        for step in spec.get("steps", []):
            if str(step.get("uses", "")).startswith("actions/checkout"):
                assert (step.get("with") or {}).get("persist-credentials") is False, \
                    f"{name}/{job}: checkout should set persist-credentials: false"


def test_only_publish_and_deploy_jobs_may_request_identity_tokens():
    allowed = {("publish.yml", "publish"), ("deploy.yml", "deploy")}
    found = set()
    for name, (wf, _) in _workflows().items():
        for job, spec in wf["jobs"].items():
            if (spec.get("permissions") or {}).get("id-token") == "write":
                found.add((name, job))
    assert found <= allowed, f"unexpected id-token write: {found - allowed}"


def test_publish_job_runs_only_for_version_tags_in_the_pypi_environment():
    wf, _ = _workflows()["publish.yml"]
    job = wf["jobs"]["publish"]
    assert job.get("environment") == "pypi"
    assert "refs/tags/v" in str(job.get("if", ""))


def test_security_files_exist():
    for f in ("SECURITY.md", "CONTRIBUTING.md", "LICENSE", ".github/dependabot.yml", ".github/CODEOWNERS"):
        assert os.path.exists(os.path.join(ROOT, f)), f"missing {f}"
    ignore = open(os.path.join(ROOT, ".gitignore"), encoding="utf-8").read()
    for pat in (".env", "*.pem", "*.key"):
        assert pat in ignore, f".gitignore should list {pat}"
