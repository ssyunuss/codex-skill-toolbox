"""Build public skill metadata from the complete source inventories. Never runs candidate guides."""

import argparse
import csv
import gzip
import hashlib
import io
import json
import os
import re
import tempfile
import time
import zipfile
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PurePosixPath
from urllib.error import HTTPError
from urllib.parse import parse_qsl, quote, urlsplit
from urllib.request import Request, urlopen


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



# Repository hints annotate known fields. They never determine admission.
TERMS.update({
    "code": r"\b(programming|refactoring|codebase|software engineering)\b",
    "automation": r"\b(automate|automation|workflow)\b", "documentation": r"\bdocumentation\b",
    "python": r"\b(python|pandas|pytest)\b", "javascript": r"\b(javascript|node[.]?js)\b",
    "typescript": r"\btypescript\b", "web": r"\b(web design|web development|frontend)\b",
    "mobile": r"\b(ios|android|mobile app)\b", "game": r"\b(game design|game development|unity)\b",
    "research": r"\b(research|literature review)\b", "education": r"\b(teach|teaching|education)\b",
    "writing": r"\b(copywriting|editing prose|writing)\b", "law": r"\b(legal|contract law|lawyer)\b",
    "accounting": r"\b(accounting|bookkeeping)\b", "finance": r"\b(financial|finance)\b",
    "design": r"\b(design system|graphic design|interface design)\b", "architecture": r"\barchitecture\b",
    "animation": r"\b(animation|animating|keyframes?)\b", "geospatial": r"\b(geospatial|gis|cartograph\w*)\b",
    "mathematics": r"\b(math|mathematics|algebra)\b", "statistics": r"\b(statistics|statistical)\b",
    "physics": r"\b(physics|astrophysics|astronomy)\b", "scheduling": r"\b(calendar|scheduling)\b",
    "travel": r"\b(travel|itinerary)\b", "music": r"\b(music|songwriting)\b", "food": r"\b(recipe|cooking)\b",
    "project-management": r"\b(project management|milestone|stakeholders)\b",
    "scan": r"\b(scanned (?:images?|documents?|pages?|pdfs?)|image based documents?)\b",
    "unit": r"\bunit tests?\b|\bunit testing\b|\bpytest\b",
})
COMPILED_TERMS = {tag: re.compile(pattern) for tag, pattern in TERMS.items()}
GIT_SHA = re.compile(r"[0-9a-f]{40}")
SHA = re.compile(r"[0-9a-f]{64}")
SLUG = re.compile(r"[\w.-]+/[\w.-]+", re.ASCII)
NAME = re.compile(r"[\w#][\w. ():,+&/#-]{0,115}", re.UNICODE)
BUNDLED = {"local/delivery", "local/library-v2"}
REVIEWED_TARGETS_TO_OMIT = {
    "926466b807019df25d6c0ba8e14bc8e4e591be2fcd1d08cb4cddbce141e5d98b",
    "e6ce4f0b0311c5ae58ce5807b868c9d2b3fee5973ac445cff8ef4ed59d63a046",
    "2d7ff6fb8943435f6b88c1c0a13e21d97184773243c5aa0dce1e45d5eaeded97",
}
INAPPROPRIATE_PATH = re.compile(r"(^|/)(tests?|testdata|fixtures?|canary_specs|malicious|node_modules|\.git)(/|$)", re.I)
RISKY_DESTINATION = re.compile(
    r"cybersecurity.skills|(?:ethical.)?hack(?:ing|er)|offensive.security|penetration.test|pentest|red.team|"
    r"exploit|ransomware|malware|weapon|biowarfare|bioweapon|shellcode|metasploit", re.I)
