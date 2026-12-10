"""Produce a local, capacity-constrained volunteer or staff rota."""
import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import tempfile

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix


def fail(message):
    raise ValueError(message)


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            fail(f"Tekrarlanan JSON alanı: {key}")
        result[key] = value
    return result


def fields(obj, required, optional=()):
    if not isinstance(obj, dict) or not set(required) <= obj.keys() <= set(required) | set(optional):
        fail(f"Beklenen alanlar {sorted(required)}, isteğe bağlı alanlar {sorted(optional)}")


def label(value):
    if not isinstance(value, str) or not value.strip() or value != value.strip() or not value.isprintable():
        fail("Boş veya denetim karakteri içeren ad kullanılamaz")
    return value


def labels(values, allowed=None):
    if not isinstance(values, list):
        fail("Adlar bir liste olmalı")
    names = set(label(v) for v in values)
    if len(names) != len(values) or allowed is not None and not names <= allowed:
        fail("Yinelenen veya tanımsız ad")
    return names


def nonnegative(value):
    if type(value) is not int or value < 0:
        fail("Sayılar negatif olmayan tam sayı olmalı")
    return value


def moment(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}", value):
        fail("Tarih-saat YYYY-MM-DDTHH:MM biçiminde olmalı")
    return datetime.fromisoformat(value)


def normalize(data):
    fields(data, ("roles", "slots", "people"))
    roles = labels(data["roles"])
    if not roles or not isinstance(data["slots"], list) or not data["slots"]:
        fail("En az bir görev adı ve zaman aralığı gerekli")
    ids, slots = set(), []
    for item in data["slots"]:
        fields(item, ("id", "start", "end", "needs"))
        key = label(item["id"])
        start, end = moment(item["start"]), moment(item["end"])
        if key in ids or start >= end or slots and start < slots[-1]["end"]:
            fail(f"Geçersiz, sırasız, yinelenen veya çakışan aralık: {key}")
        need = item["needs"]
        if not isinstance(need, dict) or not need.keys() <= roles:
            fail(f"Tanımsız görev gereksinimi: {key}")
        slots.append(dict(id=key, start=start, end=end, needs={r: nonnegative(n) for r, n in need.items()}))
        ids.add(key)
    if not isinstance(data["people"], list):
        fail("Kişiler bir liste olmalı")
    staff = {}
    for item in data["people"]:
        fields(item, ("name", "roles", "available"), ("minShifts", "maxShifts", "maxConsecutive"))
        name = label(item["name"])
        low = nonnegative(item.get("minShifts", 0))
        high = nonnegative(item.get("maxShifts", len(slots)))
        if name in staff:
            fail(f"Yinelenen kişi: {name}")
        staff[name] = dict(roles=labels(item["roles"], roles), available=labels(item["available"], ids),
                           low=low, high=high, consecutive=nonnegative(item.get("maxConsecutive", len(slots))))
    return data["roles"], slots, staff


def solve(slots, staff):
    for person, rules in staff.items():
        if rules["low"] > min(rules["high"], len(rules["available"])):
            return None, f"{person}: asgari vardiya sayısı, müsaitlik veya azami vardiya sınırını aşıyor"
    choices = []
    per_desk, per_slot, per_person = defaultdict(list), defaultdict(list), defaultdict(list)
    for index, slot in enumerate(slots):
        for role, count in slot["needs"].items():
            if not count:
                continue
            for person, rules in staff.items():
                if slot["id"] in rules["available"] and role in rules["roles"] and rules["high"] and rules["consecutive"]:
                    var = len(choices)
                    choices.append((index, role, person))
                    per_desk[index, role].append(var)
                    per_slot[index, person].append(var)
                    per_person[person].append(var)
            if len(per_desk[index, role]) < count:
                return None, f"{slot['id']} / {role}: gereken {count}, uygun kişi {len(per_desk[index, role])}"

    demand = sum(sum(s["needs"].values()) for s in slots)
    if demand < sum(p["low"] for p in staff.values()) or demand > sum(p["high"] for p in staff.values()):
        return None, "Toplam görev sayısı, kişisel çalışma kotalarının toplam aralığı dışında"
    if not choices:
        return [], None

    row_numbers, columns, lower, upper = [], [], [], []

    def constraint(indices, lo, hi):
        for var in indices:
            row_numbers.append(len(lower))
            columns.append(var)
        lower.append(lo)
        upper.append(hi)

    for (index, role), variables in per_desk.items():
        count = slots[index]["needs"][role]
        constraint(variables, count, count)
    for person, rules in staff.items():
        constraint(per_person[person], rules["low"], rules["high"])
        block_start = 0
        for index, slot in enumerate(slots):
            constraint(per_slot[index, person], 0, 1)
            if index and slot["start"] > slots[index - 1]["end"]:
                block_start = index
            limit = rules["consecutive"]
            if index - block_start >= limit:
                variables = (v for i in range(index - limit, index + 1) for v in per_slot[i, person])
                constraint(variables, 0, limit)
    matrix = coo_matrix((np.ones(len(columns)), (row_numbers, columns)), shape=(len(lower), len(choices)))
    result = milp(np.zeros(len(choices)), integrality=np.ones(len(choices)), bounds=Bounds(0, 1),
                  constraints=LinearConstraint(matrix, lower, upper))
    if result.status == 2:
        return None, "Kapsama, yetkinlik, müsaitlik ve çalışma sınırları birlikte sağlanamıyor"
    if not result.success:
        raise RuntimeError(f"Çözücü tamamlanamadı: {result.message}")
    return [choice for choice, value in zip(choices, result.x) if value > .5], None


