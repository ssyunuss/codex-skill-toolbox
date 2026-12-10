"""Compare CSL-JSON libraries locally and optionally export a merged list."""
import argparse
import csv
import difflib
import html
import itertools
import json
import re
import tempfile
import unicodedata
from collections import defaultdict
from pathlib import Path
from urllib.parse import unquote, urlsplit


def words(value):
    value = unicodedata.normalize("NFKC", str(value or "")).casefold()
    return " ".join(re.findall(r"[^\W_]+", value, flags=re.UNICODE))


def doi(value):
    value = str(value or "").strip()
    if value.lower().startswith(("http://", "https://")):
        url = urlsplit(value)
        if url.netloc.lower() not in {"doi.org", "dx.doi.org"}:
            return ""
        value = unquote(url.path.lstrip("/"))
    else:
        value = re.sub(r"^doi:\s*", "", value, flags=re.I)
    return value.lower() if re.fullmatch(r"10\.[0-9]{4,9}/[^\s]+", value, re.I) else ""


def author_name(author):
    if author.get("literal"):
        return words(author["literal"]), "", "literal"
    family = " ".join(str(author.get(k, "")) for k in ("non-dropping-particle", "family"))
    return words(family), words(author.get("given")), "person"


def year_of(item):
    issued = item.get("issued") or {}
    dates = issued.get("date-parts") or [[]]
    return str(dates[0][0]) if dates[0] else ""


def make_entry(item, number, row):
    if not isinstance(item, dict):
        raise ValueError(f"{number}. kaynak, {row}. kayıt bir CSL nesnesi olmalı.")
    authors = tuple(author_name(a) for a in item.get("author", []) or [])
    return dict(source=number, row=row, raw=item, title=words(item.get("title")),
                authors=authors, doi=doi(item.get("DOI")), year=year_of(item),
                edition=words(item.get("edition")), genre=words(item.get("type")),
                volume=words(item.get("volume")), issue=words(item.get("issue")),
                page=words(item.get("page")), journal=words(item.get("container-title")))


def name_agreement(left, right):
    if not left or not right:
        return "missing"
    if len(left) != len(right):
        return "different"
    abbreviated = False
    for (family_a, given_a, kind_a), (family_b, given_b, kind_b) in zip(left, right):
        if not family_a or not family_b:
            return "missing"
        if family_a != family_b or kind_a != kind_b:
            return "different"
        if kind_a == "person" and not (given_a and given_b):
            abbreviated = True
            continue
        if given_a == given_b:
            continue
        if not given_a or not given_b:
            abbreviated = True
            continue
        left_parts, right_parts = given_a.split(), given_b.split()
        for a, b in zip(left_parts, right_parts):
            if a != b and (a[0] != b[0] or min(len(a), len(b)) > 1):
                return "different"
        abbreviated = True
    return "abbreviated" if abbreviated else "same"


def compare(a, b):
    shared_doi = bool(a["doi"] and a["doi"] == b["doi"])
    same_title = bool(a["title"] and a["title"] == b["title"])
    similarity = difflib.SequenceMatcher(None, a["title"], b["title"], autojunk=False).ratio()
    near_title = min(len(a["title"]), len(b["title"])) >= 14 and similarity >= .88
    authors = name_agreement(a["authors"], b["authors"])
    if not shared_doi and not same_title and not (near_title and authors in {"same", "abbreviated"}):
        return None
    reasons = []
    for field, label in (("doi", "DOI"), ("year", "yıl"), ("edition", "baskı"), ("genre", "yayın türü"),
                         ("journal", "yayın adı"), ("volume", "cilt"), ("issue", "sayı"), ("page", "sayfa")):
        if a[field] and b[field] and a[field] != b[field]:
            reasons.append(f"{label} farklı")
    if authors == "different":
        reasons.append("yazarlar farklı")
    if a["title"] and b["title"] and not same_title:
        reasons.append("başlık farklı")
    if any(entry["raw"].get("DOI") and not entry["doi"] for entry in (a, b)):
        reasons.append("DOI biçimi doğrulanamadı")
    if not reasons and shared_doi:
        return "eşleşme", "aynı DOI"
    if not reasons and same_title and authors == "same" and a["year"] and a["year"] == b["year"]:
        return "eşleşme", "başlık, yazar ve yıl aynı"
    if authors in {"abbreviated", "missing"}:
        reasons.append("yazar bilgisi eksik veya kısaltılmış")
    if not reasons:
        reasons.append("destekleyici alanlar yetersiz")
    return "incele", ", ".join(reasons)


def candidate_pairs(entries, within_sources=False):
    seen = defaultdict(list)
    for i, entry in enumerate(entries):
        keys = [(k, entry[k]) for k in ("doi", "title") if entry[k]]
        if entry["authors"] and entry["authors"][0][0]:
            keys.append(("author", entry["authors"][0][0]))
        previous = sorted(set(itertools.chain.from_iterable(seen[key] for key in keys)))
        for j in previous:
            if within_sources or entries[j]["source"] != entry["source"]:
                decision = compare(entries[j], entry)
                if decision:
                    yield j, i, *decision
        for key in keys:
            seen[key].append(i)


def matches(entries, pairs=None):
    pairs = list(candidate_pairs(entries)) if pairs is None else pairs
    candidate_dois = defaultdict(set)
    for j, i, decision, _ in pairs:
        if decision == "eşleşme":
            for missing, other in ((j, i), (i, j)):
                if not entries[missing]["doi"] and entries[other]["doi"]:
                    candidate_dois[missing].add(entries[other]["doi"])
    for j, i, decision, why in pairs:
        if decision == "eşleşme" and (len(candidate_dois[j]) > 1 or len(candidate_dois[i]) > 1):
            yield j, i, "incele", "DOI'siz kayıt birden fazla farklı DOI ile eşleşiyor"
        else:
            yield j, i, decision, why


