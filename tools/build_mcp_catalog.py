"""Build public discovery files from two local, publicly sourced inventory snapshots.

Give the official registry snapshot and the community repository snapshot as positional
arguments. Each published record contains its public upstream identifier and controlled
topic labels. Source contents, launcher instructions and remote addresses stay out.
"""

import argparse
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import re
import unicodedata
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parents[1]
PUBLIC_NAME = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._-]*/[a-zA-Z0-9][a-zA-Z0-9._-]*")
# Match a recognizable public capability or product in the server identity. The
# workload terms below also supply search vocabulary without copying descriptions.
VOCABULARY = {
    "3d modeling": "blender freecad openscad threejs cadquery solidworks rhino sketchup onshape trimesh gltf glb sculpting meshing cad 3d blockbench unity3d mesh",
    "avatar and game development": "vrchat avatar avatars godot unity unreal roblox minecraft gamedev gaming steam videogame esports game games pokemon chess tabletop rpg",
    "graphics and design": "figma penpot inkscape illustrator photoshop krita gimp canva affinity procreate aseprite drawing illustration typography fonts font vector pixelart icon icons color colour palette diagram diagrams art museum museums pantone indesign graphic graphics photo photography svg image images storyboard",
    "video animation and rendering": "video ffmpeg youtube vimeo reels animation animate lottie subtitle subtitles captions rendering render compositor davinci premiere aftereffects footage screenplay cinema movie movies film films",
    "music audio and speech": "music audio synth midi synthesizer spotify lyrics podcast podcasts radio waveform recording transcription speech voice piano guitar reaper ableton tidal bandcamp musicbrainz shazam soundcloud sound",
    "documents and publishing": "pdf document documents docx word docbook markdown latex typst pandoc epub powerpoint slides presentation presentations book books isbn kindle zotero bibliography citation citations typography manuscript ocr tesseract inpaint lettering press publisher publishing newspaper news magazine print printer sticker",
    "translation and languages": "translate translator translators translation translations deepl dictionary dictionaries thesaurus localization localisation language languages linguistic vocabulary duolingo pronunciation turkish japanese chinese korean",
    "spreadsheets and reporting": "sheet sheets spreadsheet spreadsheets excel xlsx csv tableau dashboard dashboards report reports chart charts metabase airtable powerbi pivot reporting",
    "data and databases": "postgres postgresql sqlite mysql mariadb sql nosql mongodb supabase redis neo4j bigquery snowflake duckdb clickhouse influxdb databricks elasticsearch typesense weaviate qdrant milvus firestore pandas parquet graphql dataset datasets analytics statistics datawarehouse dbt db database databases dataviz",
    "maps and location": "map maps mapping geocoding geospatial gis geojson cartography qgis arcgis osm openstreetmap mapbox maplibre geocoder directions geocache geography places address",
    "weather climate and environment": "weather climate meteorology rainfall forecast solar renewable ecology environment recycling sustainability airquality hydrology irrigation drought flood emissions carbon earthquake wind energy water",
    "education and learning": "teacher teaching student students classroom lessons tutor tutoring university universities school schools college campus moodle quiz quizzes curriculum kindergarten educational education learning coursera edx flashcard flashcards anki study exam textbook algebra calculus maths mathematics",
    "time and measurement": "time clock timezone timezones stopwatch conversions converter measurement units temperature distance stopwatch timer calendar",
    "science and astronomy": "astronomy astronomy telescope planet solar stellar exoplanet astrophysics astrophotography nasa astronomy observatory cosmology stargazing physics mathematics math formula statistics geometry geoscience earthquake astronomy arxiv scholarly crossref openalex dblp research scholar journal science",
    "software development": "git github gitlab bitbucket commits jira linear vscode xcode androidstudio pycharm jetbrains gradle maven npm pypi yarn pnpm nuget csharp python rust golang typescript javascript fastapi django react nextjs vue angular flutter svelte java kotlin scala compiler linter lint linting playwright cypress jest vitest pytest coverage unittest debugging codebase devtools software developer developers programming repositories changelog release docs documentation api sdk terraform docker kubernetes helm ansible cloudformation aws azure gcp vercel netlify supabase cloudflare devops cicd sentry grafana prometheus",
    "writing and knowledge": "docs wikipedia wikidata wiki wiktionary notion obsidian logseq confluence notes note notebook notebooks memos bookmarks journaling writing writer content editorial knowledge library libraries archive archives literature documents",
    "business and project management": "task tasks project projects monday asana trello kanban basecamp teamwork todo todoist scheduling planning roadmap issue issues team teams workspace productivity workspaces freelance freelancer invoice invoices business companies company startup entrepreneurship inventory procurement supplier suppliers sales salesforce crm hubspot zoho pipedrive freshdesk zendesk support ticket tickets helpdesk workplace",
    "calendar and communication": "calendar calendars calendly meeting meetings appointment appointments slack zoom discord telegram whatsapp teams gmail mail email inbox imap outlook contact contacts scheduling reminder reminders newsletter newsfeeds rss notification notifications messenger",
    "accounting finance and commerce": "accounting accountancy ledger xero quickbooks payroll bookkeeping budget budgeting tax taxes accounting invoice banking bank banks currency currencies exchange forex equity equities stock stocks funds bonds portfolio investment finance financial fintech pricing price prices market markets trading retail product products shop ecommerce commerce shopify woocommerce ebay amazon etsy stripe paypal square payments orders coupon coupons shopping warehouse discounts expenses receipt receipts",
    "travel sports and leisure": "travel flights flight airport airports airline airlines rail train transit bus hotel hotels tourism trip trips route journey hiking cycling bike bicycle cycling booking restaurant restaurants food cooking recipe recipes wine coffee sports sport football baseball basketball cricket soccer nba nfl nhl mlb chess hiking marathon fitness itinerary",
    "accessibility and civic information": "accessibility accessible braille a11y wcag disability accessible civic census government municipal municipality election legislation parliament legislation statute court courts legislation legal regulations jurisdiction zoning tax justice publicdata",
    "files and storage": "files file filesystem folders storage drive dropbox onedrive gdrive gcs s3 box backup backups sync pdf zip archive folder upload downloads",
    "industrial crafts and engineering": "robotics arduino esp32 raspberrypi electronics homeassistant smarthome homekit furniture fabrication woodworking ceramics textiles textile weaving knitting loom handloom sewing stitch gcode cnc printing 3dprint engineering plc industrial manufacturing factory production",
    "marketing and websites": "marketing website websites wordpress drupal seo advertising ads campaign campaigns analytics social tiktok instagram pinterest linkedin facebook mastodon bluesky contentful sanity webflow shopify",
    "public services and daily life": "housing realestate property rental rentals vehicle vehicles automotive transport transportes logistics delivery freight jobs hiring hr career careers volunteer charity school garden agriculture farming plants nutrition meal meals grocery groceries postal postcode library public museum theatre performance marketplace",
    "health and personal wellbeing": "wellbeing wellness fitness nutrition sleep activity meditation habit habits yoga pharmacy clinics appointment scheduling workout training running marathon cycling diet calories",
    "public health reporting": "publichealth surveillance epidemiology epidemiological incidence mortality vaccination prevalence healthcare hospital hospitals prefecture prefectural",
    "ecology and natural history": "herbarium biodiversity taxonomy taxonomic species habitat ornithology botany wildlife ecology inaturalist gbif conservation observations ornithological",
    "defensive software maintenance": "patch patches updates advisories advisory osv ghsa sbom dependencies compliance dependabot remediation",
    "public archives and local administration": "court tribunal transit taxes records permit municipality prefecture city cityhall statute legislature publicdata address isbn census heritage translation journal patent patents trademark archive registry filings council district sefaz detran prefeitura tribunal prefeitura municipio licitacao tributo fiscal impostos economico",
    "arts and humanities": "arts history anthropology philosophy philology literature fiction poetry essay theatre theater museums religion culture festival festivals instruments knitting yarn knitting genealogy family drawing artwork writing exhibition gallery galleries",
    "productivity and planning": "planning planner plans reminder reminders schedule schedules organizer organising organizing workflow workflows notes tickets tasks deadline deadlines agenda timesheet project invoicing estimates vendor suppliers housing permits checklist reviews drafting",
}


