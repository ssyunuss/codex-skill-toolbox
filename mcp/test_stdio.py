"""Exercise a real stdio connection against local fixtures."""

import asyncio
from pathlib import Path
import sys
import tempfile

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def run() -> None:
    server = Path(__file__).resolve().with_name("server.py")
    with tempfile.TemporaryDirectory(prefix="toolbox-stdio-") as tmp:
        guide = Path(tmp) / ".agents/skills/fixture-orchidometer/SKILL.md"
        guide.parent.mkdir(parents=True)
        guide.write_text("---\nname: fixture-orchidometer\ndescription: Check orchidometer dials.\n---\n",
                         encoding="utf-8")
        (Path(tmp) / "config.toml").write_text(
            '[mcp_servers.alpha]\ncommand = "hidden-launcher"\nargs = ["hidden-arg"]\n'
            '[mcp_servers.alpha.env]\nTEST_VAR = "hidden-value"\n'
            '[mcp_servers.beta]\nenabled = false\nurl = "https://example.invalid/private"\n',
            encoding="utf-8",
        )
        params = StdioServerParameters(command=sys.executable, args=["-I", str(server)],
                                       cwd=tmp, env={"CODEX_HOME": tmp})
        async with stdio_client(params) as (reader, writer):
            async with ClientSession(reader, writer, read_timeout_seconds=40) as session:
                await session.initialize()
                tools = (await session.list_tools()).tools
                assert {t.name for t in tools} == {
                    "select_for_task", "search", "list_configured_servers", "search_mcp_registry",
                    "search_mcp_catalog", "search_all",
                }
                configured = await session.call_tool("list_configured_servers", {})
                assert not configured.is_error and configured.structured_content == {"servers": [
                    {"name": "alpha", "enabled": True}, {"name": "beta", "enabled": False}]}
                registry = await session.call_tool("search_mcp_registry", {"public_topic": "time"})
                assert registry.is_error and "disabled" in registry.content[0].text
                project = await session.call_tool("search", {"query": "fixture-orchidometer", "limit": 1})
                assert not project.is_error, project.content
                matched_path = Path(project.structured_content["matches"][0]["path"])
                assert matched_path.samefile(guide), (matched_path, guide)
                directory = await session.call_tool("search_mcp_catalog", {"query": "blender", "source": "community"})
                assert not directory.is_error and directory.structured_content["matches"]
                docker = await session.call_tool("search_mcp_catalog", {"query": "cloudflare-docs", "source": "docker"})
                assert not docker.is_error and docker.structured_content["matches"][0]["name"] == "cloudflare-docs"
                combined = await session.call_tool("search_all", {"query": "blender", "limit": 1})
                assert not combined.is_error and all(
                    k in combined.structured_content for k in ("skills", "registry", "community", "docker"))
                for name, args in [
                    ("select_for_task", {"task": "prepare a print-and-cut sticker sheet"}),
                    ("search", {"query": "handloom weaving draft"}),
                ]:
                    result = await session.call_tool(name, {**args, "limit": 1})
                    assert not result.is_error, result.content
                    payload = result.structured_content
                    assert payload["total"] >= 1 and len(payload["matches"]) == 1, payload
    print("stdio verified: discovery, project skill search, combined lookup, offline MCP catalog, config privacy, offline registry")


if __name__ == "__main__":
    asyncio.run(run())
