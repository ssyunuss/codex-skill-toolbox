# Codex Skill Toolbox

[Türkçe kullanım kılavuzu](README.tr.md) · [Runnable examples](examples/) · [MIT license](LICENSE)

Describe the result you want in English or Turkish. The toolbox searches the skills on your machine and a catalog of 1,844 guides from 54 source repositories. It shows which guides you can open locally, where to find the others, and how to combine them for a task.

For example, a designer preparing a sticker sheet can find the print-and-cut skill, check a PDF against the cutter SVG, and hand off both files. A weaver can turn a threading and treadling plan into a loom draft. Both workflows include inputs you can try.

## Try it from a terminal

You need Git and Python 3.11 or newer. Search works offline with the Python standard library. On Windows you can use `py -3.12` in place of `python` if that interpreter is installed.

```sh
git clone https://github.com/ssyunuss/codex-skill-toolbox.git
cd codex-skill-toolbox
python toolbox.py select "check a sticker sheet PDF and its SVG cut lines"
python toolbox.py search "Blender" --limit 5 --json
```

Open the `SKILL.md` path for an installed match. A catalog match includes the publisher and a source link. Use `--offset` for the next page or `--skills-dir PATH` to search a specific skills directory. For a task with several deliverables, search each part and combine the guides that cover it.

## Use it in Codex

```sh
python install.py
```

Open a new Codex chat and type, for example:

> $yerel-beceri-cantasi Check my sticker sheet PDF and SVG cut lines before printing.

The installer copies the guide, search program, catalog and examples into `~/.agents/skills/yerel-beceri-cantasi`. To install for one project, pass its skills directory with `python install.py --skills-dir "/path/to/project/.agents/skills"`. Repeating an identical install is safe. To replace a different version, move the existing toolbox directory to a backup first.

## Five runnable skills

| Skill | Input | Output |
| --- | --- | --- |
| [Print-and-cut preflight](skills/vector-print-cut-preflight/SKILL.md) | Print PDF, cut SVG and job dimensions | Alignment and geometry checks for the print handoff |
| [Volunteer shifts](skills/volunteer-shift-planner/SKILL.md) | Shift demand and volunteer availability | A qualified roster or an infeasible-schedule report |
| [Turkish Braille](skills/turkish-braille-embosser/SKILL.md) | Turkish plain text | Embosser-ready BRF and a Unicode proof |
| [Irrigation hydraulics](skills/irrigation-network-hydraulics/SKILL.md) | EPANET pipe network scenarios | Pressures and flows for comparison |
| [Weaving draft](skills/handloom-weaving-draft/SKILL.md) | Threading, tie-up, treadling and yarn colors | WIF draft, loom rows and a PNG drawdown |

![Teal warp and amber weft in the example pointed twill](examples/weaving/drawdown.png)

Follow the [example walkthrough](examples/README.md) to reproduce the drawdown and compare the other outputs.

Each guide includes its command and dependencies. The Braille and irrigation examples use pinned Windows x64 engines downloaded on demand. The catalog also covers areas such as Blender, Unity, illustration, education, software development, research and commerce. An entry points you to a guide. Running its workflow can require an application, model or account of your own.

## Connect the optional MCP server

The Model Context Protocol (MCP) server lets a client call the search and selection tools directly. The command-line toolbox works on its own. From the cloned repository, run the commands for your shell.

**Windows PowerShell**

```powershell
py -3.12 -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r mcp/requirements.txt
codex mcp add skill-toolbox -- (Resolve-Path .venv/Scripts/python.exe).Path -I (Resolve-Path mcp/server.py).Path
```

**Linux or macOS**

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r mcp/requirements.txt
codex mcp add skill-toolbox -- "$PWD/.venv/bin/python" -I "$PWD/mcp/server.py"
```

Keep the checkout at this location, then open a new chat. The server offers `select_for_task`, `search`, and `list_configured_servers`. The last tool returns names and enabled flags from your own Codex configuration. To also look up a public topic in the official MCP Registry, append `--enable-registry` to the registration command and call `search_mcp_registry`. The online lookup sends the topic you supply. Remove the connection with `codex mcp remove skill-toolbox`.

## Sources and contributions

If your task needs a live application or data source, start with the publisher's setup guide. Examples include editing a scene in [Blender](https://www.blender.org/lab/mcp-server/), reading a design in [Figma](https://developers.figma.com/docs/figma-mcp-server/), finding satellite datasets in [NASA Earthdata](https://github.com/nasa/earthdata-mcp), and retrieving development indicators from [World Bank Data360](https://worldbank.github.io/data360-mcp/). Each uses a separate connection. For client configuration and custom Codex profiles, see the [MCP guide](mcp/README.md).

The [catalog](catalog/skills.json) contains upstream guide identifiers, topics and source links. The MIT license covers this project's original code, guides and examples. Linked guides and optional engines retain their publishers' terms. See the [contribution guide](CONTRIBUTING.md) to add a source or runnable skill.
