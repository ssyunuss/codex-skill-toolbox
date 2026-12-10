"""Exercise the published specialty examples using this interpreter."""
import argparse
import json
import math
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"


def run(skill, script, *args, expected=0):
    path = ROOT / "skills" / skill / "scripts" / script
    result = subprocess.run([sys.executable, "-I", "-X", "utf8", path, *args], capture_output=True, encoding="utf8")
    if result.returncode != expected:
        raise RuntimeError(f"{script} exited {result.returncode}; expected {expected}.\n{result.stdout}{result.stderr}")
    return result.stdout


def vector(tmp):
    skill = "vector-print-cut-preflight"
    sample = EXAMPLES / "vector"
    pdf, svg = sample / "print.pdf", sample / "cut.svg"
    proof = tmp / "proof.png"
    report = json.loads(run(skill, "check_pair.py", pdf, svg, sample / "plan.json", "--proof", proof))
    if report["closed_contours"] != 2 or not proof.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("Expected a PNG proof with two closed contours")
    plan = json.loads((sample / "plan.json").read_text())
    plan["boxes_mm"][0][0] += 2
    wrong = tmp / "misaligned.json"
    wrong.write_text(json.dumps(plan))
    run(skill, "check_pair.py", pdf, svg, wrong, expected=1)


def shifts(tmp):
    sample = EXAMPLES / "shifts/workshop.json"
    output = tmp / "shifts"
    run("volunteer-shift-planner", "plan.py", "--input", sample, "--output", output)
    result = json.loads((output / "result.json").read_bytes())
    if result["minutesByPerson"] != {"A": 60, "B": 60, "C": 60} or len(result["assignments"]) != 3:
        raise ValueError("Expected three one-hour assignments")
    plan = json.loads(sample.read_bytes())
    plan["people"] = [person for person in plan["people"] if person["name"] != "B"]
    absent = tmp / "absent.json"
    absent.write_text(json.dumps(plan))
    message = run("volunteer-shift-planner", "plan.py", "--input", absent, "--output", tmp / "no-roster", expected=2)
    if json.loads(message)["status"] != "INFEASIBLE" or (tmp / "no-roster").exists():
        raise ValueError("A missing desk volunteer should make the example infeasible")


def weaving(tmp):
    from PIL import Image, ImageChops

    sample = EXAMPLES / "weaving"
    output = tmp / "weaving"
    run("handloom-weaving-draft", "draft.py", sample / "twill.json", output)
    if (output / "desen.wif").read_text() != (sample / "twill.wif").read_text():
        raise ValueError("The regenerated WIF differs from the published example")
    # PNG font rendering can differ across platforms. Compare the 12 x 12 design cells.
    with Image.open(output / "gecis-semasi.png") as image, Image.open(sample / "drawdown.png") as reference:
        field = (79, 94, 79 + 12 * 64, 94 + 12 * 64)
        if ImageChops.difference(image.crop(field), reference.crop(field)).getbbox():
            raise ValueError("Drawdown cell colours differ from the example")


def braille(tmp):
    sample = EXAMPLES / "braille"
    result = tmp / "braille"
    args = ("--columns", "32", "--rows", "25")
    run("turkish-braille-embosser", "emboss.py", sample / "notice.txt", result, *args)
    if (result / "duyuru.brf").read_bytes() != (sample / "notice.brf").read_bytes():
        raise ValueError("BRF bytes differ from the published example")
    unknown = tmp / "unmapped.txt"
    unknown.write_text("\U0001f600", encoding="utf8")
    run("turkish-braille-embosser", "emboss.py", unknown, tmp / "invalid-braille", *args, expected=1)


def irrigation():
    sample = EXAMPLES / "irrigation"
    expected = json.loads((sample / "results.json").read_text())
    for case in ["both-open", "near-closed"]:
        result = json.loads(run("irrigation-network-hydraulics", "hydraulics.py", sample / f"{case}.inp"))
        target = expected[case.replace("-", "_") + "_pressure_head_m"]
        if not math.isclose(result["nodes"]["Far"]["pressureHead_m"], target, abs_tol=1e-6):
            raise ValueError(f"{case}: far outlet head differs from the example")
        if result["maxNodeContinuityResidual_Lps"] > 1e-8:
            raise ValueError(f"{case}: unexpected mass balance residual")
        if (case == "near-closed") != (result["nodes"]["Near"]["pressureHead_m"] is None):
            raise ValueError(f"{case}: unexpected near outlet connection state")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--native", action="store_true", help="Also test the installed Windows x64 engines.")
    args = parser.parse_args()
    with TemporaryDirectory() as temp:
        folder = Path(temp)
        for check in [vector, shifts, weaving]:
            check(folder)
            print(f"{check.__name__}: OK")
        if args.native:
            braille(folder)
            print("braille: OK")
            irrigation()
            print("irrigation: OK")
