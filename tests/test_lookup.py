import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class CombinedLookupTest(unittest.TestCase):
    def test_batch_finds_all_sources_outside_the_checkout(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            tasks = [{"id": "first", "request": "Blender"}, {"id": "next", "request": "Blender",
                                                             "dependsOn": ["first"]}]
            source = base / "brief.json"
            source.write_text(json.dumps({"tasks": tasks}), encoding="utf8")
            output = base / "choices"
            call = subprocess.run(
                [sys.executable, ROOT / "lookup.py", "batch", source, output, "--limit", "2",
                 "--skills-dir", ROOT / "skills"], cwd=tmp, capture_output=True, check=True, encoding="utf8")
            summary = json.loads(call.stdout)
            self.assertEqual(summary["distinctRequests"], 1)
            plan = json.loads((output / "plan.json").read_bytes())
            self.assertEqual(plan["independentGroups"], [["first"], ["next"]])
            first, second = [output / t["selection"] for t in plan["tasks"]]
            self.assertEqual(first.read_bytes(), second.read_bytes())
            result = json.loads(first.read_bytes())
            for key in ("skills", "registry", "community"):
                self.assertEqual(len(result[key]["matches"]), 2)
                self.assertGreaterEqual(result[key]["total"], 2)
            self.assertIn("docker", result)
            self.assertEqual(len(result["docker"]["matches"]), min(2, result["docker"]["total"]))
