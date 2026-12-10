"""Rebuild the public metadata snapshot from the original inventory and search index."""

import argparse
import csv
import hashlib
import json
import re
from collections import Counter
from pathlib import Path, PurePosixPath
from urllib.parse import quote


# Publisher topics are broad labels. The search engine ranks a guide's own
# name above these labels. Publisher names and guide identifiers are upstream.
PUBLISHERS = {
    "3d blender modeling rendering": (
        "arjun988/blender-skills RobLe3/cc-blender-skill EL4CTEO/blender-skills "
        "majidmanzarpour/blender-game-skills elithril/blender-kiln ozanzeng/blender-LPM-skill"
    ),
    "3d unity game development": "Unity-Technologies/skills",
    "3d graphics webgl": "CloudAI-X/threejs-skills",
    "illustration comics publishing": "diegochagas/comic-skills",
    "graphic-design layout typography": (
        "feimacode/open-design-agent-kit thedesignproject/agent-skills "
        "dembrandt/dembrandt-skills meodai/skill.color-expert"
    ),
    "design interface accessibility": (
        "ehmo/platform-design-skills ibelick/ui-skills pbakaus/impeccable "
        "emilkowalski/skills nextlevelbuilder/ui-ux-pro-max-skill"
    ),
    "motion animation video": (
        "remotion-dev/skills greensock/gsap-skills LottieFiles/motion-design-skill "
        "csthink/dashmotion krisyangdev/motionboard"
    ),
    "media creative production": "fal-ai-community/skills transloadit/skills Comfy-Org/comfy-skills",
    "music audio production": "bitwize-music-studio/claude-ai-music-skills NoizAI/skills",
    "education teaching learning": "GarethManning/education-agent-skills",
    "product strategy planning": "deanpeters/Product-Manager-Skills phuryn/pm-skills",
    "marketing communications": (
        "indranilbanerjee/digital-marketing-pro aaron-he-zhu/aaron-marketing-skills "
        "coreyhaines31/marketingskills AgriciDaniel/claude-seo"
    ),
    "commerce retail operations": "nexscope-ai/eCommerce-Skills checkout-page/ecommerce-skills",
    "accounting finance bookkeeping": "openaccountants/openaccountants",
    "database analytics": "qdrant/skills prisma/skills redis/agent-skills coupler-io/skills",
    "documents extraction": "xberg-io/xberg",
    "writing translation": "Koloyaaa/foreign-academic-translator-skill",
    "notes knowledge-management": "obsidianmd/obsidian-skills",
    "research literature": "Weizhena/Deep-Research-skills",
    "publishing diagram": "Agents365-ai/drawio-skill",
    "developer mobile": "android/skills expo/skills Cap-go/capgo-skills flutter/skills",
    "developer frontend": "vercel-labs/agent-skills angular/skills Simon-He95/markstream-vue",
    "developer testing": "AvdLee/Swift-Testing-Agent-Skill testdino-hq/playwright-skill fishzjp/qa-skills",
    "developer observability": "ollygarden/opentelemetry-agent-skills",
    "developer software-engineering": "mattpocock/skills",
    "documents productivity": "anthropics/skills googleworkspace/cli",
    "geospatial mapping": "mapbox/mapbox-agent-skills",
}
SOURCES = {repo: topics.split() for topics, repos in PUBLISHERS.items() for repo in repos.split()}
SOFTWARE_GUIDES = {
    "python-testing-patterns", "python-project-structure", "python-performance-optimization",
    "python-packaging", "python-observability", "python-error-handling", "python-design-patterns",
    "python-code-style", "typescript-advanced-types", "nodejs-backend-patterns",
    "sql-optimization-patterns", "data-storytelling", "fastapi-templates",
}
SOURCES["wshobson/agents"] = ["developer", "software-engineering"]
FINANCE = re.compile(r"bookkeep|invoic|reconcil|payroll|statement|ledger|budget|freelanc|cash.flow")
OMIT = re.compile(
    r"\b(?:exploit\w*|ransomware|malware|phishing|jailbreak\w*|weapon\w*|gun|rifle|"
    r"ammunition|missile\w*|bomb|explosive\w*|firearm\w*|warfare|attack|penetration|"
    r"payload|pathogen\w*|bioweapon\w*|viral.vector|virology|virolog\w*|virus|"
    r"crispr|gene.edit\w*|synthesis.screen\w*|scrap\w*|spam\w*|credential.harvest\w*|"
    r"bypass\w*|evasion|impersonat\w*|deepfake\w*|astroturf\w*|torrent\w*)\b",
    re.IGNORECASE,
)
IGNORED_PATHS = {".git", "node_modules", "__pycache__", "tests", "fixtures", "examples", "testdata"}
NAME = re.compile(r"[\w][\w. -]{0,99}", re.UNICODE)
# The two privilege mentions in this exact guide are OS language-pack examples.
REVIEWED_SIGNALS = {("xberg-io/xberg", "59772cb07a9f83b61e14e0f1375566607add5cfff524ff4b05c4c4dd0f0410ab")}
TERMS = {
    "accessibility": r"\baccessibility\b|screen reader",
    "animation": r"\b(?:animation|keyframes?)\b", "rigging": r"\brigging\b|weight painting",
    "shader": r"\bshaders?\b", "modeling": r"\b(?:modelling|modeling|retopology)\b",
    "texture": r"\btextures?\b", "typesetting": r"\b(?:typesetting|lettering)\b",
    "ocr": r"\bocr\b", "inpainting": r"\binpaint(?:ing)?\b",
    "translation": r"\btranslat(?:e|ion|ing)\b", "spreadsheet": r"\b(?:spreadsheet|excel|xlsx)\b",
    "presentation": r"\b(?:presentations?|slide deck|powerpoint)\b", "pdf": r"\bpdfs?\b",
    "testing": r"\b(?:tests?|testing|unit tests?)\b", "typography": r"\btypography\b",
    "audio": r"\baudio\b", "video": r"\bvideos?\b", "image": r"\bimages?\b",
    "invoice": r"\binvoices?\b", "budget": r"\bbudget(?:ing)?\b",
    "dashboard": r"\bdashboards?\b", "visualization": r"\bvisuali[sz]ation\b",
    "curriculum": r"\bcurricul(?:um|a)\b", "lesson": r"\blessons?\b",
    "ecommerce": r"\becommerce\b|\be commerce\b", "client": r"\bclients?\b",
    "freelance": r"\bfreelanc(?:e|er|ing)\b", "database": r"\bdatabases?\b",
}