# Withhold entries whose source metadata signals an unrelated sensitive scope,
# private information, a cross-server launcher, directory, or indeterminate use.
REVIEW = re.compile(
    r"penetrat|pentest|red[ _-]?team|offensiv|vulnerab|intrus|exploit|inject|payload|brute[ _-]?force|"
    r"malware|ransom|shellcode|backdoor|credential|phish|cobalt[ _-]?strike|burp[ _-]?suite|burpsuite|"
    r"metasploit|sqlmap|nuclei|gobuster|nmap|masscan|shodan|censys|hacker|hacking|hacktool|hackthebox|"
    r"cyber.?range|command.?and.?control|reverse.?shell|reverse.?engineer|password.?crack|attack|"
    r"evasion|bypass|enumerat|pwn|rootkit|subdomain|port.?scan|network.?scan|packet.?sniff|"
    r"adversar|reconnais|scrap.*leak|doxx?|stalkerware|security[ _-]+tool|cybersecurity|"
    r"kill[ _-]?chain|att\s*&\s*ck|tactics.?techniques.?procedures|counter.?intrusion|"
    r"people.?search|person.?search|face.?recognition|facial.?recognition|de.?anonym|"
    r"reverse (?:phone|email|address) lookup|identify (?:anyone|individuals|people) by|"
    r"(?:track|surveil) (?:anyone|individuals|private persons)|identity enrichment|data broker|"
    r"hashcat|mimikatz|hydra.?tool|wireshark|packet.?capture|credential|\b(?:burp|ffuf|johntheripper|"
    r"impacket|zmap|amass|hydra|nikto|recon|nessus|nuclei|ncat|mitm|botnet|keylog\w*)\b|"
    r"firearm|weapons?|gunsmith|ammunition|explosive|missile|munitions?|grenade|ballistic|"
    r"rifle|shotgun|pistol|detonat|gunpowder|ordnance|military|battlefield|target.?acquisition|"
    r"bioweapon|pathogen|virolog|virus|viruses|viral|virulen|toxin|plasmid|crispr|oligonuc|"
    r"nucleotide|nucleic|microb|genom|geneti|biolog|biotech|biochem|bioinformat|molecular|"
    r"syntheti[cs].?bio|protein.?design|gene.?edit|[Dd][Nn][Aa].?synth|peptid|gibson.?assembl|"
    r"\b(?:weapon|guns?|hack|ammo|dna|rna|gene|ctf|osint|recon|kali|cve|cves|c2|ssrf|xss)\b|"
    r"渗透|滲透|入侵|漏洞|攻击|攻擊|恶意|惡意|武器|枪械|槍械|炸药|炸藥|病毒|基因|病原|"
    r"해킹|악성|침투|무기|병원체|유전자|脆弱性|侵入|兵器|病原体|遺伝子|"
    r"взлом|уязвим|эксплойт|оружи|вирус|патоген|проникнов|silah|saldiri|genetik|"
    r"arsenal|pentesti|intrusion|ofensiv|armament|explosif|vulnerab|intrusion|piratage|penetracion|"
    r"aggregator of|aggregate.?mcp|awesome.?mcp|mcp.?registry|mcp.?marketplace|mcp.?director|"
    r"directory of (?:all |other )?(?:mcp|tools|agents)|any mcp server|arbitrary mcp|"
    r"ignore (?:all |any )?(?:previous|prior)|system prompt|jailbreak|"
    r"private key-----|(?:password|api.?key|secret|token)\s*[:=]\s*\S+|(?:gh[pousr]_|AKIA|sk[-_])\w{12,}",
    re.I,
)
INTERNAL = re.compile(r"\b(?:localhost|internal[- ]only|internal use only|private repository|private[- ]only)\b|127\.0\.0\.1|192\.168\.", re.I)
ROUTING_SENSITIVE = re.compile(
    r"\b(?:security|forensics?|defen[sc]e|surveillance|network security|malicious|red teaming|"
    r"bioengineering|laboratory|chemistry|biomedical|wet lab|drones?|unmanned|military|"
    r"arbitrary (?:command|code|target|tool)|remote shell|osint|tor network|proxy pool|"
    r"fingerprint|reconnaissance|intelligence gathering|data exfiltration|payloads?|"
    r"automated exploitation|hacking|defeating|passwords?|terminal access|execute commands)\b", re.I)
