"""Validate and apply a publisher's BPS/IPS data patch; install or roll it back on request."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib

FLIPS = Path(__file__).resolve().parents[1] / "runtime/flips.exe"
EXPECTED_CLI = "ca6b364ccb23ab83ff0f4458f589eac001e7baf74315decde73c878a8eb519fd"


def digest(path):
    with Path(path).open("rb") as src:
        return hashlib.file_digest(src, "sha256").hexdigest()


def crc(path):
    value = 0
    with Path(path).open("rb") as src:
        for block in iter(lambda: src.read(1024*1024),b""):
            value = zlib.crc32(block, value)
    return value


def exact(src, size):
    data = src.read(size)
    if len(data) != size:
        raise ValueError("Truncated patch")
    return data


def patch_format(path):
    with path.open("rb") as src:
        if src.read(4) == b"BPS1":
            if path.stat().st_size < 19:
                raise ValueError("Truncated BPS patch")
            src.seek(-12,os.SEEK_END)
            source_crc,target_crc,patch_crc = struct.unpack("<III",exact(src,12))
            src.seek(0)
            remaining = path.stat().st_size - 4
            actual = 0
            while remaining:
                part = exact(src,min(1024*1024,remaining))
                actual = zlib.crc32(part,actual)
                remaining -= len(part)
            if actual != patch_crc:
                raise ValueError("BPS patch CRC mismatch")
            return "BPS", source_crc, target_crc
        src.seek(0)
        if exact(src,5) != b"PATCH":
            raise ValueError("The supplied file is not BPS or IPS")
        while exact(src,3) != b"EOF":
            size = int.from_bytes(exact(src,2),"big")
            if size:
                exact(src,size)
            else:
                if not int.from_bytes(exact(src,2),"big"):
                    raise ValueError("Empty IPS run")
                exact(src,1)
        if len(src.read(4)) not in (0,3):
            raise ValueError("Invalid trailing IPS record")
        return "IPS", None, None


def verify(path, expected, label):
    actual = digest(path)
    if expected and actual != expected.lower():
        raise ValueError(label+" SHA-256 mismatch")
    return actual


def apply(args):
    dest = args.output.absolute()
    if dest.exists():
        raise FileExistsError("Use a new output directory")
    if digest(FLIPS) != EXPECTED_CLI:
        raise ValueError("The installed tool differs from the pinned release")
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        stage = Path(tmp)/"result"
        stage.mkdir()
        patch = Path(tmp)/"patch"
        shutil.copyfile(args.patch,patch)
        patch_sha = verify(patch,args.patch_sha256,"Patch")
        kind,source_crc,target_crc = patch_format(patch)
        backup, output = stage/"original.bin", stage/"localized.bin"
        shutil.copyfile(args.source,backup)
        source_sha = verify(backup,args.source_sha256,"Source")
        if source_crc is not None and crc(backup) != source_crc:
            raise ValueError("BPS source version mismatch")
        command = [str(FLIPS),"--apply","--exact",str(patch),str(backup),str(output)]
        run = subprocess.run(command, cwd=tmp, capture_output=True, creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        if run.returncode or not output.is_file():
            raise ValueError("Floating IPS rejected the patch: "+(run.stdout+run.stderr).decode(errors="replace").strip())
        target_sha = verify(output,args.target_sha256,"Patched file")
        if target_crc is not None and crc(output) != target_crc:
            raise ValueError("BPS target CRC mismatch")
        receipt = {"format":kind,"tool":"Floating IPS v198","sourceSHA256":source_sha,
                   "targetSHA256":target_sha,"patchSHA256":patch_sha,
                   "sourceVersionCheck":"supplied SHA-256" if args.source_sha256 else ("embedded CRC32" if kind=="BPS" else "unknown"),
                   "targetCheck":"supplied SHA-256" if args.target_sha256 else ("embedded CRC32" if kind=="BPS" else "not independently compared"),
                   "patchCheck":"supplied SHA-256" if args.patch_sha256 else ("embedded CRC32" if kind=="BPS" else "IPS record structure only")}
        (stage/"receipt.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf8")
        stage.rename(dest)
    return receipt


def replace(args):
    bundle = args.delivery.resolve(strict=True)
    target = args.file.absolute()
    if target.is_symlink() or target.resolve(strict=True).is_relative_to(bundle):
        raise ValueError("Select the actual data file outside the delivery folder")
    receipt = json.loads((bundle/"receipt.json").read_bytes())
    installing = args.command == "install"
    current = receipt["sourceSHA256" if installing else "targetSHA256"]
    wanted = receipt["targetSHA256" if installing else "sourceSHA256"]
    if installing and receipt["sourceVersionCheck"] == "unknown":
        raise ValueError("Source version unknown; verify the IPS source against the publisher's checksum first")
    if installing:
        verify(bundle/"original.bin",current,"Rollback copy")
    if verify(target,None,"Current file")==wanted:
        return {"action":args.command,"state":"already present","sha256":wanted}
    verify(target,current,"Current file")
    with tempfile.NamedTemporaryFile(dir=target.parent,delete=False) as tmp:
        staged = Path(tmp.name)
    try:
        shutil.copyfile(bundle/("localized.bin" if installing else "original.bin"),staged)
        verify(staged,wanted,"Delivery file")
        shutil.copymode(target,staged)
        verify(target,current,"Current file")
        os.replace(staged,target)
    finally:
        staged.unlink(missing_ok=True)
    verify(target,wanted,"Reopened file")
    return {"action":args.command,"state":"verified","sha256":wanted}


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    modes=parser.add_subparsers(dest="command",required=True)
    p=modes.add_parser("apply",help="Produce a checked output and rollback copy in a new directory")
    for arg in ("source","patch","output"):
        p.add_argument("--"+arg,type=Path,required=True)
    for arg in ("source","patch","target"):
        p.add_argument("--"+arg+"-sha256")
    for action in ("install","restore"):
        p=modes.add_parser(action)
        p.add_argument("--delivery",type=Path,required=True)
        p.add_argument("--file",type=Path,required=True)
    opts=parser.parse_args()
    try:
        print(json.dumps(apply(opts) if opts.command=="apply" else replace(opts),ensure_ascii=False))
    except (ValueError,OSError,KeyError) as ex:
        sys.exit(str(ex))
