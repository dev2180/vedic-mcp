"""Every tool has a title and honest annotations, locally and on a Space (where Gradio prefixes tool names)."""
import asyncio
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
    prefix = "vedic_mcp_space_" if space else ""
    assert len(tools) == len(toolmeta.TABLE) == 46
    for t in tools:
        assert t.name.startswith(prefix) and len(t.name) <= 64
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