SAFE_PURPOSE = {
    "defensive software maintenance": re.compile(
        r"\b(?:security advisories|(?:patch|dependency|update|sbom) (?:inventory|status|reporting)|"
        r"published (?:vulnerability|security) advisories|dependency updates|licen[sc]e compliance|"
        r"software bill of materials|security release notes|vulnerability advisories|patch management)\b"),
    "ecology and natural history": re.compile(
        r"\b(?:species (?:taxonomy|observations|occurrences|distribution)|taxonomic (?:names|catalog|classification)|"
        r"wildlife conservation|museum specimens|herbarium collections|biodiversity observations|"
        r"biology (?:education|curriculum)|natural history collections)\b"),
    "public health reporting": re.compile(
        r"\b(?:(?:public health|influenza|disease) (?:surveillance|statistics|reports|trends)|"
        r"vaccination (?:coverage|statistics)|epidemiological (?:reports|statistics|data))\b"),
}
# Narrow exceptions require a positive informational purpose and no actionable
# signal. Generic assertions of educational or defensive intent do not qualify.
SOFT_SIGNALS = re.compile(r"vulnerab\w*|cybersecurity|biolog\w*|bioinformat\w*|virus(?:es)?|"
                          r"viral|geneti\w*|genom\w*|\bcves?\b|\bdefen[sc]e\b")
