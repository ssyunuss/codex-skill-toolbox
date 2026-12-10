"""Run a bundled delivery recipe against explicit local inputs."""
import argparse
import json
from pathlib import Path
import sys

from asset_checks import image_check, project_check
from delivery_tasks import ACTIONS, produce


def main():
    sys.stderr.reconfigure(encoding="utf8")
    parser = argparse.ArgumentParser(description=__doc__)
    checks = {"raster-output-verification", "unity-avatar-package-preflight"}
    parser.add_argument("recipe", choices=sorted(set(ACTIONS) | checks | {"delivery-workflow"}))
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, help="New directory for generated files.")
    parser.add_argument("--size", nargs=2, type=int, metavar=("WIDTH", "HEIGHT"),
                        help="Expected dimensions for raster verification.")
    args = parser.parse_args()
    if args.recipe in checks and args.output is not None:
        parser.error("Inspection results are printed to stdout.")
    if args.recipe not in checks and args.output is None:
        parser.error("Specify --output for the new delivery directory.")
    if args.recipe != "raster-output-verification" and args.size is not None:
        parser.error("--size applies to raster verification.")
    try:
        if args.recipe == "raster-output-verification":
            result = image_check(args.input, args.size)
        elif args.recipe == "unity-avatar-package-preflight":
            result = project_check(args.input)
        else:
            result = produce(args.recipe, args.input, args.output)
    except (OSError, ValueError, ImportError, KeyError) as error:
        parser.exit(1, f"{error}\n")
    sys.stdout.reconfigure(encoding="utf8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if result.get("status") == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