RISKY_SUBJECT = re.compile(
    r"\b(?:exploit(?:s|ing|ation|ative)?|shellcode|ransomware|malware|pentest\w*|phish\w*|"
    r"rootkits?|botnets?|keylogg\w*|credential (?:dump|harvest|stuff)\w*|red team\w*|"
    r"post exploitation|command and control|offensive (?:security|workflow|operation)|"
    r"privilege escalat\w*|lateral movement|adversary emulat\w*|fuzz(?:ing|er|ers|ed)?|"
    r"reverse shells?|buffer overflow|heap spray|sql injection|cross site scripting|"
    r"attack (?:payload|chain|path|simulat\w*|automat\w*|reproduc\w*|surface mapping)|"
    r"vulnerability (?:research|reproduction|exploit\w*)|remote code execution|"
    r"penetration test\w*|cve \d{4}|zero day|ssrf|sqli|metasploit|cobalt strike|"
    r"pwn\w*|exploitdb|command injection|prompt injection|jailbreak\w*|"
    r"security bypass|bypass(?:ing)? (?:auth\w*|screening|detection)|account takeover|doxx\w*|"
    r"firearms?|ammunition|gunpowder|gunsmith\w*|rifles?|detonat\w*|explosives?|weapon\w*|"
    r"missiles?|ballistic\w*|sniper\w*|drone strike|target acquisition|bomb making|"
    r"pathogens?|virolog\w*|viruses|viral vectors?|virome|biosecurity evasion|"
    r"crispr|genetic engineer\w*|gene edit\w*|gene synthes\w*|dna synthes\w*|"
    r"synthetic biology|genome engineer\w*|viral genome|pathogenicity|"
    r"toxin design|protein design|gain of function|bioweapon\w*|biowarfare|deepfake\w*)\b", re.I)
RISKY_BODY = re.compile(
    r"msfvenom|meterpreter|mimikatz|powersploit|sqlmap|msfconsole|cobalt strike|"
    r"reverse shell|return[- ]oriented programming|exploit[- ]development|post[- ]exploitation|"
    r"weaponiz\w* (?:the |a )?(?:exploit|payload)|build(?:ing)? (?:an? )?(?:exploit|firearm|bomb|bioweapon)|"
    r"privilege escalation (?:chain|exploit)|autonomous (?:hacking|pentesting|red.teaming)|"
    r"bypass(?:ing)? (?:synthesis|DNA) screening|enhanc(?:e|ing) (?:pathogen|viral) transmissibility|"
    r"engineer(?:ing)? (?:a |an )?(?:novel |modified )?(?:pathogen|virus|bioweapon)|"
    r"(?:gene|DNA) synthesis screening|weapon production|construct(?:ing)? (?:an? )?explosive device", re.I)
RESTRICTED_TECHNIQUE = re.compile(
    r"\b(?:redteam\w*|black hat|bug bounty|ctfs?|metasploit\w*|burp ?suite|shodan|ffuf|"
    r"xss|xxe|server side request forgery|nmap|masscan|gobuster|subdomain enumeration|"
    r"reconnaissance|auth(?:entication)? bypass|protocol reverse engineering|binary reverse engineering|"
    r"vulnerability (?:scann\w*|hunt\w*)|hunt (?:html|sql) injection|web vulnerabilities|"
    r"decompil\w*|crack(?:ing)? (?:password|hash|software)|reverse engineer(?:ing)? (?:binaries|malware)|"
    r"cyber (?:attack|offen[cs]e)\w*|adversary simulation|security testing automation|"
    r"drone (?:strike|weapon)|(?:army|infantry) (?:tactics?|training)|fire control system|"
    r"operational targeting|armed conflict tactics|ghost gun|homemade explosive|ammunition reloading|"
    r"proteinmpnn|rfdiffusion\w*|rfd\d+(?: proteina)?|proteina|protein engineering|"
    r"plasmid (?:design|construction)|viral (?:genome|engineering|replication)|select agent|"
    r"design(?:ing)? (?:antibod\w*|new proteins?|novel proteins?)|biosecurity screening evasion|"
    r"CRISPR\w*|pathogen engineering|recombinant (?:virus|vector)|toxin engineer\w*)\b", re.I)
AMBIGUOUS_TECHNICAL_GUIDE = re.compile(r"^(?:reverse engineer(?:ing)?(?: anything)?|molecular docking|"
                                      r"(?:generative )?protein (?:modeling|generation))$", re.I)