ORDINARY_ACTIVITY = re.compile(
    r"\b(?:converts?|formats?|calculates?|calculators?|summari[sz]es?|compares?|forecasts?|"
    r"transcrib\w*|translat\w*|schedul\w*|bookings?|reservations?|lookups?|searchable|"
    r"find (?:and|a|available)|get (?:live|historic|official|public|real.time)|"
    r"public (?:data|information|service|records|resources)|read.only|metadata|"
    r"unit tests?|code (?:completion|review|analysis|search|formatting)|syntax|lint(?:s|ing)?|"
    r"documentation|website search|semantic search|search engine|local memory|personal memory|"
    r"bookmark|calendar|accessibility|education|compliance|auditing|authentication|"
    r"invoices?|purchas\w*|payments?|bookkeep\w*|forecast\w*|diagnos\w*|appointments?)\b", re.I)
AMBIGUOUS_CAPABILITY = re.compile(
    r"\b(?:multi.?agent|autonomous (?:agent|workflow)|agent swarm|agent framework|agent runtime|"
    r"agent tools|agent orchestration|arbitrary|universal (?:agent|tool)|execute|execution|terminal|shell|"
    r"proxy|proxies|fingerprint|monitor people|enrich profiles?|personal profiles?|location tracking|"
    r"people finder|social graph|person identifier|people lookup|scrap\w*|scan(?:s|ner|ning)?|"
    r"surveil\w*|gather intelligence|threat intel\w*|encrypt\w*|decrypt\w*|"
    r"automation framework|full access|mobile device management|access control|private access|"
    r"infrastructure|cyber|endpoint detection|forensics?|credential\w*|manufactur\w*|"
    r"laborator\w*|chemic\w*|discovery platform|self.modifying|flight controller)\b", re.I)
BOILERPLATE = set("the and are has with without from using uses used have been your for that this which their "
                  "into user users an as of in to it can by a and other all through directly supports support "
                  "enables enabling access provides provide powerful comprehensive tool tools allow allows allowing "
                  "mcp model context protocol api server agents agent tasks task structured fast efficient platform "
                  "performs requests applications application integration integrate seamlessly service services "
                  "various easy real time powered engine functionality features free or on its secure use giving "
                  "offering over including results output information get one external open built based official "
                  "usable local cloud online remote seamlessly robust modern solution for assistant assistants "
                  "retrieve available version flexible standardized standardized private listing test thing "
                  "unclear unspecified integration integrates integrates capability framework unspecified purpose".split())
SOURCE_IDS = {"registry": "official-mcp-registry", "community": "github-community-mcp-repositories",
              "docker": "docker-mcp-catalog"}
