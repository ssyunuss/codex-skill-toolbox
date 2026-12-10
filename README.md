# Codex Skill Toolbox

[Download ZIP](https://github.com/ssyunuss/codex-skill-toolbox/archive/refs/heads/main.zip) · [Runnable examples](examples/) · [MIT license](LICENSE)

Describe the result you want. A single offline search finds skill guides, official MCP Registry listings, community repositories and Docker MCP products. The download also contains 29 local skills for creating and checking files. Each search result identifies its source so you can open the guide, check the requirements and choose a tool.

| Inventory | Reviewed | In this download |
| --- | ---: | --- |
| Skill records | 18,865 | 17,398 linked records and 17 bundled guides |
| Additional publisher guides | 12 | 10 additional records, 2 also in the primary index |
| Official MCP Registry | 84,196 | 77,597 searchable server names |
| Community MCP repositories | 5,022 | 4,124 searchable repositories |
| Docker MCP Catalog | 315 | 265 searchable products |

The skill links cover 657 distinct GitHub repositories. The community MCP repository count comes from a separate inventory. The 17 bundled guides and 12 additional specialties make up the 29 local skills. MCP listings help you find a server. Using one requires a connection to that server.

See how every source record is accounted for in the [skill inventory](catalog/README.md) and the [MCP inventory](catalog/mcp.md).

## Try it from a terminal

Download and extract the ZIP, or clone the repository with Git. Offline search needs only Python 3.11 or newer. On Windows you can use `py -3.12` in place of `python` if that interpreter is installed.

```sh
git clone https://github.com/ssyunuss/codex-skill-toolbox.git
cd codex-skill-toolbox
python lookup.py search "Blender" --limit 5
python toolbox.py select "check a sticker sheet PDF and its SVG cut lines"
python lookup.py stats
```

Open the `SKILL.md` path for an installed match. A catalog match includes the publisher and a source link. Use `--offset` for the next page or `--skills-dir PATH` to search a specific skills directory. For a task with several deliverables, search each part and combine the guides that cover it.

Run `python lookup.py batch examples/tasks.json my-plan` to search once per deliverable and see which tasks can run in parallel. For server listings from just one snapshot, run `python mcp_catalog.py search "maps" --source community --limit 10`.

## Use it in Codex

```sh
python install.py
```

Open a new Codex chat and type, for example:

> $yerel-beceri-cantasi Check my sticker sheet PDF and SVG cut lines before printing.

The installer copies the guide, search program, catalog and examples into `~/.agents/skills/yerel-beceri-cantasi`. To install for one project, pass its skills directory with `python install.py --skills-dir "/path/to/project/.agents/skills"`. Repeating an identical install is safe. To replace a different version, move the existing toolbox directory to a backup first.

## Try a bundled skill

All 29 guides live under [skills/](skills/). The [delivery runner](workflows/README.md) includes 15 file-producing recipes plus two read-only checks. For example, `python workflows/run.py delivery-workflow --input examples/page-handoff.json --output proofs` assembles two example pages into a CBZ, reopens it and checks the page count. Install Pillow for this example.

| Skill | Input | Output |
| --- | --- | --- |
| [Print-and-cut preflight](skills/vector-print-cut-preflight/SKILL.md) | Print PDF, cut SVG and job dimensions | Alignment and geometry checks for the print handoff |
| [Volunteer shifts](skills/volunteer-shift-planner/SKILL.md) | Shift demand and volunteer availability | A qualified roster or an infeasible-schedule report |
| [Braille embossing](skills/turkish-braille-embosser/SKILL.md) | Plain text for the included grade 1 table | Embosser-ready BRF and a Unicode proof |
| [Irrigation hydraulics](skills/irrigation-network-hydraulics/SKILL.md) | EPANET pipe network scenarios | Pressures and flows for comparison |
| [Weaving draft](skills/handloom-weaving-draft/SKILL.md) | Threading, tie-up, treadling and yarn colors | WIF draft, loom rows and a PNG drawdown |
| [Music engraving](skills/musicxml-score-delivery/SKILL.md) | An original score | Editable MusicXML, MIDI and a rendered score |
| [Animation review](skills/local-vector-lottie-loop-review/SKILL.md) | A local vector animation | Rendered frames for checking the loop |
| [Reference render review](skills/reference-render-review/SKILL.md) | Paired reference and candidate views | Comparison boards and landmark measurements |
| [Comic page delivery](skills/translated-comic-page/SKILL.md) | A page image and supplied translations | Editable lettering, composited page and CBZ |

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

Keep the checkout at this location, then open a new chat. Use `search_all` for the offline catalogs, `select_for_task` for skills, or `list_configured_servers` for names and enabled flags from your own Codex configuration. To query the live official MCP Registry, append `--enable-registry` to the registration command and call `search_mcp_registry` with a public topic. Remove the connection with `codex mcp remove skill-toolbox`.

## Sources and contributions

If your task needs a live application or data source, start with the publisher's setup guide. Examples include editing a scene in [Blender](https://www.blender.org/lab/mcp-server/), reading a design in [Figma](https://developers.figma.com/docs/figma-mcp-server/), finding satellite datasets in [NASA Earthdata](https://github.com/nasa/earthdata-mcp), and retrieving development indicators from [World Bank Data360](https://worldbank.github.io/data360-mcp/). Each uses a separate connection. For client configuration and custom Codex profiles, see the [MCP guide](mcp/README.md).

The [catalog](catalog/skills.json) contains upstream guide identifiers, topics and source links. The MIT license covers this project's original code, guides and examples. Linked guides and optional engines retain their publishers' terms. See the [contribution guide](CONTRIBUTING.md) to add a source or runnable skill.
