"""Search local agent guides and the portable publisher catalog. Uses only the standard library."""

import argparse
import json
import math
import os
import re
import sys
import unicodedata
from collections import Counter
from functools import lru_cache
from pathlib import Path


ROOT = Path(__file__).resolve().parent
CATALOG = ROOT / "catalog" / "skills.json"
# Canonical spelling first. Keep neighboring capabilities independent so a
# search for OCR alone does not become a recommendation for translation.
GROUPS = """
3d 3b
accounting muhasebe
agriculture tarim
analytics analitik analiz analysis
architecture mimari
accessibility erisilebilirlik a11y
animation animasyon animate
anime
audio ses sound soundtrack
avatar avatars karakter character characters
bookkeeping
budget butce butceleme budgeting
braille brayl kabartma
calendar takvim
code kod kodlama programming
client musteri clients
clothing kiyafet clothes
comics comic cizgiroman manga manhwa
curriculum mufredat
dashboard pano dashboards
data veri veriler
database veritabani databases
design tasarim tasarla designing
document belge documents dokuman
draft taslak
drawing cizim draw
education egitim okul
ecommerce eticaret
engineering muhendislik
finance finans
contract sozlesme contracts
delivery teslim teslimat
documentation dokumantasyon belgeleme
email eposta mail
flow debi akis
font fonts yazi-tipi
freelance freelancer freelancers
geospatial cografi gis
game oyun games
graphic grafik graphics
hair sac
hydraulics hidrolik hydraulic
illustration ilustrasyon
image gorsel resim images photo photograph fotograf
inpainting inpaint
interface arayuz ui
irrigation sulama
invoice fatura invoices faturalama
layout yerlesim mizanpaj
label etiket labels sticker stickers
ledger defter
lesson ders lessons
law hukuk legal hukuki
logo amblem
mapping harita haritalama
marketing pazarlama
mathematics matematik algebra cebir
mesh geometri
mobile mobil
modeling modelleme modelle modelling
music muzik song sarki
network ag sebeke
notes notlar
ocr tesseract
payroll bordro
photography fotografcilik
physics fizik
planning planlama
pipe boru pipes
presentation sunum pptx slides powerPoint
print baski printing
pressure basinc
product urun
project proje projects
reconciliation mutabakat reconcile
rendering render renders
report rapor reporting reports
review inceleme incele denetim
recipe tarif yemek
research arastirma
retail perakende
rigging rig iskelet
scan tarama scans scanned taranmis
schedule cizelge takvimleme
shader shaders golgelendirici
shift vardiya nobet shifts
software yazilim
spreadsheet tablo xlsx excel spreadsheets
strategy strateji
statistics istatistik statistical
subtitle altyazi subtitles
teaching ogretim
text metin
testing test tests
unit birim
texture doku textures
timeline zaman-cizelgesi
translation ceviri cevir translate translating translator
turkish turkce
travel seyahat seyahatname
typesetting dizgi lettering typeset
typography tipografi
vector vektor
volunteer gonullu volunteers
visualization gorsellestirme
website websites site sitesi
weaving dokuma weave
loom tezgah handloom
cut kesim kesimli cutting
workflow is-akisi
writing yazarlik
""".strip()


def folding(text):
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)
    text = unicodedata.normalize("NFKD", text.casefold().replace("ı", "i"))
    return "".join(ch for ch in text if not unicodedata.combining(ch))


ALIASES = {}
for group in GROUPS.splitlines():
    first, *variants = group.casefold().split()
    ALIASES.update(dict.fromkeys([first, *variants], first))

STOP = set("""a an and are as at be by can do for from how i in is it me my of on or our
the their this to use using we with you your able add build create find generate improve make need
please select show skills skill task tool tools work write new complete help guide guides implement check
ben benim bir bana bu bunu da de daha en gibi hangi icin ile ilgili istiyorum iyi kullan lazim gerekli
olustur olusturmak hazirla hazirlamak yap yapmak yapabilir yardim ya ve veya ver yeni gereken
bul getir is isi isini olsun calis nasil nasilsa gerekli olarak""".split())
TR_ENDINGS = ("larinda", "lerinde", "larini", "lerini", "lardan", "lerden", "sinda", "sinde",
              "larin", "lerin", "larim", "lerim", "larla", "lerle", "lari", "leri",
              "sini", "sina", "sine", "siyla", "inin", "nin", "nun",
              "lar", "ler", "yla", "yle", "ini", "ina", "ine", "dan", "den", "imi", "umu",
              "min", "im", "um", "si", "su", "yi", "yu", "ya", "ye", "ni",
              "da", "de", "in", "un", "i", "u", "a", "e")