def guide_path(source, local_path):
    parts = PurePosixPath(local_path.replace("\\", "/")).parts
    owner, repo = source.split("/")
    for pos in range(len(parts) - 2):
        if (parts[pos].lower(), parts[pos + 1].lower()) != (owner.lower(), repo.lower()):
            continue
        tail = parts[pos + 2:]
        if (tail[-1] != "SKILL.md" or any(p.lower() in IGNORED_PATHS or p in {"..", "."}
                                           or not re.fullmatch(r"[\w .@+()-]+", p) for p in tail)):
            return None
        return "/".join(tail)
    return None


def pinned_paths(reports):
    pins = {}
    if reports is None:
        return pins
    for report_path in reports.glob("*.json"):
        report = json.loads(report_path.read_text(encoding="utf-8-sig"))
        if not isinstance(report, dict):
            continue
        source, commit = report.get("source"), report.get("commit", "")
        if source not in SOURCES or not re.fullmatch(r"[0-9a-f]{40}", commit or ""):
            continue
        for skill in report.get("packages", []):
            folder = skill.get("folder", "")
            path = "SKILL.md" if folder in {"", "."} else folder.rstrip("/") + "/SKILL.md"
            pins[source, skill.get("normalizedPrimarySHA256"), path] = commit
    return pins


