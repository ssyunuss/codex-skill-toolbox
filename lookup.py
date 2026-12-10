"""Search the bundled skill guides and the MCP directories without a network connection."""

import argparse
import json
from pathlib import Path
import sys

from mcp_catalog import SOURCES, lookup
from selection_batch import select_batch
from toolbox import search_skills


CATALOG = Path(__file__).resolve().parent / "catalog"


def search_all(query, *, limit=8, offset=0, skills_dirs=None):
    """Return one independently paginated page per source."""
    result = {
        "query": query,
        "skills": search_skills(query, limit=limit, offset=offset, skills_dirs=skills_dirs),
    }
    for source in SOURCES:
        result[source] = lookup(query, source=source, limit=limit, offset=offset)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    search = commands.add_parser("search", help="Search skill and MCP directories in one call.")
    search.add_argument("query")
    search.add_argument("--offset", type=int, default=0)
    batch = commands.add_parser("batch", help="Look up each deliverable in a JSON task list.")
    batch.add_argument("input", type=Path)
    batch.add_argument("output", type=Path, help="New directory for the plan and result pages.")
    for command in (search, batch):
        command.add_argument("--limit", type=int, default=8, help="Page size per source.")
        command.add_argument("--skills-dir", action="append", type=Path, help="Override local skill roots.")
        command.add_argument("--json", action="store_true", help="Print machine-readable results.")
    commands.add_parser("stats", help="Show what was included from each source snapshot.")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf8")
    try:
        if args.action == "stats":
            result = {key: json.loads((CATALOG / name).read_text(encoding="utf8")) for key, name
                      in (("skills", "coverage.json"), ("mcp", "mcp-manifest.json"))}
        elif args.action == "batch":
            result = select_batch(args.input, args.output, lambda query: search_all(
                query, limit=args.limit, skills_dirs=args.skills_dir))
        else:
            result = search_all(args.query, limit=args.limit, offset=args.offset, skills_dirs=args.skills_dir)
    except (OSError, ValueError) as exc:
        parser.exit(2, f"{parser.prog}: {exc}\n")
    if args.action != "search" or args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return
    titles = {"skills": "Skill guides", "registry": "MCP Registry",
              "community": "MCP repositories", "docker": "Docker MCP Catalog"}
    for key in ("skills", *SOURCES):
        page = result[key]
        print(f"{titles[key]} ({page['total']} matches)")
        for item in page["matches"]:
            print(f"  {item['name']}  {item.get('path') or item.get('url') or ''}")
        if page["next_offset"] is not None:
            print(f"  Next page: --offset {page['next_offset']}")


if __name__ == "__main__":
    main()