PHRASES = {"cizgi roman": "comics", "yazi tipi": "font", "optik karakter tanima": "ocr",
           "boru hatti": "pipe hydraulics", "is akisi": "workflow", "zaman cizelgesi": "timeline"}
PHRASE_PATTERN = re.compile(r"\b(?:" + "|".join(PHRASES) + r")\b")
TECHNOLOGIES = set("python javascript typescript dart rust julia swift kotlin golang csharp ruby java "
                   "pdf ocr blender unity excel react vue angular postgres redis terraform docker".split())


@lru_cache(maxsize=4096)
def tokens(value):
    value = folding(value)
    value = re.sub(r"\b(?:e[ -]ticaret|e[ -]commerce)\b", "ecommerce", value)
    value = PHRASE_PATTERN.sub(lambda m: PHRASES[m.group()], value)
    value = re.sub(r"['’][a-z]+\b", "", value)
    result = set()
    for word in re.findall(r"[^\W_]+", value):
        if word in STOP or len(word) < 2:
            continue
        if word in ALIASES:
            result.add(ALIASES[word])
            continue
        for ending in TR_ENDINGS:
            stem = word[:-len(ending)]
            if word.endswith(ending) and len(stem) >= 2 and stem in ALIASES:
                word = stem
                break
        result.add(ALIASES.get(word, word))
    return result


def frontmatter(path):
    """Read name and description from the bounded YAML front matter, never the guide body."""
    try:
        with path.open(encoding="utf-8-sig") as stream:
            header = stream.read(16384).splitlines()
    except (OSError, UnicodeError):
        return None
    if not header or header[0].strip() != "---":
        return None
    fields = {}
    current = None
    for line in header[1:]:
        if line.strip() in {"---", "..."} and not line.startswith((" ", "\t")):
            break
        if line.startswith((" ", "\t")) and current and line.strip():
            fields[current] += " " + line.strip()
            continue
        if not line.strip():
            continue
        current = None
        match = re.match(r"^(name|description):\s*(.*?)\s*$", line)
        if match:
            current, value = match.groups()
            fields[current] = "" if value in {">", "|", ">-", "|-", ">+", "|+"} else value
    else:
        return None
    for field, value in fields.items():
        fields[field] = value.strip().strip("\"'").strip()
    if not fields.get("name") or not fields.get("description"):
        return None
    return fields


def default_roots():
    home = Path.home()
    cwd = Path.cwd()
    roots = []
    for directory in (cwd, *cwd.parents):
        roots.append(directory / ".agents" / "skills")
        if directory == home or (directory / ".git").exists():
            break
    roots.extend([home / ".agents" / "skills", Path(os.environ.get("CODEX_HOME") or home / ".codex") / "skills",
                  ROOT / "skills"])
    return list(dict.fromkeys(roots))


def installed_rows(skills_dirs):
    seen = set()
    for root in default_roots() if skills_dirs is None else skills_dirs:
        root = Path(root).expanduser()
        if not root.is_dir():
            continue
        # Support personal/project roots, Codex's .system namespace, or a single skill.
        locations = [root / "SKILL.md", *sorted(root.glob("*/SKILL.md")),
                     *sorted(root.glob(".system/*/SKILL.md"))]
        for path in locations:
            if not path.is_file():
                continue
            fields = frontmatter(path)
            if fields is None or fields["name"].casefold() in seen:
                continue
            seen.add(fields["name"].casefold())
            yield ({"name": fields["name"], "source": "installed", "path": str(path.resolve()), "topics": []},
                   tokens(fields["description"]))


@lru_cache(maxsize=1)
def catalog_rows():
    data = json.loads(CATALOG.read_text(encoding="utf-8"))
    supplement = CATALOG.with_name("publisher-supplement.json")
    if supplement.is_file():
        data.extend(json.loads(supplement.read_text(encoding="utf-8"))["items"])
    return [(dict(item, source="catalog"), tokens(" ".join(item["topics"]))) for item in data]