REGISTRY_TOPICS = {
    "harita-konum": "maps and location", "hava-iklim": "weather climate and environment",
    "uzay-astronomi": "science and astronomy", "cevre-enerji": "weather climate and environment",
    "ses-muzik": "music audio and speech", "gorsel-tasarim": "graphics and design",
    "video-animasyon": "video animation and rendering", "cad-3b": "3d modeling",
    "erisilebilirlik": "accessibility and civic information", "veri-analizi": "data and databases",
    "belge-pdf": "documents and publishing", "tablo-hesap": "spreadsheets and reporting",
    "yayin-arastirma": "science and astronomy", "urun-proje": "business and project management",
    "takvim-toplanti": "calendar and communication", "iletisim": "calendar and communication",
    "dosya-depolama": "files and storage", "ticaret": "accounting finance and commerce",
    "finans": "accounting finance and commerce", "egitim": "education and learning",
    "dil-ceviri": "translation and languages", "gida": "travel sports and leisure",
    "spor": "travel sports and leisure", "seyahat-ulasim": "travel sports and leisure",
    "haber-yayin": "documents and publishing", "kamu-acik-veri": "accessibility and civic information",
    "bilim-matematik": "science and astronomy",
}
# Broad development and automation categories need evidence in the identity
# or synopsis. Specific source categories also identify ordinary verticals
# whose names do not share our search vocabulary.
AMBIGUOUS = {"Aggregators", "Security", "Biology, Medicine and Bioinformatics", "Code Execution",
             "Cryptography", "Developer Tools", "Command Line", "OS Automation", "Identity", "Coding Agents",
             "Other Tools and Integrations", "Browser Automation", "Research", "Monitoring",
             "Industrial & IoT", "Embedded System", "Aerospace & Astrodynamics"}
COMMUNITY_CATEGORIES = {
    "Finance & Fintech", "Knowledge & Memory", "Communication", "Databases", "Cloud Platforms",
    "Workplace & Productivity", "Marketing", "Art & Culture", "Multimedia Process", "Gaming", "Social Media",
    "Travel & Transportation", "Location Services", "Data Platforms", "File Systems", "E-Commerce", "Sports",
    "Data Science Tools", "Architecture & Design", "Legal", "Version Control", "Customer Data Platforms",
    "Education", "Product Management", "Agreements & Coordination", "Delivery", "Real Estate",
    "Support & Service Management", "Spirituality & Esoterica", "Health & Wellness", "Home Automation",
    "Environment & Nature", "Data Visualization", "Translation Services", "Conversational AI",
    "Text-to-Speech", "end to end RAG platforms", "Accessibility", "Speech-to-Text", "Podcasts", "Jobs",
}


def normalized(text):
    return "".join(c for c in unicodedata.normalize("NFKD", text.casefold())
                   if not unicodedata.combining(c)).replace("ı", "i")


def wordset(text):
    return set(re.findall(r"[^\W_]+", normalized(re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text))))


WORDS = {topic: set(word.split()) for topic, word in VOCABULARY.items()}
GENERIC = set("mcp server software code api sdk data tools developer developers projects project process support "
              "production engineering files file system public research report reports content users service services "
              "source search website web development library libraries reviews task tasks plan plans planning "
              "review marketplace market product products system workflow workflows business use documentation docs".split())


