"""Select capabilities for each deliverable in a large brief, retaining its dependencies."""
import hashlib
import json
import os
import shutil
from graphlib import CycleError, TopologicalSorter
from pathlib import Path
from tempfile import TemporaryDirectory


def dependency_groups(tasks):
    if not isinstance(tasks, list) or not tasks:
        raise ValueError("İş listesi boş olamaz")
    graph = {}
    for task in tasks:
        if not isinstance(task, dict):
            raise ValueError("Her iş için id ve request gerekli")
        key, query = task.get("id"), task.get("request")
        if not isinstance(key, str) or not key.strip() or key in graph:
            raise ValueError("Her işin benzersiz, boş olmayan bir id değeri olmalı")
        if not isinstance(query, str) or not query.strip():
            raise ValueError(f"{key} için görev tanımı gerekli")
        predecessors = task.get("dependsOn", [])
        if not isinstance(predecessors, list) or not all(isinstance(p, str) for p in predecessors):
            raise ValueError(f"{key} için dependsOn kimlik listesi olmalı")
        if len(set(predecessors)) != len(predecessors):
            raise ValueError(f"{key} için yinelenen bağımlılık")
        graph[key] = predecessors
    missing = {key for parents in graph.values() for key in parents if key not in graph}
    if missing:
        raise ValueError("Tanımsız öncül görev: " + ", ".join(sorted(missing)))
    schedule = TopologicalSorter(graph)
    try:
        schedule.prepare()
    except CycleError as error:
        raise ValueError("Görevler arasında döngü var") from error
    groups = []
    while schedule.is_active():
        ready = schedule.get_ready()
        groups.append(list(ready))
        schedule.done(*ready)
    return groups


def select_batch(source, destination, select, snapshot=None, initial_version=None):
    raw = source.read_bytes()
    job = json.loads(raw.decode("utf-8-sig"))
    if not isinstance(job, dict):
        raise ValueError("İş dosyası tasks alanı içeren JSON olmalı")
    tasks = job.get("tasks")
    groups = dependency_groups(tasks)
    dest = destination.absolute()
    if os.path.lexists(dest):
        raise ValueError("Yeni bir çıktı klasörü gerekli")
    revision = initial_version
    if revision is None and snapshot:
        revision = snapshot()
    index = []
    saved = {}
    with TemporaryDirectory(dir=dest.parent) as temporary:
        staging = Path(temporary) / "selection"
        staging.mkdir()
        for i, task in enumerate(tasks, 1):
            # Only a generated sequence number becomes a path. The task id remains opaque.
            name = f"{i:06d}.json"
            query = task["request"]
            if query in saved:
                shutil.copyfile(staging / saved[query], staging / name)
            else:
                result = select(query)
                (staging / name).write_text(json.dumps(result, ensure_ascii=False), encoding="utf8")
                saved[query] = name
            index.append(dict(id=task["id"], request=task["request"],
                              dependsOn=task.get("dependsOn", []), selection=name))
        if snapshot and revision != snapshot():
            raise ValueError("Seçim sırasında katalog veya yönlendirici değişti. İş listesini tekrar çalıştırın.")
        manifest = dict(tasks=index, independentGroups=groups, state="SELECTED", selectionVersion=revision,
                        inputSHA256=hashlib.sha256(raw).hexdigest(), distinctRequests=len(saved),
                        taskCount=len(tasks), skillExecution="NOT_RUN")
        (staging / "plan.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf8")
        staging.rename(dest)
    return dict(state="SELECTED", taskCount=len(tasks), distinctRequests=len(saved), independentGroups=len(groups),
                manifest=str(dest / "plan.json"), skillExecution="NOT_RUN")