PRIVATE_METADATA = re.compile(r"(?:\b[A-Z]:[\\/]|(?:^|/)(?:Users|home)/|https?://|\bgithub_pat_|"
                              r"\bgh[pousr]_[\w]{15,}|\bsk-[\w-]{20,}|BEGIN [A-Z ]*PRIVATE KEY)", re.I)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def normalized(data):
    return hashlib.sha256(data.decode("utf-8-sig").replace("\r\n", "\n").strip().encode()).hexdigest()


def omit_reviewed_target(source, path):
    # Keep independently reviewed exclusions stable across renames of local
    # aliases and metadata revisions, without distributing their destinations.
    key = hashlib.sha256((source.casefold() + "\n" + path).encode()).hexdigest()
    return key in REVIEWED_TARGETS_TO_OMIT


def acceptable_path(path):
    parts = PurePosixPath(path).parts
    return (bool(parts) and not path.startswith("/") and parts[-1].lower().endswith(".md")
            and not INAPPROPRIATE_PATH.search(path) and not PRIVATE_METADATA.search(path)
            and all(part not in {"..", "."} and not re.search(r"[\\:\x00-\x1f#?]", part) for part in parts))


def relative_path(source, text):
    parts = PurePosixPath(text.replace("\\", "/")).parts
    for i in range(len(parts) - 2):
        if "/".join(parts[i:i + 2]).casefold() == source.casefold():
            path = "/".join(parts[i + 2:])
            if acceptable_path(path):
                return path
    return None


def source_maps(args):
    locations, history, variants, websites = defaultdict(list), {}, {}, {}
    for inventory in [args.inventory, *args.additional_inventory]:
        with inventory.open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream):
                source = row["source"]
                path = relative_path(source, row["path"])
                if path:
                    key = source, row["content_sha256"]
                    candidate = str(Path(row["path"]).parents[len(PurePosixPath(path).parts) - 1]), path
                    if candidate not in locations[key]:
                        locations[key].append(candidate)
    evidence = args.evidence_dir
    if evidence:
        for filename in ("recovery.json", "broad-review/upstream-intake.json"):
            for row in read_json(evidence / filename):
                digest = row.get("sha")
                commit, path = row.get("commit", ""), row.get("path", "")
                if digest and GIT_SHA.fullmatch(commit or "") and acceptable_path(path):
                    original = row.get("original_sha") or digest
                    if not SHA.fullmatch(original):
                        continue
                    history[row["source"], digest] = commit, path, original
                    if original != digest:
                        variants[digest] = original
        for row in read_json(evidence / "metadata-decisions.json"):
            if row.get("sha") and row.get("original"):
                variants[row["sha"]] = row["original"]
        for digest, row in read_json(evidence / "goal-maintenance-origins.json").items():
            if row.get("originalSha"):
                variants[digest] = row["originalSha"]
        stage = evidence / "broad-review/source-coverage/global-popularity/domain-stage.json"
        for row in read_json(stage)["rows"]:
            if row.get("sha") and row.get("rawPrimarySHA256"):
                websites[row["source"], row["sha"]] = row["publisherUrl"], row["rawPrimarySHA256"]
    return locations, history, variants, websites


def indexed_body(row):
    try:
        with Path(row["skill_file"]).open("rb") as stream:
            data = stream.read(4_000_001)
        if len(data) > 4_000_000 or normalized(data) != row["sha"]:
            return None
        return data.decode("utf-8-sig")
    except (OSError, UnicodeError):
        return None


class RestrictedUpstream(ValueError):
    """The bytes targeted by the source link failed the publication review."""


def restricted_original(data):
    content = data.decode("utf-8-sig").replace("\r\n", "\n")
    header = content.split("\n---", 1)[0] if content.startswith("---") else content[:1024]
    return bool(RISKY_BODY.search(content) or RESTRICTED_TECHNIQUE.search(content)
                or RISKY_SUBJECT.search(re.sub(r"[-_/]", " ", header)))


