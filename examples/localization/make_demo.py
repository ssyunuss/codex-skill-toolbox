"""Create a fictional English menu resource and an IPS patch containing Turkish text."""
import argparse
from hashlib import sha256
from pathlib import Path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    args.directory.mkdir()
    source = b"Menu: PLAY\n"
    localized = b"Menu: OYNA\n"
    patch = b"PATCH" + (6).to_bytes(3, "big") + (4).to_bytes(2, "big") + b"OYNA" + b"EOF"
    for name, data in [("menu.txt", source), ("menu.ips", patch)]:
        (args.directory / name).write_bytes(data)
    print(f"--source-sha256 {sha256(source).hexdigest()} --target-sha256 {sha256(localized).hexdigest()}")