def classify(record, source, mixed_publishers=frozenset()):
    name = record.get("name", "")
    if (not isinstance(name, str) or not PUBLIC_NAME.fullmatch(name) or len(name) > 255
            or ".." in name or name.endswith(".git") or record.get("source") != SOURCE_IDS[source]):
        return "unverified_identity", []
    if source == "community" and record.get("repositoryUrl", "").rstrip("/").casefold() != (
            "https://github.com/" + name).casefold():
        return "unverified_identity", []
    evidence = " ".join(str(record.get(k, "")) for k in
                        ("name", "title", "description", "repositoryUrl", "categories", "advertisedCapabilities"))
    if INTERNAL.search(evidence):
        return "private_or_internal", []
    categories = set(record.get("categories", []))
    normalized_evidence = normalized(evidence).replace("_", " ")
    if (re.search(r"\brmm\b|remote (?:monitoring and management|management platform)", normalized_evidence)
            and re.search(r"\b(?:commands?|scripts?|execute|execution|writable|all endpoints)\b", normalized_evidence)):
        return "needs_scope_review", []
    informational = {topic for topic, rule in SAFE_PURPOSE.items() if rule.search(normalized_evidence)}
    permitted_info = (informational and not REVIEW.search(SOFT_SIGNALS.sub(" ", normalized_evidence))
                      and not categories & {"Aggregators", "Code Execution"}
                      and not re.search(r"\b(?:pen.?test\w*|actively scan|active scanning|network scanning|"
                                        r"scans? (?:hosts|networks|targets)|wet.lab|experimental protocol|"
                                        r"gene editing|genome editing|genetic engineering|sequence design)\b",
                                        normalized_evidence)
                      and not re.search(r"\b(?:engineer|design|synthesis|synthesi[sz]e|mutate|protocol)\w*"
                                        r".{0,30}\b(?:strain|pathogen|sequence|toxin|gene|genome)\b",
                                        normalized_evidence))
    if (categories & {"Aggregators", "Security", "Biology, Medicine and Bioinformatics", "Code Execution"}
            or REVIEW.search(normalized_evidence)):
        if permitted_info:
            return "included", sorted(informational)
        return "scope_or_sensitive", []
    identity_words = wordset(name.split("/", 1)[1])
    title_words = wordset(str(record.get("title", "")))
    named = {topic for topic, vocab in WORDS.items() if (identity_words | title_words) & vocab}
    # Namespaces may publish unrelated verticals. Require direct identity or
    # title evidence for ambiguous entries from mixed-purpose publishers.
    mixed = record.get("publisherNamespace", name.split("/")[0]) in mixed_publishers
    if ROUTING_SENSITIVE.search(normalized_evidence) and (mixed or not named):
        if permitted_info:
            return "included", sorted(informational)
        return "needs_scope_review", []
    # For opaque names, require two different, topic-specific terms in the
    # publisher synopsis. Broad terms like "API" and "project" cannot qualify it.
    synopsis = wordset(str(record.get("description", ""))) - GENERIC
    described = {topic for topic, vocab in WORDS.items() if len(synopsis & vocab) >= 2}
    named.update(described)
    if len(synopsis) >= 3:
        if source == "registry":
            named.update(REGISTRY_TOPICS[c] for c in categories if c in REGISTRY_TOPICS)
        elif not categories & AMBIGUOUS:
            named.update(c.casefold() for c in categories & COMMUNITY_CATEGORIES)
    if not named:
        # An informative synopsis can identify ordinary work in a new subject.
        # Publication of such a record needs no matching subject in VOCABULARY.
        desc = normalized(str(record.get("description", "")))
        substantive = wordset(desc) - BOILERPLATE - GENERIC - identity_words
        cjk_synopsis = bool(re.search(r"[\u3400-\u9fff]{8,}", desc))
        has_purpose = ((len(substantive) >= 3 and len(desc.split()) >= 6) or cjk_synopsis
                       or (len(substantive) >= 2 and ORDINARY_ACTIVITY.search(desc)))
        if not has_purpose:
            return "unclassified", []
        if (ROUTING_SENSITIVE.search(normalized_evidence) or AMBIGUOUS_CAPABILITY.search(normalized_evidence)
                or (mixed and categories & {"genel", "Other Tools and Integrations"}
                    and re.search(r"\b(?:agentic|automation|runner|tools gateway|generic adapter)\b", desc))):
            return "needs_scope_review", []
        if "yazilim" in categories or "Developer Tools" in categories:
            named.add("software development")
        elif "ag-arama" in categories or "Search & Data Extraction" in categories:
            named.add("information search")
        else:
            named.add("other public services")
    return "included", sorted(named)


def write_gzip_json(path, value):
    serialized = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf8")
    with path.open("wb") as fp:
        with gzip.GzipFile(filename="", mode="wb", fileobj=fp, mtime=0) as gz:
            gz.write(serialized)
    return hashlib.sha256(path.read_bytes()).hexdigest()


def identity_digest(name):
    return hashlib.sha256(name.encode("utf-8")).hexdigest()