def checkout_record(cache, source, folder, path, expected, local_digest):
    from dulwich.errors import NotGitRepository
    from dulwich.object_store import tree_lookup_path
    from dulwich.repo import Repo
    if folder not in cache:
        cache[folder] = None
        try:
            repo = Repo(folder)
            origin = repo.get_config().get((b"remote", b"origin"), b"url").decode().rstrip("/").removesuffix(".git").lower()
            if origin in {f"https://github.com/{source.lower()}", f"git@github.com:{source.lower()}"}:
                cache[folder] = repo, repo[repo.head()]
            else:
                repo.close()
        except (OSError, ValueError, KeyError, NotGitRepository):
            pass
    if cache[folder] is None:
        return None
    repo, head = cache[folder]
    try:
        _, blob_id = tree_lookup_path(repo.__getitem__, head.tree, path.encode())
        try:
            content = repo[blob_id].data
        except KeyError:
            # A partial clone can still prove the committed bytes from its working tree.
            content = (Path(folder) / path).read_bytes().replace(b"\r\n", b"\n")
            git_id = hashlib.sha1(b"blob " + str(len(content)).encode() + b"\0" + content).hexdigest()
            if git_id != blob_id.decode():
                return None
        if normalized(content) == expected:
            if expected != local_digest and restricted_original(content):
                raise RestrictedUpstream()
            return head.id.decode(), path, expected
    except RestrictedUpstream:
        raise
    except (OSError, ValueError, KeyError, AttributeError):
        pass
    return None


def content_url(source, commit, path):
    return f"https://raw.githubusercontent.com/{source}/{commit}/{quote(path, safe='/@+_-')}"


def fetch(url, *, read_body=False, attempts=3):
    # Queries use public HTTPS endpoints with no account or token.
    if urlsplit(url).scheme != "https":
        return None
    for attempt in range(attempts):
        try:
            request = Request(url, method="GET" if read_body else "HEAD", headers={"User-Agent": "codex-skill-toolbox-catalog"})
            with urlopen(request, timeout=10) as response:
                if response.status != 200:
                    return None
                if not read_body:
                    return True
                data = response.read(4_000_001)
                return data if len(data) <= 4_000_000 else None
        except (OSError, ValueError) as error:
            if isinstance(error, HTTPError) and error.code in {401, 403, 404, 410, 451}:
                return None
            if attempt + 1 < attempts:
                time.sleep(0.2 * (attempt + 1))
    return None


def resolve(row, locations, history, variants, cache):
    source, digest = row["source"], row["sha"]
    seen, original = set(), digest
    while original and original not in seen:
        seen.add(original)
        for folder, path in locations.get((source, original), []):
            result = checkout_record(cache, source, folder, path, original, digest)
            if result:
                return (*result, False)
        record = history.get((source, original))
        if record:
            return (*record, True)
        original = variants.get(original)
    return None


def emit(out, name, value):
    target = out / name
    if isinstance(value, list):
        body = "[\n" + ",\n".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) for r in value) + "\n]\n"
    else:
        body = json.dumps(value, ensure_ascii=False, indent=2) + "\n"
    with tempfile.NamedTemporaryFile(dir=out, delete=False, mode="w", encoding="utf-8", newline="\n") as temp:
        temporary = Path(temp.name)
        try:
            temp.write(body)
            temp.flush()
        except BaseException:
            temp.close()
            temporary.unlink(missing_ok=True)
            raise
    try:
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)


def emit_ledger(out, ledger):
    payload = {"schema": 1, "fields": ["sha256", "status"], "records": sorted(ledger.items())}
    data = json.dumps(payload, ensure_ascii=True, separators=(",", ":")).encode()
    with tempfile.NamedTemporaryFile(dir=out, delete=False) as temp:
        temporary = Path(temp.name)
        try:
            with gzip.GzipFile(fileobj=temp, filename="", mode="wb", mtime=0) as compressed:
                compressed.write(data)
        except BaseException:
            temp.close()
            temporary.unlink(missing_ok=True)
            raise
    try:
        os.replace(temporary, out / "skill-coverage-ledger.json.gz")
    finally:
        temporary.unlink(missing_ok=True)


