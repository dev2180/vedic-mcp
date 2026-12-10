"""Every tool has a title and honest annotations, locally and on a Space (where Gradio prefixes tool names)."""
import ast
import asyncio
import inspect
import json
import re
import os
import socket
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("ORCID_CLIENT_SECRET", "testsecret")
import pytest

from vedic_mcp import api_tools, toolmeta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WRITERS = {"save_profile", "my_updates", "forget_me", "report_issue"}


def test_table_matches_the_tool_list_exactly():
    names = {fn.__name__ for fn in api_tools.TOOLS}
    assert names == set(toolmeta.TABLE), (names ^ set(toolmeta.TABLE))


def test_only_the_four_writers_are_not_read_only():
    assert {n for n in toolmeta.TABLE if not toolmeta.annotations_for(n)["readOnlyHint"]} == WRITERS
    d = {n for n in toolmeta.TABLE if toolmeta.annotations_for(n)["destructiveHint"]}
    assert d == {"forget_me"}


def test_titles_are_present_short_and_unique():
    titles = [toolmeta.annotations_for(n)["title"] for n in toolmeta.TABLE]
    assert all(3 <= len(t) <= 60 for t in titles) and len(set(titles)) == len(titles)


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _tools(space_id: str | None):
    from mcp import ClientSession
    from mcp.client.streamable_http import streamablehttp_client
    port = _free_port()
    env = dict(os.environ, PYTHONPATH=ROOT, GRADIO_ANALYTICS_ENABLED="False")
    env.pop("SPACE_ID", None)
    env.pop("SYSTEM", None)
    if space_id:
        env["SYSTEM"] = "spaces"  # Gradio only prefixes tool names on a Space
        env["SPACE_ID"] = space_id
    p = subprocess.Popen([sys.executable, "-c", f"from vedic_mcp.app import main; main(local=True, port={port})"],
                         env=env, cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    async def go():
        async with streamablehttp_client(f"http://127.0.0.1:{port}/gradio_api/mcp/") as (r, w, _):
            async with ClientSession(r, w) as s:
                await s.initialize()
                return (await s.list_tools()).tools
    try:
        for _ in range(120):
            try:
                socket.create_connection(("127.0.0.1", port), 1).close()
                break
            except OSError:
                time.sleep(1)
        return asyncio.run(go())
    finally:
        p.terminate()
        p.wait(10)


@pytest.mark.parametrize("space", [None, "dev2180/vedic-mcp-space"])
def test_served_tools_carry_title_and_hints(space):
    tools = _tools(space)
    prefix = ""  # the Space-name prefix is removed on purpose
    assert len(tools) == len(toolmeta.TABLE) == len(api_tools.TOOLS)
    for t in tools:
        assert t.name.startswith(prefix) and len(t.name) <= 64 and re.fullmatch(r"[A-Za-z0-9_-]{1,64}", t.name), t.name
        key = toolmeta.key_for(t.name)
        assert key and t.name == prefix + key, t.name
        want = toolmeta.annotations_for(key)
        assert t.title == want["title"], t.name
        assert t.annotations is not None and t.annotations.title == want["title"], t.name
        assert t.annotations.readOnlyHint is want["readOnlyHint"], t.name
        assert t.annotations.destructiveHint is want["destructiveHint"], t.name
        assert t.annotations.idempotentHint is want["idempotentHint"], t.name
        assert t.annotations.openWorldHint is want["openWorldHint"], t.name


def test_key_for_resolves_prefixed_names_unambiguously():
    for k in toolmeta.TABLE:
        assert toolmeta.key_for(k) == k
        assert toolmeta.key_for("vedic_mcp_space_" + k) == k
    assert toolmeta.key_for("vedic_mcp_space_unknown_tool") is None


def test_served_names_are_plain_and_unique_even_on_a_space():
    names = [t.name for t in _tools("dev2180/vedic-mcp-space")]
    assert sorted(names) == sorted(fn.__name__ for fn in api_tools.TOOLS)  # exactly our function names, no prefix
    assert "outlook" in names and not any(n.startswith("vedic") for n in names)


def test_every_tool_has_a_guide_and_keeps_its_original_description():
    by_name = {fn.__name__: fn for fn in api_tools.TOOLS}
    assert set(toolmeta.GUIDE) == set(by_name)
    for t in _tools(None):
        d = t.description
        assert d.startswith(toolmeta.MARK) and "\nEXAMPLE: " in d, t.name
        head = d.split("\n\n", 1)[0]
        assert len(head) < 330, (t.name, len(head))  # keeps tools/list small
        original = inspect.getdoc(by_name[t.name]).split("\n")[0][:40]
        assert original in " ".join(d.split()), t.name  # the real description is still there
        assert d.count(toolmeta.MARK) == 1


def test_guide_examples_use_real_tools_and_real_parameters():
    by_name = {fn.__name__: fn for fn in api_tools.TOOLS}
    for name, (when, example) in toolmeta.GUIDE.items():
        call = ast.parse(example, mode="eval").body
        assert isinstance(call, ast.Call) and call.func.id == name, (name, example)
        params = inspect.signature(by_name[name]).parameters
        for kw in call.keywords:
            assert kw.arg in params, (name, kw.arg)
        assert len(when) <= 160, name


def test_a_tool_can_be_called_by_its_new_name_and_an_empty_call_fails_clearly():
    from mcp import ClientSession
    from mcp.client.streamable_http import streamablehttp_client
    port = _free_port()
    env = dict(os.environ, PYTHONPATH=ROOT, SYSTEM="spaces", SPACE_ID="dev2180/vedic-mcp-space")
    p = subprocess.Popen([sys.executable, "-c", f"from vedic_mcp.app import main; main(local=True, port={port})"],
                         env=env, cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    async def go():
        async with streamablehttp_client(f"http://127.0.0.1:{port}/gradio_api/mcp/") as (r, w, _):
            async with ClientSession(r, w) as c:
                await c.initialize()
                ok = await c.call_tool("planet_positions", {"datetime_iso": "2000-01-01T06:30:00+05:30",
                                                             "latitude": 28.61, "longitude": 77.21})
                empty = await c.call_tool("shadbala", {})  # no birth data and not signed in
                return json.loads(ok.content[0].text), json.loads(empty.content[0].text)
    try:
        for _ in range(120):
            try:
                socket.create_connection(("127.0.0.1", port), 1).close()
                break
            except OSError:
                time.sleep(1)
        ok, empty = asyncio.run(go())
    finally:
        p.terminate()
        p.wait(10)
    assert ok["status"] == "ok"
    assert empty["status"] == "failed" and "No birth data" in empty["error"]  # never someone else's chart