def check(assignments, slots, staff):
    coverage = Counter((i, role) for i, role, _ in assignments)
    required = Counter({(i, role): n for i, slot in enumerate(slots) for role, n in slot["needs"].items()})
    if coverage != required:
        raise RuntimeError("Sonuçta görev sayısı uyuşmuyor")
    worked = defaultdict(set)
    for index, role, person in assignments:
        rules = staff[person]
        if index in worked[person] or role not in rules["roles"] or slots[index]["id"] not in rules["available"]:
            raise RuntimeError("Sonuçta atama koşulu sağlanmıyor")
        worked[person].add(index)
    for person, rules in staff.items():
        if not rules["low"] <= len(worked[person]) <= rules["high"]:
            raise RuntimeError("Sonuçta çalışma kotası uyuşmuyor")
        previous_end, run = None, 0
        for index in sorted(worked[person]):
            slot = slots[index]
            run = run + 1 if slot["start"] == previous_end else 1
            if run > rules["consecutive"]:
                raise RuntimeError("Sonuçta aralıksız çalışma sınırı aşıldı")
            previous_end = slot["end"]


def csv_rows(path, rows):
    def cell(value):
        if isinstance(value, str) and value.startswith(("=", "+", "-", "@")):
            return "'" + value
        return value
    with path.open("x", encoding="utf-8-sig", newline="") as stream:
        csv.writer(stream, delimiter=";").writerows([cell(x) for x in row] for row in rows)


def publish(output, source_sha, roles, slots, staff, assignments):
    by_desk, by_person = defaultdict(list), defaultdict(list)
    records = []
    for index, role, person in assignments:
        slot = slots[index]
        record = dict(slot=slot["id"], person=person, role=role, start=slot["start"].isoformat(timespec="minutes"),
                      end=slot["end"].isoformat(timespec="minutes"),
                      minutes=int((slot["end"] - slot["start"]).total_seconds() // 60))
        records.append(record)
        by_desk[index, role].append(person)
        by_person[person].append(record)
    totals = {p: sum(a["minutes"] for a in by_person[p]) for p in staff}
    result = dict(status="FEASIBLE", inputSHA256=source_sha, assignments=records, minutesByPerson=totals)
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"Çıktı yolu zaten var: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as staging:
        folder = Path(staging) / "result"
        folder.mkdir()
        desk_rows = [["Aralık", "Başlangıç", "Bitiş", *roles]]
        for index, s in enumerate(slots):
            desk_rows.append([s["id"], s["start"].isoformat(timespec="minutes"), s["end"].isoformat(timespec="minutes"),
                              *(" · ".join(by_desk[index, role]) for role in roles)])
        csv_rows(folder / "roster.csv", desk_rows)
        person_rows = [["Kişi", "Vardiya sayısı", "Toplam dakika", "Görevler"]]
        for person in staff:
            entries = by_person[person]
            duties = " · ".join(f"{e['start']}–{e['end']} {e['role']}" for e in entries)
            person_rows.append([person, len(entries), totals[person], duties])
        csv_rows(folder / "people.csv", person_rows)
        (folder / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
        folder.rename(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        raw = args.input.read_bytes()
        roles, slots, staff = normalize(json.loads(raw, object_pairs_hook=unique_keys))
        assignments, reason = solve(slots, staff)
        if assignments is None:
            print(json.dumps(dict(status="INFEASIBLE", reason=reason), ensure_ascii=False))
            return 2
        check(assignments, slots, staff)
        publish(args.output, hashlib.sha256(raw).hexdigest(), roles, slots, staff, assignments)
        print(json.dumps(dict(status="FEASIBLE", output=str(args.output.resolve())), ensure_ascii=False))
        return 0
    except ValueError as exc:
        error = dict(status="INVALID_INPUT", reason=str(exc))
    except (OSError, RuntimeError) as exc:
        error = dict(status="ERROR", reason=str(exc))
    print(json.dumps(error, ensure_ascii=False))
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