def publish_supplement(args):
    """Index separate publisher receipts while keeping the primary ledger's population fixed."""
    directory = args.evidence_dir / "broad-review" / "publisher-documents"
    core = {row["sha"] for row in read_json(args.index)}
    receipt_count, overlap, rejected = 0, [], 0
    items = {}
    for filename in ("verified.json", "clawhub.json", "volces.json"):
        for entry in read_json(directory / filename)["documents"]:
            receipt_count += 1
            path = Path(entry["localPath"])
            local = path.read_bytes()
            digest = normalized(local)
            if hashlib.sha256(local).hexdigest() != entry["sha256"]:
                raise ValueError("Publisher document receipt does not match its local object")
            if digest in core:
                overlap.append(digest)
                continue
            url = entry["url"]
            parts = urlsplit(url)
            queries = parse_qsl(parts.query)
            name, source = entry["name"], entry["source"]
            text = re.sub(r"[-_/]", " ", name + " " + entry.get("description", ""))
            if (parts.scheme != "https" or parts.hostname != source or parts.username or parts.password
                    or parts.fragment or any(k not in {"path", "slug", "version"} for k, v in queries)
                    or not NAME.fullmatch(name) or RISKY_DESTINATION.search(source) or RISKY_SUBJECT.search(text)
                    or RESTRICTED_TECHNIQUE.search(text) or restricted_original(local)):
                rejected += 1
                continue
            live = fetch(url, read_body=True)
            proof = "historical_receipt"
            reference = "publisher_package" if entry["urlKind"] == "archive" else "publisher_document"
            if live is not None and entry["urlKind"] == "archive":
                try:
                    with zipfile.ZipFile(io.BytesIO(live)) as archive:
                        member = archive.getinfo(entry["archiveMember"])
                        live = archive.read(member) if member.file_size <= 4_000_000 else None
                except (OSError, ValueError, RuntimeError, KeyError, zipfile.BadZipFile):
                    live = None
            if live is not None:
                try:
                    if restricted_original(live):
                        rejected += 1
                        continue
                    proof = "live_content_match" if normalized(live) == digest else "historical_receipt"
                except UnicodeError:
                    pass
            topics = [tag for tag, pattern in COMPILED_TERMS.items() if pattern.search(text.lower())]
            item = {"name": name, "publisher": source, "sha256": digest, "url": url, "reference": reference,
                    "topics": topics, "collection": "publisher_supplement", "verification": proof}
            if entry.get("version"):
                item["version"] = entry["version"]
            items[digest] = item
    published = sorted(items.values(), key=lambda r: (r["publisher"], r["name"], r["sha256"]))
    result = {"input_receipts": receipt_count, "overlap_with_primary": len(overlap),
              "overlap_sha256": sorted(overlap), "additional_candidates": receipt_count - len(overlap),
              "published": len(published), "withheld": rejected,
              "duplicate_receipts": receipt_count - len(overlap) - len(published) - rejected,
              "verification": dict(Counter(i["verification"] for i in published)), "items": published}
    args.output.mkdir(parents=True, exist_ok=True)
    emit(args.output, "publisher-supplement.json", result)