@lru_cache(maxsize=1)
def catalog_index():
    """Index the snapshot once per Python process, preserving all publisher alternatives."""
    lookup = {}
    names = []
    for idx, (item, terms) in enumerate(catalog_rows()):
        name_words = tokens(item["name"])
        names.append(name_words)
        for word in name_words | terms:
            lookup.setdefault(word, []).append(idx)
    return lookup, names


def ranked(query, skills_dirs):
    wanted = tokens(query)
    if not wanted:
        return []
    entries = []
    lookup, names = catalog_index()
    frequency = Counter({word: len(lookup.get(word, ())) for word in wanted})
    candidate_ids = {idx for word in wanted for idx in lookup.get(word, ())}
    for idx in sorted(candidate_ids):
        item, terms = catalog_rows()[idx]
        name_words = names[idx]
        entries.append((item, name_words, terms, wanted.intersection(name_words | terms)))
    for item, terms in installed_rows(skills_dirs):
        name_words = tokens(item["name"])
        # Publisher-wide context is a weaker signal than the guide identifier.
        common = wanted.intersection(name_words | terms)
        if common:
            entries.append((item, name_words, terms, common))
        frequency.update(name_words | terms)
    if not entries:
        return []
    size = len(catalog_rows()) + 1
    weights = {w: 1 + math.log1p(size / (1 + frequency[w])) for w in wanted}
    exact = folding(query).strip()
    ranked_items = []
    for item, name_words, terms, common in entries:
        matched_name = common & name_words
        score = sum(weights[w] * (3 if w in matched_name else 1) for w in common)
        score += 2.5 * len(common) / len(wanted)
        # Explicit tools/languages constrain technical requests. For example,
        # a Dart unit-testing guide should not outrank a Python-specific match.
        required_tech = wanted & TECHNOLOGIES
        if required_tech:
            score *= 0.35 + 0.65 * len(common & required_tech) / len(required_tech)
        if item["source"] == "installed":
            score += 0.65
        if exact == folding(item["name"]) or (name_words == wanted and wanted):
            score += 15
        ranked_items.append((score, item))
    ranked_items.sort(key=lambda pair: (-pair[0], pair[1]["name"].casefold(), pair[1].get("publisher", "")))
    return [item for _, item in ranked_items]


def results(query, *, limit, offset, skills_dirs, unique):
    if not isinstance(query, str) or not query.strip():
        raise ValueError("Query must contain text")
    if limit < 1 or offset < 0:
        raise ValueError("Limit must be positive and offset must be nonnegative")
    rows = ranked(query, skills_dirs)
    if unique:
        # When an exact name is installed and relevant, route to the readable local file.
        installed = {row["name"].casefold(): row for row in rows if row["source"] == "installed"}
        selected = {}
        for row in rows:
            key = row["name"].casefold()
            if key not in selected:
                selected[key] = installed.get(key, row)
        rows = list(selected.values())
    total = len(rows)
    end = offset + limit
    return {"status": "ok" if total else "no_match", "query": query, "matches": rows[offset:end],
            "total": total, "next_offset": end if end < total else None}


def search_skills(query, *, limit=8, offset=0, skills_dirs=None):
    """Return matching candidates, preserving publisher alternatives."""
    return results(query, limit=limit, offset=offset, skills_dirs=skills_dirs, unique=False)


def select_skills(query, *, limit=8, offset=0, skills_dirs=None):
    """Return one candidate per matching skill name, preferring a readable installed copy."""
    return results(query, limit=limit, offset=offset, skills_dirs=skills_dirs, unique=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["search", "select"])
    parser.add_argument("query")
    parser.add_argument("--limit", type=int, default=8)
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--skills-dir", action="append", type=Path, help="Override discovery roots; repeat for multiple roots")
    parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON")
    args = parser.parse_args()
    try:
        operation = select_skills if args.command == "select" else search_skills
        answer = operation(args.query, limit=args.limit, offset=args.offset, skills_dirs=args.skills_dir)
    except (ValueError, OSError) as error:
        parser.exit(2, f"{parser.prog}: {error}\n")
    sys.stdout.reconfigure(encoding="utf-8")
    if args.json:
        print(json.dumps(answer, ensure_ascii=False))
        return
    print(f"{answer['total']} matches")
    for item in answer["matches"]:
        location = item.get("path") or item["url"]
        print(f"[{item['source']}] {item['name']}  {location}")
    if answer["next_offset"] is not None:
        print(f"Next page: --offset {answer['next_offset']}")


if __name__ == "__main__":
    main()
