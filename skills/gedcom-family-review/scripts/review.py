"""Find shared names in a local UTF-8 GEDCOM and show recorded family links."""
import argparse
from collections import defaultdict
from itertools import combinations
import json
from pathlib import Path
import re
import unicodedata


LINE = re.compile(r"^(\d+) (?:@([^@]+)@ )?([A-Za-z0-9_]+)(?: (.*))?$")


def read_records(path):
    people, families = {}, {}
    person = family = None
    event = None
    for number, text in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not text.strip():
            continue
        match = LINE.fullmatch(text)
        if not match:
            raise ValueError(f"Invalid GEDCOM line {number}")
        level, ident, tag, value = match.groups()
        value = (value or "").strip()
        if level == "0":
            person = family = event = None
            if ident and tag == "INDI":
                if ident in people:
                    raise ValueError(f"Duplicate individual ID at line {number}")
                person = people[ident] = dict(id=ident, names=[], births=[], families=[])
            elif ident and tag == "FAM":
                if ident in families:
                    raise ValueError(f"Duplicate family ID at line {number}")
                family = families[ident] = []
            continue
        if person is not None:
            if level == "1":
                event = None
                if tag == "NAME" and value:
                    person["names"].append(value)
                elif tag == "BIRT":
                    event = {}
                    person["births"].append(event)
                elif tag in {"FAMS", "FAMC"}:
                    person["families"].append(value.strip("@"))
            elif level == "2" and event is not None and tag in {"DATE", "PLAC"}:
                event[tag] = value
        elif family is not None and level == "1" and tag in {"HUSB", "WIFE", "CHIL"}:
            family.append({"role": tag, "id": value.strip("@")})
    if not people:
        raise ValueError("No individual records found in the UTF-8 GEDCOM")
    return people, families


def review(path):
    people, families = read_records(path)
    by_name = defaultdict(set)
    for person in people.values():
        for alias in person["names"]:
            key = " ".join(unicodedata.normalize("NFKC", alias.replace("/", " ")).casefold().split())
            if key:
                by_name[key].add(person["id"])
    pairs = sorted({pair for ids in by_name.values() for pair in combinations(sorted(ids), 2)})
    candidates = []
    for left, right in pairs:
        family_ids = sorted(set(people[left]["families"] + people[right]["families"]))
        candidates.append({
            "people": [people[left], people[right]],
            "families": {key: families.get(key) for key in family_ids},
        })
    return {"individuals": len(people), "families": len(families), "sharedNamePairs": candidates}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tree", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        result = json.dumps(review(args.tree), ensure_ascii=False, indent=2)
        if args.output:
            with args.output.open("x", encoding="utf8") as output:
                output.write(result + "\n")
        else:
            print(result)
    except (ValueError, OSError) as error:
        parser.exit(1, f"{error}\n")
