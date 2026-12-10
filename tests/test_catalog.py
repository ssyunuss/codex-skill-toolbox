import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import toolbox


class CatalogTest(unittest.TestCase):
    def test_snapshot_provenance_and_unique_guides(self):
        rows = json.loads(toolbox.CATALOG.read_text(encoding="utf-8"))
        self.assertGreater(len(rows), 1000)
        self.assertGreater(len({r["publisher"] for r in rows}), 40)
        self.assertEqual(len(rows), len({r["sha256"] for r in rows}))
        self.assertEqual(len(rows), len({(r["publisher"], r["name"].casefold()) for r in rows}))
        for row in rows:
            self.assertEqual(set(row), {"name", "topics", "publisher", "sha256", "url"})
            url = urlsplit(row["url"])
            self.assertEqual((url.scheme, url.netloc), ("https", "github.com"))
            self.assertTrue(url.path.startswith("/" + row["publisher"] + "/blob/"))
            self.assertRegex(url.path, r"/blob/[0-9a-f]{40}/(?:[^/]+/)*SKILL\.md$")
            self.assertRegex(row["sha256"], r"^[a-f0-9]{64}$")
            self.assertTrue(row["topics"])

    def test_route_real_queries(self):
        expected = {
            "Japonca taranmış bir belgede OCR": "xberg-extracting-with-ocr",
            "Blender karakter rigging": "blender-character-rigging",
            "write Python unit tests for a function": "python-testing-patterns",
            "dokuma taslağı": "handloom-weaving-draft",
            "boru hattı debisi": "irrigation-network-hydraulics",
            "kontür kesimli etiket için baskı PDF ve SVG": "vector-print-cut-preflight",
            "gönüllü vardiya çizelgesi": "volunteer-shift-planner",
            "kabartma": "turkish-braille-embosser",
        }
        for query, name in expected.items():
            with self.subTest(query=query):
                result = toolbox.select_skills(query, limit=1, skills_dirs=[toolbox.ROOT / "skills"])
                self.assertEqual(result["matches"][0]["name"], name)

    def test_local_header_precedence_and_alternatives(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            project, personal = base / "project", base / "personal"
            for root in (project, personal):
                root.mkdir()
                folder = root / "pdf"
                folder.mkdir()
                (folder / "SKILL.md").write_text(
                    "---\nname: pdf\ndescription: >-\n  Review accessible PDF\n  pages.\n---\nprivatebodyterm\n",
                    encoding="utf-8")
            malformed = personal / "broken"
            malformed.mkdir()
            (malformed / "SKILL.md").write_text("---\nname: incomplete\n", encoding="utf-8")
            roots = [project, personal]
            search = toolbox.search_skills("pdf", limit=500, skills_dirs=roots)
            rows = [r for r in search["matches"] if r["name"] == "pdf"]
            self.assertEqual({r["source"] for r in rows}, {"catalog", "installed"})
            selected = toolbox.select_skills("pdf", limit=500, skills_dirs=roots)
            local = [r for r in selected["matches"] if r["name"] == "pdf"]
            self.assertEqual([r["path"] for r in local], [str((project / "pdf" / "SKILL.md").resolve())])
            self.assertEqual(toolbox.search_skills("privatebodyterm", skills_dirs=roots)["total"], 0)
            self.assertEqual(toolbox.search_skills("incomplete", skills_dirs=roots)["total"], 0)

    def test_pagination_empty_and_parameters(self):
        first = toolbox.search_skills("Blender", limit=3, skills_dirs=[])
        second = toolbox.search_skills("Blender", limit=3, offset=3, skills_dirs=[])
        combined = toolbox.search_skills("Blender", limit=6, skills_dirs=[])
        self.assertEqual(first["next_offset"], 3)
        self.assertEqual(first["total"], second["total"])
        self.assertEqual(first["matches"] + second["matches"], combined["matches"])
        self.assertFalse(toolbox.search_skills("Blender", offset=first["total"], skills_dirs=[])["matches"])
        for query in ["qzxqzxqz", "lütfen benim için bunu yap", "check the"]:
            answer = toolbox.select_skills(query, skills_dirs=[])
            self.assertEqual((answer["status"], answer["matches"], answer["next_offset"]), ("no_match", [], None))
        with self.assertRaises(ValueError):
            toolbox.search_skills("abc", limit=0)
        with self.assertRaises(ValueError):
            toolbox.select_skills(" ", skills_dirs=[])

    def test_cli_from_unrelated_directory(self):
        with tempfile.TemporaryDirectory() as temporary:
            output = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", str(toolbox.ROOT / "toolbox.py"),
                                     "select", "--skills-dir", temporary, "--json", "--limit", "1", "--offset", "0",
                                     "--", "Blender karakter rigging"], check=True, capture_output=True,
                                    cwd=temporary, encoding="utf-8")
            row = json.loads(output.stdout)["matches"][0]
            self.assertEqual((row["name"], row["source"]), ("blender-character-rigging", "catalog"))
            self.assertNotIn("path", row)


if __name__ == "__main__":
    unittest.main()
