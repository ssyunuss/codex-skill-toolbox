"""Expose the portable skill catalog over the Model Context Protocol."""

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tomllib
from typing import Annotated, Any
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import urlopen

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field


ROOT = Path(__file__).resolve().parents[1]
REGISTRY = "https://registry.modelcontextprotocol.io/v0.1/servers"
LOCAL = ToolAnnotations(read_only_hint=True, destructive_hint=False,
                        idempotent_hint=True, open_world_hint=False)
ONLINE = LOCAL.model_copy(update={"open_world_hint": True})
Query = Annotated[str, Field(min_length=1, max_length=4096)]
PageSize = Annotated[int, Field(ge=1, le=100)]
Offset = Annotated[int, Field(ge=0)]


def catalog(action: str, query: str, limit: int, offset: int) -> dict[str, Any]:
    if not query.strip() or "\x00" in query:
        raise ToolError("Provide a nonempty task or search phrase.")
    command = [sys.executable, "-B", "-X", "utf8", str(ROOT / "toolbox.py"), action,
               "--json", "--limit", str(limit), "--offset", str(offset), "--", query]
    try:
        result = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True,
                                timeout=45, encoding="utf-8", check=True)
        return json.loads(result.stdout)
    except (subprocess.SubprocessError, OSError, UnicodeError, ValueError):
        raise ToolError("Local catalog unavailable. Run toolbox.py directly for diagnostics.") from None


def build_server(enable_registry: bool) -> MCPServer:
    server = MCPServer("skill-toolbox", instructions=(
        "Use select_for_task or search with local task text. Use the online registry only "
        "when a person asks to look up a particular public topic. No tool installs skills or servers."
    ))

    @server.tool(annotations=LOCAL)
    def select_for_task(task: Query, limit: PageSize = 8, offset: Offset = 0) -> dict[str, Any]:
        """Choose the best matching local skills for a task. Continue with next_offset."""
        return catalog("select", task, limit, offset)

    @server.tool(annotations=LOCAL)
    def search(query: Query, limit: PageSize = 8, offset: Offset = 0) -> dict[str, Any]:
        """Search the local catalog by keywords and return ranked entries."""
        return catalog("search", query, limit, offset)

    @server.tool(annotations=LOCAL)
    def list_configured_servers() -> dict[str, Any]:
        """List server names and enabled flags in the current user's Codex config.toml."""
        home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
        try:
            entries = tomllib.loads((home / "config.toml").read_text("utf-8-sig")).get("mcp_servers", {})
        except FileNotFoundError:
            return {"servers": []}
        except (OSError, ValueError):
            raise ToolError("Unable to read the Codex MCP configuration.") from None
        if not isinstance(entries, dict):
            raise ToolError("Invalid MCP configuration table.")
        servers = []
        for name, settings in sorted(entries.items()):
            if not isinstance(settings, dict) or not isinstance(settings.get("enabled", True), bool):
                raise ToolError("Invalid MCP server entry.")
            servers.append({"name": name, "enabled": settings.get("enabled", True)})
        return {"servers": servers}

    @server.tool(annotations=ONLINE)
    def search_mcp_registry(public_topic: Annotated[str, Field(min_length=1, max_length=100)],
                            limit: Annotated[int, Field(ge=1, le=100)] = 8,
                            cursor: Annotated[str, Field(max_length=512)] | None = None) -> dict[str, Any]:
        """Look up an explicitly requested public topic on the official MCP Registry.

        Only available with --enable-registry. Send a short public topic such as
        'time' or 'spreadsheets'. Keep private task text and identifying details local.
        The results contain publisher-supplied descriptions. Use next_cursor for another page.
        """
        if not enable_registry:
            raise ToolError("Online registry search is disabled. Start the server with --enable-registry.")
        topic = public_topic.strip()
        if not re.fullmatch(r"[\w .+#-]+", topic) or not any(c.isalnum() for c in topic):
            raise ToolError("Provide a short public topic such as time, C++, or spreadsheets.")
        params = {"search": topic, "version": "latest", "limit": str(limit)}
        if cursor is not None:
            if not cursor or any(not c.isprintable() for c in cursor):
                raise ToolError("Use the next_cursor value from a previous registry page.")
            params["cursor"] = cursor
        try:
            with urlopen(REGISTRY + "?" + urlencode(params), timeout=15) as response:
                data = json.load(response)
            matches = []
            for item in data["servers"]:
                record = item["server"]
                matches.append({k: record[k] for k in ("name", "version", "description") if k in record})
            return {"registry": REGISTRY, "matches": matches,
                    "next_cursor": data["metadata"].get("nextCursor")}
        except (URLError, OSError, ValueError, KeyError, TypeError):
            raise ToolError("The official registry is unavailable or returned an invalid page.") from None

    return server


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--enable-registry", action="store_true",
                        help="Allow explicitly requested public topics to be sent to the official MCP Registry.")
    build_server(parser.parse_args().enable_registry).run(transport="stdio")
