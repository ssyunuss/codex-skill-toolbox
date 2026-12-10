# Skill Toolbox MCP server

The optional stdio server exposes the same catalog as `toolbox.py` in an MCP client. Local tools work offline. They return candidates and source information that the client can inspect before it uses a skill.

## Connect Codex

From a checkout, use Python 3.11 or newer to install the official MCP Python SDK into a virtual environment. Keep the checkout and the environment at the paths used for registration.

**Windows PowerShell**

```powershell
py -3 -m venv .venv
$python = (Resolve-Path .venv/Scripts/python.exe).Path
$server = (Resolve-Path mcp/server.py).Path
& $python -m pip install -r mcp/requirements.txt
codex mcp add skill-toolbox -- $python -I $server
```

**macOS or Linux**

```sh
python3 -m venv .venv
python="$PWD/.venv/bin/python"
"$python" -m pip install -r mcp/requirements.txt
codex mcp add skill-toolbox -- "$python" -I "$PWD/mcp/server.py"
```

Run `codex mcp get skill-toolbox` to inspect the registration, then open a new Codex session and ask it to call `select_for_task` with “prepare a print-and-cut sticker sheet”. Remove the registration with `codex mcp remove skill-toolbox`. Other stdio clients can use the same absolute Python executable as the command and `["-I", "/absolute/path/to/mcp/server.py"]` as its arguments.

If you start Codex with a custom `CODEX_HOME`, pass that directory to the server as well. Insert `--env "CODEX_HOME=$env:CODEX_HOME"` (PowerShell) or `--env "CODEX_HOME=$CODEX_HOME"` (macOS/Linux) before the `--` separator in the registration command. This lets the inventory tool read the matching profile.

## Tools

| Tool | Input | Result |
| --- | --- | --- |
| `select_for_task` | `task`, optional `limit` and `offset` | The local selector's recommended skills and match evidence |
| `search` | `query`, optional `limit` and `offset` | Ranked local catalog entries |
| `search_all` | `query`, optional `limit` and `offset` | Separate result pages for skills, official servers, community repositories, and Docker products |
| `search_mcp_catalog` | `query`, optional `source` (`all`, `registry`, `community`, or `docker`), `limit`, `offset` | Offline MCP entries with controlled topics and public origin links |
| `list_configured_servers` | None | Names and enabled flags from the user's `$CODEX_HOME/config.toml`, defaulting to `~/.codex/config.toml` |
| `search_mcp_registry` | `public_topic`, optional `limit` and `cursor` | Current versions of cataloged server entries from the official registry |

An enabled flag describes a configuration entry. Confirm a connection by calling a tool on that server. Lookup tools paginate with `next_offset` locally and `next_cursor` online.

To include project-specific skills, launch the stdio server with your project as its working directory. The initial directory depends on the MCP client. The selector searches for `.agents/skills` there and in parent directories up to the repo root or your home, then includes your personal and bundled skills.

To enable online discovery, append `--enable-registry` **after the server path** in the registration command. When you ask for a public topic such as “time”, this tool sends that topic and its pagination parameters to the [official MCP Registry](https://registry.modelcontextprotocol.io/). Returned server IDs must be present in the distributed snapshot. A page may contain zero approved results and still have a continuation cursor. Local skill selection never triggers this request.

## Test the stdio connection

Run the smoke test using the virtual environment's Python. It opens a real stdio session, checks both local lookup tools, reads an isolated configuration containing enabled and disabled entries, and exercises offline registry behavior.

```powershell
& $python -I mcp/test_stdio.py
```

```sh
"$python" -I mcp/test_stdio.py
```
