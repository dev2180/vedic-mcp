"""Rules every tool must follow, so future tools stay consistent. The rules are written in TOOL_GUIDELINES.md."""
import inspect
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("ORCID_CLIENT_SECRET", "testsecret")
import pytest

from vedic_mcp import api_tools, toolmeta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = {fn.__name__: fn for fn in api_tools.TOOLS}
BIRTH = ("natal_datetime_iso", "natal_latitude", "natal_longitude")


def test_names_are_plain_unique_and_not_ambiguous():
    names = list(TOOLS)
    assert len(names) == len(set(names))
    for n in names:
        assert re.fullmatch(r"[a-z][a-z0-9]*(_[a-z0-9]+)*", n) and len(n) <= 40, n
        assert not re.search(r"vedic|mcp|tool", n), n
    # Names that end with another tool's name (dasha_outlook / outlook) are allowed: toolmeta.key_for matches the
    # longest name first, and test_key_for_resolves_prefixed_names_unambiguously proves it for every tool.


@pytest.mark.parametrize("name", sorted(TOOLS))
def test_description_documents_every_parameter(name):
    fn = TOOLS[name]
    doc = inspect.getdoc(fn) or ""
    first = doc.split("\n\n")[0].split("Args:")[0].strip()
    assert 20 <= len(first), f"{name}: write what it returns"
    args = doc.split("Args:", 1)[1] if "Args:" in doc else ""
    documented = set(re.findall(r"^\s{0,4}(\w+):", args, re.M))
    missing = [p for p in inspect.signature(fn).parameters if p != "request" and p not in documented]
    # the birth fields are explained once in the shared birth_details text, not repeated for every tool
    assert not missing, f"{name}: undocumented parameters {missing}"


@pytest.mark.parametrize("name", sorted(TOOLS))
def test_no_tool_defaults_a_birth_date_or_place(name):
    params = inspect.signature(TOOLS[name]).parameters
    for p in BIRTH:
        if p in params:
            d = params[p].default
            assert d in ("", 0.0, 0, None, inspect.Parameter.empty), f"{name}.{p} must not default to a real person: {d!r}"
    assert not (set(api_tools.DEFAULTS) & {"datetime_iso", "natal_datetime_iso", "natal_latitude", "natal_longitude"})


def test_no_real_birth_details_in_served_code():
    for dirpath, _, files in os.walk(os.path.join(ROOT, "vedic_mcp")):
        for f in files:
            if f.endswith((".py", ".md", ".json", ".html")):
                text = open(os.path.join(dirpath, f), encoding="utf-8", errors="ignore").read()
                for needle in ("2004-03-22", "28.9845", "77.7064"):
                    assert needle not in text, f"{f} contains private birth data ({needle})"


# Test files that still hold the real chart because they check against a saved export from an outside
# program. This list may only shrink: a new file with the real birth details fails the test below.
REAL_CHART_ALLOWED = {
    "test_ambiguity.py", "test_anim.py", "test_dasha.py", "test_engine.py",
    "test_snapshot.py", "test_transits.py", "test_p1p2.py", "test_tool_rules.py",
}


def test_no_real_birth_details_in_new_tests():
    tests_dir = os.path.join(ROOT, "tests")
    for dirpath, _, files in os.walk(tests_dir):
        for f in files:
            if not f.endswith((".py", ".json", ".md")) or f in REAL_CHART_ALLOWED:
                continue
            text = open(os.path.join(dirpath, f), encoding="utf-8", errors="ignore").read()
            for needle in ("2004-03-22", "28.9845", "77.7064"):
                assert needle not in text, f"tests/{f} contains private birth data ({needle}); use made-up values"


def test_non_read_tools_are_deliberate():
    # Adding a writer or a destructive tool must be a conscious edit to this set, and to the guidelines.
    writers = {n for n in TOOLS if not toolmeta.annotations_for(n)["readOnlyHint"]}
    assert writers == {"save_profile", "my_updates", "forget_me", "report_issue"}, writers


def test_guidelines_file_exists_and_mentions_the_registries():
    text = open(os.path.join(ROOT, "TOOL_GUIDELINES.md"), encoding="utf-8").read()
    for word in ("TABLE", "GUIDE", "TOOLS", "birth"):
        assert word in text
