"""Optional, offline CSL export. The pinned input schema lives in references/."""
import hashlib
import json
import math
import re
from collections import defaultdict
from pathlib import Path


SCHEMA = json.loads((Path(__file__).resolve().parents[1] / "runtime" / "csl-data.json").read_bytes())
JSON_TYPES = {str: "string", bool: "boolean", int: "number", float: "number",
              dict: "object", list: "array", type(None): "null"}


def check_schema(value, rule, location):
    """Check the keywords used by the bundled CSL data schema, without a package install."""
    if "$ref" in rule:
        rule = SCHEMA["definitions"][rule["$ref"].split("/")[-1]]
    if "anyOf" in rule:
        # Both bundled definitions contain one object schema.
        rule, = rule["anyOf"]
    kinds = rule.get("type")
    if isinstance(kinds, str):
        kinds = [kinds]
    if kinds and JSON_TYPES.get(type(value)) not in kinds:
        raise ValueError(f"{location}: CSL expects {' or '.join(kinds)}")
    if "enum" in rule and value not in rule["enum"]:
        raise ValueError(f"{location}: unsupported CSL value {value!r}")
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError(f"{location}: CSL expects a finite number")
    if isinstance(value, dict):
        for field in rule.get("required", []):
            if field not in value:
                raise ValueError(f"{location}: missing CSL field {field}")
        properties = rule.get("properties", {})
        for key, child in value.items():
            if key not in properties and rule.get("additionalProperties") is False:
                raise ValueError(f"{location}: unsupported CSL field {key!r}")
            check_schema(child, properties.get(key, {}), f"{location}.{key}")
    if isinstance(value, list):
        if not rule.get("minItems", 0) <= len(value) <= rule.get("maxItems", math.inf):
            raise ValueError(f"{location}: invalid CSL array length")
        for index, child in enumerate(value):
            check_schema(child, rule.get("items", {}), f"{location}[{index}]")


def normalize_item(raw):
    item = dict(raw)
    if item.get("type") == "journal-article":
        item["type"] = "article-journal"
    author_metadata = []
    authors = []
    for position, author in enumerate(item.get("author", []), 1):
        name = dict(author)
        extras = {key: name.pop(key) for key in ("sequence", "affiliation", "role", "ORCID", "authenticated-orcid")
                  if key in name}
        if "name" in name and not any(name.get(key) for key in ("literal", "family", "given")):
            name["literal"] = name.pop("name")
        authors.append(name)
        if extras:
            author_metadata.append({"position": position, "fields": extras})
    if "author" in item:
        item["author"] = authors
    if author_metadata:
        custom = item.get("custom", {})
        if not isinstance(custom, dict):
            raise ValueError("CSL custom metadata must be an object")
        key = "crossref-author-metadata"
        suffix = 2
        while key in custom:
            key = f"crossref-author-metadata-{suffix}"
            suffix += 1
        item["custom"] = {**custom, key: author_metadata}
    return item


def prepare(entries, make_entry):
    result = []
    for entry in entries:
        item = normalize_item(entry["raw"])
        # Absent source IDs are supplied after grouping.
        check_schema({**item, "id": item.get("id", "")}, SCHEMA["items"],
                     f"source {entry['source']}, row {entry['row']}")
        issued = item.get("issued", {})
        years = [str(d[0]) for d in issued.get("date-parts", [])]
        if not years:
            date_text = issued.get("literal") or issued.get("raw", "")
            years = re.findall(r"(?<!\d)\d{4}(?!\d)", date_text) or ([date_text] if date_text else [])
        normalized = make_entry(item, entry["source"], entry["row"])
        if not normalized["year"] and len(years) == 1 and re.fullmatch(r"\d{4}", years[0]):
            normalized["year"] = years[0]
        result.append({**normalized, "raw": entry["raw"], "item": item, "years": years})
    return result


def identity_conflict(a, b):
    if a["years"] and b["years"] and a["years"] != b["years"]:
        return True
    for field in ("ISBN", "PMID", "PMCID", "version", "printing"):
        left, right = a["item"].get(field), b["item"].get(field)
        if left and right and str(left).casefold() != str(right).casefold():
            return True
    for left, right in zip(a["item"].get("author", []), b["item"].get("author", [])):
        for field in ("suffix", "dropping-particle"):
            if left.get(field) and right.get(field) and left[field].casefold() != right[field].casefold():
                return True
    return False