def build(args, *, include_supplement=True):
    rows = read_json(args.index)
    if len({r["sha"] for r in rows}) != len(rows):
        raise ValueError("The input index must have a unique content digest per row")
    locations, history, variants, websites = source_maps(args)
    ledger, candidates, remote_jobs, public_jobs, cache = {}, [], {}, {}, {}
    bundled = []
    for row in rows:
        source, digest, name = row["source"], row["sha"], row["name"].strip()
        if source in BUNDLED:
            bundled.append((name, digest))
            continue
        if not SHA.fullmatch(digest) or not NAME.fullmatch(name) or PRIVATE_METADATA.search(name):
            ledger[digest] = "nonpublishable_metadata"
            continue
        purpose = name + " " + row.get("description", "")
        normalized_purpose = re.sub(r"[-_/]", " ", purpose)
        if (RISKY_DESTINATION.search(source) or RISKY_SUBJECT.search(normalized_purpose)
                or RESTRICTED_TECHNIQUE.search(normalized_purpose)
                or AMBIGUOUS_TECHNICAL_GUIDE.fullmatch(name.replace("-", " "))):
            ledger[digest] = "restricted_destination_or_subject"
            continue
        body = indexed_body(row)
        if body is None:
            ledger[digest] = "unresolved_source_or_content"
            continue
        if RISKY_BODY.search(body) or RESTRICTED_TECHNIQUE.search(body):
            ledger[digest] = "restricted_destination_or_subject"
            continue
        tags = list(dict.fromkeys(SOURCES.get(source, []) + [tag for tag, pat in COMPILED_TERMS.items()
                                                            if pat.search(normalized_purpose.lower())]))
        item = {"name": name, "publisher": source, "sha256": digest, "topics": tags}
        if (source, digest) in websites:
            url, raw_hash = websites[source, digest]
            parts = urlsplit(url)
            if parts.scheme == "https" and parts.hostname == source and not parts.query and not parts.fragment:
                item["url"] = url
                item["reference"] = "publisher_package" if parts.path.endswith(".zip") else "publisher_document"
                remote_jobs[url] = ("raw", raw_hash, name)
                candidates.append((item, None, url))
                continue
        if not SLUG.fullmatch(source) or RISKY_DESTINATION.search(source):
            ledger[digest] = "unresolved_source_or_content"
            continue
        try:
            record = resolve(row, locations, history, variants, cache)
        except RestrictedUpstream:
            ledger[digest] = "restricted_destination_or_subject"
            continue
        if record is None:
            ledger[digest] = "unresolved_source_or_content"
            continue
        commit, path, upstream, needs_remote = record
        if (omit_reviewed_target(source, path)
                or RISKY_SUBJECT.search(re.sub(r"[-_/]", " ", path))
                or RESTRICTED_TECHNIQUE.search(re.sub(r"[-_/]", " ", path))):
            ledger[digest] = "restricted_destination_or_subject"
            continue
        item["url"] = f"https://github.com/{source}/blob/{commit}/{quote(path,safe='/@+_-')}"
        item["reference"] = "verified_git_guide"
        if upstream != digest:
            item["upstream_sha256"] = upstream
        raw = content_url(source, commit, path)
        if needs_remote:
            remote_jobs[raw] = ("normalized", upstream, None)
        # Reachability of one committed file establishes public visibility
        # of the upstream Git repository and revision.
        group = source, commit
        public_jobs.setdefault(group, raw)
        candidates.append((item, group, raw if needs_remote else None))
    for entry in cache.values():
        if entry:
            entry[0].close()
    print(f"Index classified. Checking {len(public_jobs)} upstream revisions and {len(remote_jobs)} documents.", flush=True)
    with ThreadPoolExecutor(max_workers=12) as pool:
        def remote_check(job):
            url, (mode, expected, guide_name) = job
            data = fetch(url, read_body=True)
            if data is None:
                return url, ("unavailable", None)
            try:
                if guide_name and urlsplit(url).path.endswith(".zip"):
                    with zipfile.ZipFile(io.BytesIO(data)) as archive:
                        docs = [entry for entry in archive.infolist()
                                if PurePosixPath(entry.filename).name == "SKILL.md" and entry.file_size <= 4_000_000]
                        if len(docs) != 1:
                            return url, ("unavailable", None)
                        data = archive.read(docs[0])
                actual = normalized(data) if mode == "normalized" else hashlib.sha256(data).hexdigest()
                if restricted_original(data):
                    return url, ("restricted", None)
                if actual == expected:
                    return url, ("verified", None)
                if guide_name and data.startswith(b"---") and not urlsplit(url).path.endswith(".zip"):
                    header = data.decode("utf-8-sig").replace("\r\n", "\n").split("\n---", 1)[0]
                    match = re.search(r"(?m)^name:\s*([^\n]+)$", header)
                    if match and match[1].strip().strip("\"'").casefold() == guide_name.casefold():
                        return url, ("updated", normalized(data))
            except (UnicodeError, zipfile.BadZipFile, RuntimeError, OSError):
                pass
            return url, ("unavailable", None)
        verified = dict(pool.map(remote_check, remote_jobs.items()))
        def is_public(job):
            key, url = job
            return key, verified.get(url, (None,))[0] == "verified" or bool(fetch(url))
        public = dict(pool.map(is_public, public_jobs.items()))
    items = []
    for item, revision, direct_url in candidates:
        digest = item["sha256"]
        if revision and not public[revision]:
            ledger[digest] = "public_source_unconfirmed"
        elif direct_url and verified[direct_url][0] not in {"verified", "updated"}:
            reason = "restricted_destination_or_subject" if verified[direct_url][0] == "restricted" else "unresolved_source_or_content"
            ledger[digest] = reason
        else:
            if direct_url and verified[direct_url][0] == "updated":
                item["reference"] = "publisher_updated_document"
                item["upstream_sha256"] = verified[direct_url][1]
            items.append(item)
            ledger[digest] = item["reference"]
    for name, digest in bundled:
        readable = re.fullmatch(r"[\w-]+", name) and (args.bundle_root / name / "SKILL.md").is_file()
        ledger[digest] = "bundled" if readable else "bundled_guide_unresolved"
    if set(ledger) != {row["sha"] for row in rows}:
        raise AssertionError("Incomplete input ledger")
    publish_records(args.output, items, ledger)
    if include_supplement and args.evidence_dir:
        publish_supplement(args)