def checkout_pin(repo_cache, source, local_file, path, digest):
    """Resolve a historical object only if its origin and normalized content match."""
    from dulwich.object_store import tree_lookup_path
    from dulwich.repo import Repo
    from dulwich.errors import NotGitRepository

    root = Path(local_file).parents[len(PurePosixPath(path).parts) - 1]
    if root not in repo_cache:
        repo_cache[root] = None
        try:
            repo = Repo(str(root))
            origin = repo.get_config().get((b"remote", b"origin"), b"url").decode("utf-8")
            normalized = origin.removesuffix("/").removesuffix(".git").lower()
            if normalized in {f"https://github.com/{source.lower()}", f"git@github.com:{source.lower()}"}:
                commit = repo[repo.head()]
                repo_cache[root] = (repo, commit)
            else:
                repo.close()
        except (KeyError, OSError, ValueError, NotGitRepository):
            pass
    if repo_cache[root] is None:
        return None
    repo, commit = repo_cache[root]
    try:
        _, blob_id = tree_lookup_path(repo.__getitem__, commit.tree, path.encode("utf-8"))
        content = repo[blob_id].data.decode("utf-8-sig").replace("\r\n", "\n").strip().encode("utf-8")
        if hashlib.sha256(content).hexdigest() == digest:
            return commit.id.decode("ascii")
    except (KeyError, OSError, ValueError, UnicodeError):
        pass
    return None


def build(inventory, index, reports=None, verify_checkouts=False):
    local_rows = json.loads(index.read_text(encoding="utf-8-sig"))
    indexed = {(row["source"], row["sha"]) for row in local_rows}
    pins = pinned_paths(reports)
    candidates = []
    repo_cache = {}
    with inventory.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            source, digest = row["source"], row["content_sha256"]
            name = row["name"].strip()
            if (source not in SOURCES or (source, digest) not in indexed
                    or (row["signals"] and (source, digest) not in REVIEWED_SIGNALS)
                    or not NAME.fullmatch(name) or not re.fullmatch(r"[0-9a-f]{64}", digest)):
                continue
            if source == "openaccountants/openaccountants" and not FINANCE.search(name.lower()):
                continue
            if source == "wshobson/agents" and name not in SOFTWARE_GUIDES:
                continue
            desc = row["description"].replace("_", " ").replace("-", " ")
            path = guide_path(source, row["path"])
            if not path or OMIT.search(name.replace("-", " ") + " " + desc):
                continue
            if name.lower() in {"test", "template", "template-skill", "example-skill"}:
                continue
            reference = pins.get((source, digest, path))
            if reference is None and verify_checkouts:
                reference = checkout_pin(repo_cache, source, row["path"], path, digest)
            reference = reference or "HEAD"
            url = f"https://github.com/{source}/blob/{reference}/{quote(path, safe='/@+-_.')}"
            searchable = name.lower().replace("-", " ") + " " + desc.lower()
            topics = list(dict.fromkeys(SOURCES[source] + [t for t, pat in TERMS.items() if re.search(pat, searchable)]))
            candidates.append((source, name, path, digest, url, topics))
    for cached in repo_cache.values():
        if cached:
            cached[0].close()
    seen_content, seen_names, items = set(), set(), []
    for source, name, path, digest, url, topics in sorted(candidates, key=lambda x: (x[0], x[1], len(x[2]), x[2])):
        key = (source.casefold(), name.casefold())
        if digest in seen_content or key in seen_names:
            continue
        seen_names.add(key)
        seen_content.add(digest)
        items.append({"name": name, "publisher": source, "url": url,
                      "topics": topics, "sha256": digest})
    return items


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", type=Path, required=True, help="Content inventory CSV")
    parser.add_argument("--index", type=Path, required=True, help="Local search index JSON")
    parser.add_argument("--publisher-reports", type=Path, help="Optional source-path and revision evidence")
    parser.add_argument("--verify-checkouts", action="store_true", help="Resolve matching local Git objects with dulwich")
    parser.add_argument("--output", type=Path, default=Path(__file__).resolve().parents[1] / "catalog" / "skills.json")
    args = parser.parse_args()
    items = build(args.inventory, args.index, args.publisher_reports, args.verify_checkouts)
    if not items:
        parser.error("No eligible records found; check the supplied inventory and index")
    args.output.parent.mkdir(exist_ok=True, parents=True)
    rows = [json.dumps(item, ensure_ascii=False, separators=(",", ":")) for item in items]
    args.output.write_text("[\n" + ",\n".join(rows) + "\n]\n", encoding="utf-8")
    print(f"{len(items)} skills from {len(Counter(i['publisher'] for i in items))} repositories")


if __name__ == "__main__":
    main()
