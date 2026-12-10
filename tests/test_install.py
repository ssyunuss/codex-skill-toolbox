import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
NAME = "yerel-beceri-cantasi"


class InstallTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.work = self.home / "çanta test"
        self.work.mkdir()
        self.skills = self.home / ".agents" / "skills"
        self.target = self.skills / NAME
        self.env = {**os.environ, "HOME": str(self.home), "USERPROFILE": str(self.home),
                    "CODEX_HOME": str(self.home / ".codex"), "PYTHONUTF8": "1"}

    def run_script(self, script, *args, check=True):
        return subprocess.run([sys.executable, "-B", str(script), *args], cwd=self.work,
                              env=self.env, capture_output=True, text=True, encoding="utf8", check=check)

    def test_install_twice_and_run_from_another_directory(self):
        self.run_script(ROOT / "install.py")
        self.assertIn("Already installed", self.run_script(ROOT / "install.py").stdout)
        output = self.run_script(self.target / "toolbox.py", "select", "vector-print-cut-preflight",
                                 "--skills-dir", str(self.target / "skills"), "--json")
        self.assertIn("vector-print-cut-preflight", {x["name"] for x in json.loads(output.stdout)["matches"]})
        (self.target / "SKILL.md").write_text("my edits", encoding="utf8")
        self.assertNotEqual(0, self.run_script(ROOT / "install.py", check=False).returncode)
        self.assertEqual("my edits", (self.target / "SKILL.md").read_text(encoding="utf8"))

    def test_existing_personal_skill_is_preserved(self):
        self.target.mkdir(parents=True)
        guide = self.target / "SKILL.md"
        guide.write_text("personal toolbox", encoding="utf8")
        self.assertNotEqual(0, self.run_script(ROOT / "install.py", check=False).returncode)
        self.assertEqual([guide], list(self.target.iterdir()))
        self.assertEqual("personal toolbox", guide.read_text(encoding="utf8"))