def build(source, path, output):
    packed = path.read_bytes()
    data = json.loads(gzip.decompress(packed))
    if data.get("source") != SOURCE_IDS[source] or len(data["records"]) != data["recordCount"]:
        raise ValueError("Expected a complete matching public discovery snapshot.")
    counts = Counter()
    mixed_publishers = set()
    for record in data["records"]:
        evidence = normalized(" ".join(str(record.get(k, "")) for k in
                                      ("title", "name", "description", "categories")))
        if REVIEW.search(evidence):
            mixed_publishers.add(record.get("publisherNamespace", record["name"].split("/")[0]))
    rows = []
    excluded = []
    source_ids = {identity_digest(r["name"]) for r in data["records"]}
    if len(source_ids) != len(data["records"]):
        raise ValueError("Expected one record per public source identifier in each input snapshot.")
    for record in data["records"]:
        status, topics = classify(record, source, mixed_publishers)
        if status == "included":
            rows.append([record["name"], topics])
        else:
            excluded.append([identity_digest(record["name"]), status])
        counts[status] += 1
    rows.sort(key=lambda r: r[0])
    excluded.sort()
    included_ids = {identity_digest(row[0]) for row in rows}
    excluded_ids = {row[0] for row in excluded}
    if included_ids & excluded_ids or included_ids | excluded_ids != source_ids:
        raise ValueError("Published and withheld identifiers do not partition the input snapshot.")
    filename = f"mcp-{source}.json.gz"
    public_sha = write_gzip_json(output / filename, rows)
    return {"snapshot_records": len(data["records"]), "fetched_at": data["fetchedAt"],
            "mixed_publishers_screened": len(mixed_publishers),
            "counts": dict(sorted(counts.items())), "file": filename,
            "file_sha256": public_sha, "input_sha256": hashlib.sha256(packed).hexdigest(),
            "identity_set_sha256": hashlib.sha256("\n".join(sorted(source_ids)).encode("ascii")).hexdigest()}, excluded


def github_project(url):
    if not isinstance(url, str):
        return None
    parsed = urlsplit(url)
    parts = parsed.path.strip("/").split("/")
    if parsed.scheme != "https" or parsed.netloc.casefold() != "github.com" or len(parts) < 2:
        return None
    name = "/".join(parts[:2]).removesuffix(".git")
    return name if not parsed.query and not parsed.fragment and PUBLIC_NAME.fullmatch(name) and ".." not in name else None


DOCKER_TOPICS = {"devops": "software development", "database": "data and databases",
                 "blockchain": "accounting finance and commerce", "commerce": "accounting finance and commerce",
                 "payments": "accounting finance and commerce", "knowledge": "writing and knowledge",
                 "productivity": "productivity and planning", "search": "information search"}