def show(entry, sources):
    value = entry["raw"]
    names = [a.get("literal") or " ".join(str(a.get(k, "")) for k in
             ("given", "non-dropping-particle", "family")).strip() for a in value.get("author", []) or []]
    fields = [("Kaynak", f"{entry['source']} · {sources[entry['source'] - 1]} · kayıt {entry['row']}"),
              ("Yazar", ", ".join(names)), ("Yıl", entry["year"]), ("Baskı", value.get("edition")),
              ("DOI", value.get("DOI")), ("Tür", value.get("type"))]
    details = "".join(f"<dt>{label}</dt><dd>{html.escape(str(data))}</dd>" for label, data in fields if data)
    original = html.escape(json.dumps(value, indent=2, ensure_ascii=False))
    heading = html.escape(str(value.get("title") or "(başlık yok)"))
    return f"<article><h3>{heading}</h3><dl>{details}</dl><details><summary>Özgün kayıt</summary><pre>{original}</pre></details></article>"


def csv_cell(text):
    text = str(text or "")
    if text.lstrip().startswith(("=", "+", "-", "@")) or text.startswith(("\t", "\r", "\n")):
        return "'" + text
    return text


def write_results(folder, paths, entries, pairs, merge=False):
    sources = [p.name for p in paths]
    originals = [dict(source=e["source"], row=e["row"], record=e["raw"]) for e in entries]
    (folder / "records.json").write_text(json.dumps(dict(sources=sources, records=originals),
                                          ensure_ascii=False, indent=2), encoding="utf-8")
    sections = []
    with (folder / "comparisons.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["karar", "neden", "kaynak A", "kayıt A", "başlık A", "kaynak B", "kayıt B", "başlık B"])
        for j, i, decision, why in pairs:
            a, b = entries[j], entries[i]
            writer.writerow([decision, why, a["source"], a["row"], csv_cell(a["raw"].get("title")),
                             b["source"], b["row"], csv_cell(b["raw"].get("title"))])
            label = "Eşleşme" if decision == "eşleşme" else "İncele"
            sections.append(f"<section><h2>{label}</h2><p>{html.escape(why)}</p>"
                            f"<div class='pair'>{show(a, sources)}{show(b, sources)}</div></section>")
    cards = "".join(sections) or "<p>Eşleşme adayı bulunamadı.</p>"
    count = sum(decision == "eşleşme" for _, _, decision, _ in pairs)
    css = """*{box-sizing:border-box}body{max-width:66rem;margin:2rem auto;padding:0 1rem;color:#172939;
    font:16px/1.5 system-ui;background:#f5f7f6}section{margin:1.5rem 0;padding:1.25rem;background:white;
    border-top:3px solid #31716a}.pair{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:1rem}
    article{overflow-wrap:anywhere}h2,h3{margin:.3rem 0}dl{display:grid;grid-template-columns:auto 1fr;gap:.2rem .8rem}
    dt{font-weight:600}dd{margin:0}pre{white-space:pre-wrap}summary{cursor:pointer}a{color:#185b58}
    @media(max-width:42rem){.pair{grid-template-columns:1fr}}"""
    merge_links = ("<p><a href='merged.json'>Birleşik kaynakça</a> · "
                   "<a href='merge-map.json'>Kaynak kimlikleri</a></p>") if merge else ""
    page = ("<!doctype html><html lang='tr'><meta charset='utf-8'><meta name='viewport' "
            "content='width=device-width,initial-scale=1'><title>Kaynakça karşılaştırması</title>"
            f"<style>{css}</style><main><h1>Kaynakça karşılaştırması</h1><p>{len(entries)} kayıt · "
            f"{count} eşleşme · {len(pairs)-count} inceleme</p><p>"
            "<a href='records.json'>Tüm özgün kayıtlar</a> · <a href='comparisons.csv'>Karar tablosu</a></p>"
            f"{merge_links}{cards}</main></html>")
    (folder / "review.html").write_text(page, encoding="utf-8")


def reconcile(paths, output, merge=False):
    if len(paths) < 2 or len({p.resolve() for p in paths}) != len(paths):
        raise ValueError("En az iki ayrı CSL-JSON dosyası gerekli.")
    if output.exists():
        raise FileExistsError(f"Hedef zaten var: {output}")
    entries = []
    for number, path in enumerate(paths, 1):
        items = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(items, list):
            raise ValueError(f"{path.name}: CSL-JSON kayıt listesi gerekli.")
        entries.extend(make_entry(item, number, row) for row, item in enumerate(items, 1))
    if merge:
        from merge_csl import prepare, write_merged
        normalized = prepare(entries, make_entry)
        all_pairs = list(candidate_pairs(normalized, within_sources=True))
        cross_pairs = [pair for pair in all_pairs
                       if entries[pair[0]]["source"] != entries[pair[1]]["source"]]
        pairs = list(matches(normalized, cross_pairs))
    else:
        pairs = list(matches(entries))
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as scratch:
        ready = Path(scratch) / "result"
        ready.mkdir()
        write_results(ready, paths, entries, pairs, merge)
        if merge:
            write_merged(ready, paths, normalized, all_pairs)
        ready.rename(output)
    return len(entries), len(pairs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", nargs="+", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--merge", action="store_true", help="Export merged.json and merge-map.json")
    args = parser.parse_args()
    try:
        print("%d kayıt, %d çift" % reconcile(args.inputs, args.output, args.merge))
    except (ValueError, OSError, TypeError, AttributeError, IndexError) as error:
        parser.exit(2, f"{error}\n")
