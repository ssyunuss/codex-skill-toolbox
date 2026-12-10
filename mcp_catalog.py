"""Search the bundled public MCP discovery snapshots. No network or extra packages."""

import argparse
from functools import lru_cache
import gzip
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import quote


DATA = Path(__file__).resolve().parent / "catalog"
REGISTRY = "https://registry.modelcontextprotocol.io/v0.1/servers"
SOURCES = ("registry", "community", "docker")
ALIASES = {
    "muzik": "music", "ses": "audio", "cizim": "drawing", "tasarim": "design",
    "oyun": "game", "grafik": "graphics", "gorsel": "image", "belge": "document",
    "ceviri": "translation", "muhasebe": "accounting", "finans": "finance",
    "harita": "map", "hava": "weather", "veri": "data", "egitim": "education",
    "musteri": "customer", "takvim": "calendar", "arastirma": "research",
    "rapor": "report", "proje": "project", "gorev": "task", "yazilim": "software",
    "dizgi": "typography", "animasyon": "animation", "baski": "print",
    "seyahat": "travel", "yemek": "food", "ticaret": "commerce", "turizm": "tourism",
}
IGNORED = {"a", "an", "the", "for", "of", "with", "in", "to", "i", "my", "is", "on",
           "mcp", "me", "and", "bir", "ve", "icin", "bana"}


def words(text):
    text = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text)
    text = unicodedata.normalize("NFKD", text.casefold().replace("ı", "i"))
    text = "".join(c for c in text if not unicodedata.combining(c))
    return set(re.findall(r"[^\W_]+", text))


def keywords(text):
    items = words(text)
    return {ALIASES.get(t, t) for t in items} - IGNORED


@lru_cache(maxsize=3)
def rows(source):
    with gzip.open(DATA / f"mcp-{source}.json.gz", "rt", encoding="utf-8") as stream:
        result = []
        for name, topics, *extra in json.load(stream):
            repository = extra[0] if extra else None
            name_words = keywords(name)
            if repository:
                name_words.update(keywords(repository))
            result.append((name, topics, name_words, keywords(" ".join(topics)), repository))
        return result


def origin_link(source, name):
    if source == "community":
        return "https://github.com/" + name
    if source == "docker":
        return "https://hub.docker.com/mcp/server/" + quote(name, safe="") + "/overview"
    return REGISTRY + "/" + quote(name, safe="") + "/versions/latest"


@lru_cache(maxsize=1)
def registry_topics():
    return {row[0]: row[1] for row in rows("registry")}


def lookup(query, *, source="all", limit=8, offset=0):
    if not isinstance(query, str) or not query.strip():
        raise ValueError("Enter a capability or public identifier.")
    if source not in ("all", *SOURCES) or limit < 1 or offset < 0:
        raise ValueError("Choose all, registry, community or docker and valid page bounds.")
    target = keywords(query)
    exact = query.strip().casefold()
    matches = []
    for origin in (SOURCES if source == "all" else (source,)):
        for name, topics, name_terms, topic_terms, repo in rows(origin):
            identity = name.casefold()
            name_hit = len(target & name_terms)
            topic_hit = len(target & topic_terms)
            exact_hit = exact == identity or exact == identity.rsplit("/", 1)[-1]
            if name_hit or topic_hit or exact_hit:
                score = (exact_hit, len(target & (name_terms | topic_terms)), name_hit, topic_hit)
                matches.append((score, name, topics, origin, repo))
    matches.sort(key=lambda row: (tuple(-n for n in row[0]), row[1].casefold(), row[3]))
    end = offset + limit
    return {"query": query, "status": "ok" if matches else "no_match", "total": len(matches),
            "next_offset": end if end < len(matches) else None, "matches": [
                {"name": name, "source": origin, "topics": topics, "url": origin_link(origin, name),
                 **({"repository_url": "https://github.com/" + repo} if repo else {})}
                for _, name, topics, origin, repo in matches[offset:end]]}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=["search"])
    p.add_argument("query")
    p.add_argument("--source", choices=["all", *SOURCES], default="all")
    p.add_argument("--limit", type=int, default=8)
    p.add_argument("--offset", type=int, default=0)
    p.add_argument("--json", action="store_true")
    args = p.parse_args()
    try:
        answer = lookup(args.query, source=args.source, limit=args.limit, offset=args.offset)
    except (ValueError, OSError) as exc:
        p.error(str(exc))
    if args.json:
        print(json.dumps(answer, ensure_ascii=False))
    else:
        for row in answer["matches"]:
            print(f'{row["name"]}  [{row["source"]}]  {", ".join(row["topics"])}\n  {row["url"]}')
        print(f'{answer["total"]} matching records')


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
