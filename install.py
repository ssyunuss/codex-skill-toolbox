"""Install a self-contained copy of the toolbox as a personal or project Codex skill."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
NAME = "yerel-beceri-cantasi"
MARKER = ".codex-skill-toolbox-install.json"


def sha(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def bundle():
    files = {}
    for line in (ROOT / "bundle-files.txt").read_text(encoding="utf8").splitlines():
        relative = PurePosixPath(line)
        if (not line or relative.is_absolute() or ".." in relative.parts or ":" in line
                or "\\" in line or line == MARKER or line in files):
            raise ValueError(f"Invalid bundle entry: {line}")
        source = ROOT / relative
        if not source.is_file() or source.resolve() != source or not source.is_relative_to(ROOT):
            raise ValueError(f"Missing or indirect bundle file: {line}")
        files[line] = sha(source)
    if not {"SKILL.md", "toolbox.py", "LICENSE"} <= files.keys():
        raise ValueError("Incomplete bundle.")
    return files


def install(skills_dir):
    target = skills_dir.expanduser().resolve() / NAME
    if target.is_symlink():
        raise FileExistsError(f"Destination is a symbolic link: {target}")
    payload = bundle()
    if target.exists():
        marker = target / MARKER
        if (marker.is_file() and not marker.is_symlink()
                and json.loads(marker.read_text(encoding="utf8")) == payload
                and all((target / rel).is_file() and (target / rel).resolve() == target / rel
                        and sha(target / rel) == digest for rel, digest in payload.items())):
            return target, "Already installed"
        raise FileExistsError(f"Existing skill preserved: {target}. Choose another --skills-dir, "
                              "or move the existing skill to your own backup and run again.")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".toolbox-", dir=target.parent) as temporary:
        ready = Path(temporary) / "ready"
        ready.mkdir()
        for relative, expected in payload.items():
            dest = ready / relative
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / relative, dest)
            if sha(dest) != expected:
                raise OSError(f"Source changed during installation: {relative}")
        (ready / MARKER).write_text(json.dumps(payload, indent=2) + "\n", encoding="utf8")
        if target.exists():
            raise FileExistsError(f"Destination appeared during installation: {target}")
        ready.rename(target)
    return target, "Installed"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skills-dir", type=Path, default=Path.home() / ".agents" / "skills",
                        help="Parent skills directory (default: ~/.agents/skills).")
    args = parser.parse_args()
    try:
        path, status = install(args.skills_dir)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")
    print(f"{status}: {path}")
    print("In a new Codex chat, type $yerel-beceri-cantasi followed by your task.")


if __name__ == "__main__":
    sys.exit(main())
