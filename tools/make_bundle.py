"""List the tracked runtime files included by install.py."""
import argparse
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    raw = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT)
    paths = [p.decode("utf8") for p in raw.split(b"\0") if p]
    roots = {"SKILL.md", "toolbox.py", "mcp_catalog.py", "lookup.py", "selection_batch.py",
             "LICENSE", "README.md", "README.tr.md",
             "CONTRIBUTING.md", "tools/prepare_runtime.py", "tools/prepare_specialty.py",
             "tools/check_examples.py"}
    prefixes = ("catalog/", "skills/", "mcp/", "examples/", "workflows/", "toolbox_core/")
    files = sorted(p for p in paths if p in roots or p.startswith(prefixes))
    text = "\n".join(files) + "\n"
    target = ROOT / "bundle-files.txt"
    if args.check:
        if target.read_text(encoding="utf8") != text:
            parser.exit(1, "Bundle file list differs from the tracked payload. Run tools/make_bundle.py.\n")
    else:
        target.write_bytes(text.encode("utf8"))
    print(f"{len(files)} files in the installable bundle")


if __name__ == "__main__":
    main()