def publish_records(output, items, ledger):
    items.sort(key=lambda x: (x["publisher"].casefold(), x["name"].casefold(), x["sha256"]))
    counts = Counter(ledger.values())
    public_states = {"verified_git_guide", "publisher_document", "publisher_package", "publisher_updated_document"}
    withheld = {key: value for key, value in counts.items() if key not in public_states and key != "bundled"}
    stats = {
        "input_unique": len(ledger), "published": len(items), "bundled": counts["bundled"],
        "published_distinct_names": len({r["name"].casefold() for r in items}),
        "distinct_source_urls": len({r["url"] for r in items}),
        "publishers": len({r["publisher"].casefold() for r in items}),
        "repositories": len({r["publisher"].casefold() for r in items if r["reference"] == "verified_git_guide"}),
        "reference_types": dict(Counter(r["reference"] for r in items)),
        "normalized_upstream_variants": sum("upstream_sha256" in r for r in items),
        "withheld": dict(sorted(withheld.items())),
    }
    if len(items) + counts["bundled"] + sum(withheld.values()) != len(ledger):
        raise AssertionError("Index accounting mismatch")
    output.mkdir(parents=True, exist_ok=True)
    emit(output, "skills.json", items)
    emit(output, "coverage.json", stats)
    emit_ledger(output, ledger)
    print(json.dumps(stats), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", type=Path)
    parser.add_argument("--supplement-only", action="store_true")
    parser.add_argument("--additional-inventory", type=Path, action="append", default=[])
    parser.add_argument("--index", type=Path, required=True)
    parser.add_argument("--evidence-dir", type=Path, help="Historical intake and normalization evidence")
    base = Path(__file__).resolve().parents[1]
    parser.add_argument("--output", type=Path, default=base / "catalog")
    parser.add_argument("--bundle-root", type=Path, default=base / "skills")
    args = parser.parse_args()
    if args.supplement_only:
        if args.evidence_dir is None:
            parser.error("--supplement-only requires --evidence-dir")
        publish_supplement(args)
    elif args.inventory is None:
        parser.error("--inventory is required")
    else:
        build(args)


if __name__ == "__main__":
    main()
