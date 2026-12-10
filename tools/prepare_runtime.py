"""Install one pinned Windows x64 engine for a toolbox specialty."""
import argparse
import hashlib
import io
from pathlib import Path
import platform
import struct
import tempfile
from urllib.request import urlopen
from zipfile import ZipFile


ENGINES = {
    "braille": (
        "turkish-braille-embosser",
        "https://github.com/liblouis/liblouis/releases/download/v3.35.0/liblouis-3.35.0-win64.zip",
        "055c14c69b001a80b8d7b1d65fd37ee5f550d2b1ea89694d4afdbe2ad7fdb71d",
    ),
    "epanet": (
        "irrigation-network-hydraulics",
        "https://github.com/OpenWaterAnalytics/EPANET/releases/download/v2.3.5/EPANET_2_3_5_WIN_32_64.zip",
        "6f88b46310713a05856e7323b5ec5da93a074d3d64e80eec6949afb1d265d55d",
    ),
}


def files_for(engine, archive):
    if engine == "epanet":
        return {"epanet2.dll": archive.read("64bit/epanet2.dll")}
    files = {"bin/liblouis.dll": archive.read("bin/liblouis.dll")}
    tables = ["tr-g1.ctb", "en-us-brf.dis", "unicode.dis"]
    while tables:
        name = tables.pop()
        if not name.isascii() or not all(c.isalnum() or c in ".-_" for c in name) or name in {".", ".."}:
            raise ValueError("Unexpected Liblouis table name")
        member = f"share/liblouis/tables/{name}"
        if member in files:
            continue
        files[member] = archive.read(member)
        for line in files[member].decode("utf-8-sig").splitlines():
            fields = line.split()
            if fields and fields[0] == "include":
                tables.append(fields[1])
    return files


def prepare(engine):
    if platform.system() != "Windows" or platform.machine().lower() not in {"amd64", "x86_64"} or struct.calcsize("P") != 8:
        raise ValueError("These releases require Windows x86-64 and a 64-bit Python interpreter.")
    name, url, expected = ENGINES[engine]
    skill = Path(__file__).resolve().parents[1] / "skills" / name
    if not (skill / "SKILL.md").is_file():
        raise ValueError(f"Missing skill directory: {skill}")
    with urlopen(url, timeout=60) as response:
        payload = response.read()
    if hashlib.sha256(payload).hexdigest() != expected:
        raise ValueError("The archive differs from the pinned release. No files installed.")
    with ZipFile(io.BytesIO(payload)) as archive:
        files = files_for(engine, archive)
    dest = skill / "runtime"
    if dest.exists() or dest.is_symlink():
        if dest.resolve() != dest:
            raise FileExistsError(f"Indirect destination: {dest}")
        for relative, data in files.items():
            actual = dest / relative
            if actual.resolve() != actual or not actual.is_file() or actual.read_bytes() != data:
                raise FileExistsError(f"An existing runtime differs from the release: {dest}")
        print(f"Verified the existing {engine} runtime ({len(files)} files).")
        return
    with tempfile.TemporaryDirectory(dir=skill) as temporary:
        ready = Path(temporary) / "ready"
        for relative, data in files.items():
            path = ready / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        ready.rename(dest)
    print(f"Installed {engine} ({len(files)} files).")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("engine", choices=ENGINES)
    args = parser.parse_args()
    try:
        prepare(args.engine)
    except (ValueError, OSError) as error:
        parser.exit(1, f"{error}\n")