def groups_for(entries, pairs):
    adjacent = [set() for _ in entries]
    for i, j, decision, _ in pairs:
        if decision == "eşleşme" and not identity_conflict(entries[i], entries[j]):
            adjacent[i].add(j)
            adjacent[j].add(i)
    visited = set()
    for start in range(len(entries)):
        if start in visited:
            continue
        component = []
        pending = [start]
        visited.add(start)
        while pending:
            i = pending.pop()
            component.append(i)
            neighbors = adjacent[i] - visited
            visited.update(neighbors)
            pending.extend(neighbors)
        if all(len(adjacent[i]) == len(component) - 1 for i in component):
            yield component, "merged" if len(component) > 1 else "separate"
        else:
            # No order-dependent assignment when a bridging record fits incompatible works.
            for i in component:
                yield [i], "ambiguous"


def encoded(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def content_size(value):
    if isinstance(value, (list, dict)):
        members = value.values() if isinstance(value, dict) else value
        return sum(content_size(child) for child in members)
    return len(str(value).strip()) if value is not None else 0


def richness(item):
    sizes = [content_size(v) for k, v in item.items() if k != "id"]
    return sum(n > 0 for n in sizes), sum(sizes)


def old_id(item):
    return str(item.get("id", "")).strip()


def combine_custom(left, right):
    """Fill complementary user-defined properties without overwriting competing values."""
    result = dict(left)
    conflict = False
    for field, value in right.items():
        if field not in result:
            result[field] = value
        elif isinstance(result[field], dict) and isinstance(value, dict):
            result[field], nested_conflict = combine_custom(result[field], value)
            conflict |= nested_conflict
        elif result[field] != value:
            conflict = True
    return result, conflict


def write_merged(folder, paths, entries, pairs):
    raw_keys = [encoded(e["raw"]) for e in entries]
    source_keys = [(str(paths[e["source"] - 1].resolve()), e["row"]) for e in entries]
    def stable_key(i):
        return raw_keys[i], source_keys[i]

    groups = []
    for members, status in groups_for(entries, pairs):
        # Sorting in two passes retains the stable tie-break even for equal richness.
        members.sort(key=stable_key)
        members.sort(key=lambda i: richness(entries[i]["item"]), reverse=True)
        groups.append((members, status))
    groups.sort(key=lambda g: stable_key(g[0][0]))

    owners = defaultdict(set)
    for index, (members, _) in enumerate(groups):
        for i in members:
            source_id = old_id(entries[i]["item"])
            if source_id:
                owners[source_id].add(index)
    reserved = set(owners)
    merged, mapping = [], []
    for index, (members, status) in enumerate(groups):
        ids = [old_id(entries[i]["item"]) for i in members]
        output_id = next((source_id for source_id in ids if owners.get(source_id) == {index}), None)
        if output_id is None:
            signature = encoded(sorted(raw_keys[i] for i in members)).encode("utf-8")
            stem = "reconciled-" + hashlib.sha256(signature).hexdigest()[:20]
            output_id = stem
            suffix = 2
            while output_id in reserved:
                output_id = f"{stem}-{suffix}"
                suffix += 1
        reserved.add(output_id)

        representative = members[0]
        item = dict(entries[representative]["item"])
        alternatives = set()
        for i in members[1:]:
            for field, value in entries[i]["item"].items():
                if field == "id" or not content_size(value):
                    continue
                if not content_size(item.get(field)):
                    item[field] = value
                elif field == "custom":
                    item[field], conflict = combine_custom(item[field], value)
                    if conflict:
                        alternatives.add(field)
                elif item[field] != value:
                    alternatives.add(field)
        item["id"] = output_id
        check_schema(item, SCHEMA["items"], f"output {output_id!r}")
        merged.append(item)
        locations = [dict(source=entries[i]["source"], row=entries[i]["row"],
                          source_id=entries[i]["raw"].get("id")) for i in members]
        mapping.append(dict(output_id=output_id, status=status, representative=locations[0],
                            sources=locations, alternate_fields=sorted(alternatives)))

    for filename, value in (("merged.json", merged), ("merge-map.json", mapping)):
        (folder / filename).write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False),
                                       encoding="utf-8")
