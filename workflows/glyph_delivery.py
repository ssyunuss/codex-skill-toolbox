"""Dispatch original font jobs to the library-owned Python environment."""
import json
import os
import sys
from pathlib import Path
import subprocess


def deliver(job, root, dest):
    from delivery_tasks import asset

    name = job.get("source")
    if not isinstance(name, str) or Path(name).suffix.lower() not in {".ufo", ".json"}:
        raise ValueError("Özgün kontur JSON dosyası veya düzenlenebilir UFO klasörü gerekli")
    source = asset(root, name, directory=Path(name).suffix.lower() == ".ufo")
    words = job.get("words")
    if not isinstance(words, list) or not words or not all(isinstance(w, str) and w.strip() for w in words):
        raise ValueError("Gerçek sözcükleri içeren words listesi gerekli")
    size = job.get("size", 96)
    if type(size) is not int or size <= 0:
        raise ValueError("Pozitif tam sayı prova boyutu gerekli")

    home = Path(__file__).resolve().parent
    worker = home / "glyph_worker.py"
    python = sys.executable
    output = dest / "typeface"
    params = [str(python), "-I", "-B", "-X", "utf8", str(worker), str(source), str(output), "--size", str(size)]
    for word in words:
        params.append("--word=" + word)
    run = subprocess.run(params, cwd=home, capture_output=True, encoding="utf8", creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    if run.returncode:
        problem = (run.stderr.strip().splitlines() or ["İşçi bir sonuç döndürmedi"])[-1]
        raise ValueError(f"Yazıtipi üretilemedi. {problem}")
    result = json.loads((output / "receipt.json").read_bytes())
    for item in output.iterdir():
        os.rename(item, dest / item.name)
    output.rmdir()
    return result
