"""Fetch one optional upstream dependency set into the requested toolbox skill."""
import argparse
import hashlib
import io
from pathlib import Path
import tempfile
from urllib.request import urlopen
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1] / "skills"
RAW = "https://raw.githubusercontent.com/"
WP = RAW + "WordPress/agent-skills/2410a9f553542c213f1605db8e02e70acae8e43a/skills/"
SOURCES = {
    "bibliography": ("bibliography-reconciliation", [
        ("csl-data.json", RAW + "citation-style-language/schema/40b3ce0bbbda517ad14b98c93a2c65ab4cde56a9/schemas/input/csl-data.json",
         "23b2c062d7526060f4631bb04b4b3ba237e488484253e327bd00fa691861b811"),
    ]),
    "lottie": ("local-vector-lottie-loop-review", [
        ("lottie_light.min.js", RAW + "airbnb/lottie-web/bede03d25d232826e0c9dca1733d542d8a7754fb/build/player/lottie_light.min.js",
         "9588432bec30c8ef8200bac4a67d8aaad881047bc2a6c9fa624d90ec96402410"),
    ]),
    "wordpress": ("wordpress-block-pattern-editor", [
        ("detect_wp_project.mjs", WP + "wp-project-triage/scripts/detect_wp_project.mjs",
         "4920474fd1397f4e3c4251e74500ffdffa3d83d9b0063a13b7ae90c2d8ab5669"),
        ("detect_block_themes.mjs", WP + "wp-block-themes/scripts/detect_block_themes.mjs",
         "63bfa8dfbb6d71f615ff62581dec4f361a9da8e11b99ea6faf6c2d9d8c79d13f"),
    ]),
    "localization": ("localization-file-patching", [
        ("flips-windows.zip", "https://github.com/Sir-Walrus/Flips/releases/download/v198/flips-windows.zip",
         "802bfb315dca08a2f765dd6864472ecbb2b482681045c573d5e4b657b8e5295d"),
    ]),
}


def prepare(name):
    skill, sources = SOURCES[name]
    dest = ROOT / skill / "runtime"
    if dest.resolve() != dest:
        raise ValueError("The runtime path must be a regular directory.")
    files = {}
    for filename, url, digest in sources:
        with urlopen(url, timeout=45) as response:
            data = response.read()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f"Upstream digest mismatch for {filename}.")
        if filename == "flips-windows.zip":
            with ZipFile(io.BytesIO(data)) as archive:
                for member in ("flips.exe", "COPYING", "COPYING.gpl3"):
                    files[member] = archive.read(member)
        else:
            files[filename] = data
    if dest.exists():
        for filename, data in files.items():
            file = dest / filename
            if file.resolve() != file or not file.is_file() or file.read_bytes() != data:
                raise FileExistsError(f"An existing runtime differs from the pinned source: {filename}.")
    else:
        with tempfile.TemporaryDirectory(dir=dest.parent) as temporary:
            staging = Path(temporary) / "runtime"
            staging.mkdir()
            for filename, data in files.items():
                (staging / filename).write_bytes(data)
            staging.rename(dest)
    print(f"{skill}: {len(files)} verified runtime files")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("specialty", choices=SOURCES)
    args = parser.parse_args()
    try:
        prepare(args.specialty)
    except (ValueError, OSError) as error:
        parser.exit(1, f"{error}\n")