def build_docker(path, community_snapshot, community_exclusions, output, retrieved):
    packed = path.read_bytes()
    inventory = json.loads(packed)
    if inventory.get("name") != "docker-mcp" or inventory.get("version") != 3:
        raise ValueError("Expected the complete Docker MCP Catalog v3 JSON.")
    entries = inventory["registry"]
    community_data = json.loads(gzip.decompress(community_snapshot.read_bytes()))
    previous = community_data["dockerCatalog"]
    known = {r["catalogId"]: r for r in previous["records"] + previous["products"]}
    # Match the full catalog to the retained historical products and repository associations.
    if not set(known) <= entries.keys() or len(entries) != previous["listingCount"]:
        raise ValueError("The two inputs represent different Docker catalog populations.")
    community_ids = {r["name"].casefold(): r["name"] for r in community_data["records"]}
    public_community = {r[0].casefold() for r in json.loads(gzip.decompress(
        (output / "mcp-community.json.gz").read_bytes()))}
    community_review = dict(community_exclusions)
    rows, excluded = [], []
    counts = Counter()
    all_repos, released_repos = set(), set()
    repo_count = public_repo_count = 0
    for product, spec in sorted(entries.items()):
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", product) or ".." in product:
            raise ValueError("Unexpected Docker product identifier.")
        repo = github_project(spec.get("upstream")) or github_project(spec.get("source"))
        if repo:
            all_repos.add(repo.casefold())
            repo_count += 1
        if product in known:
            old = known[product].get("repositoryUrl", "").removeprefix("https://github.com/").casefold()
            if old != (repo or "").casefold():
                raise ValueError("Historical and full Docker source disagree on a repository relation.")
        info = spec.get("metadata") or {}
        record = {"name": "docker/" + product, "title": spec.get("title") or product,
                  "source": SOURCE_IDS["docker"], "description": spec.get("description") or "",
                  "repositoryUrl": ("https://github.com/" + repo) if repo else "",
                  "categories": [info.get("category", ""), *(info.get("tags") or [])],
                  "advertisedCapabilities": " ".join(str(tool.get("name", "")) for tool in
                                                     spec.get("tools") or [] if isinstance(tool, dict))}
        status, topics = classify(record, "docker")
        if status == "unclassified" and info.get("category") in DOCKER_TOPICS:
            # A short synopsis can still have concrete evidence in Docker's
            # declared methods, subject tags and source category.
            capability = normalized(" ".join((product, record["description"],
                                              record["advertisedCapabilities"]))).replace("_", " ")
            if ((info.get("tags") or record["advertisedCapabilities"])
                    and not ROUTING_SENSITIVE.search(capability) and not AMBIGUOUS_CAPABILITY.search(capability)):
                status, topics = "included", [DOCKER_TOPICS[info["category"]]]
        if status == "included" and product not in known:
            status = "prior_scope_review"
        if status == "included" and repo:
            original = community_ids.get(repo.casefold())
            if original and community_review.get(identity_digest(original)) in {
                    "scope_or_sensitive", "needs_scope_review", "private_or_internal"}:
                status = "needs_scope_review"
        counts[status] += 1
        if status == "included":
            rows.append([product, topics, repo])
            if repo:
                released_repos.add(repo.casefold())
                public_repo_count += 1
        else:
            excluded.append([identity_digest(product), status])
    excluded.sort()
    source_ids = {identity_digest(product) for product in entries}
    if ({identity_digest(row[0]) for row in rows} | {row[0] for row in excluded}) != source_ids:
        raise ValueError("Docker catalog product coverage differs from the input.")
    filename = "mcp-docker.json.gz"
    return {"snapshot_records": len(entries), "fetched_at": retrieved, "counts": dict(sorted(counts.items())),
            "file": filename, "file_sha256": write_gzip_json(output / filename, rows),
            "input_sha256": hashlib.sha256(packed).hexdigest(),
            "identity_set_sha256": hashlib.sha256("\n".join(sorted(source_ids)).encode("ascii")).hexdigest(),
            "historical_retained_product_ids": len(known), "historical_capture_sha256": previous["sha256"],
            "historical_fetched_at": previous["fetchedAt"], "raw_products_with_repository": repo_count,
            "raw_distinct_repositories": len(all_repos), "raw_overlap_community": len(all_repos & community_ids.keys()),
            "published_products_with_repository": public_repo_count,
            "published_distinct_repositories": len(released_repos),
            "published_overlap_community": len(released_repos & public_community)}, excluded


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("registry_snapshot", type=Path)
    parser.add_argument("community_snapshot", type=Path)
    parser.add_argument("docker_snapshot", type=Path, help="Full public Docker MCP Catalog v3 JSON")
    parser.add_argument("--docker-retrieved", required=True, help="UTC retrieval timestamp for the full Docker JSON")
    parser.add_argument("--output", type=Path, default=ROOT / "catalog")
    args = parser.parse_args()
    args.output.mkdir(exist_ok=True, parents=True)
    sources = {}
    exclusions = {}
    for source, path in (("registry", args.registry_snapshot), ("community", args.community_snapshot)):
        sources[source], exclusions[source] = build(source, path, args.output)
    sources["docker"], exclusions["docker"] = build_docker(
        args.docker_snapshot, args.community_snapshot, exclusions["community"], args.output, args.docker_retrieved)
    ledger = "mcp-coverage-ledger.json.gz"
    ledger_sha = write_gzip_json(args.output / ledger, {"schema": 1, "sources": exclusions})
    manifest = {"schema": 1, "classification": "public-identity-and-topic-v1", "sources": sources,
                "coverage_ledger": {"file": ledger, "file_sha256": ledger_sha,
                                    "excluded_records": sum(len(entries) for entries in exclusions.values())}}
    (args.output / "mcp-manifest.json").write_bytes(
        (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode("utf8"))
    for source, listing in sources.items():
        print(source, listing["snapshot_records"], listing["counts"])


if __name__ == "__main__":
    main()
