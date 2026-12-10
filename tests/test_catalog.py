import collections
import gzip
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
        coverage = json.loads((toolbox.CATALOG.parent / "coverage.json").read_text(encoding="utf-8"))
        self.assertEqual(len(rows), coverage["published"])
        self.assertEqual(len(rows) + coverage["bundled"] + sum(coverage["withheld"].values()), coverage["input_unique"])
        self.assertEqual(sum(coverage["reference_types"].values()), len(rows))
        self.assertEqual(len(rows), len({r["sha256"] for r in rows}))
        for row in rows:
            required = {"name", "topics", "publisher", "sha256", "url", "reference"}
            self.assertTrue(required <= set(row) <= required | {"upstream_sha256"})
            url = urlsplit(row["url"])
            self.assertEqual(url.scheme, "https")
            if row["reference"] == "verified_git_guide":
                self.assertEqual(url.netloc, "github.com")
                self.assertTrue(url.path.startswith("/" + row["publisher"] + "/blob/"))
                self.assertRegex(url.path.lower(), r"/blob/[0-9a-f]{40}/.+\.md$")
            else:
                self.assertIn(row["reference"], {"publisher_document", "publisher_updated_document", "publisher_package"})
                self.assertEqual(url.hostname, row["publisher"])
            self.assertRegex(row["sha256"], r"^[a-f0-9]{64}$")
            if "upstream_sha256" in row:
                self.assertRegex(row["upstream_sha256"], r"^[a-f0-9]{64}$")
            self.assertIsInstance(row["topics"], list)

    def test_complete_identifier_ledger(self):
        folder = toolbox.CATALOG.parent
        coverage = json.loads((folder / "coverage.json").read_text(encoding="utf-8"))
        raw = (folder / "skill-coverage-ledger.json.gz").read_bytes()
        self.assertEqual(raw[4:8], b"\0\0\0\0")
        ledger = json.loads(gzip.decompress(raw))
        self.assertEqual(ledger["fields"], ["sha256", "status"])
        records = ledger["records"]
        self.assertEqual(records, sorted(records))
        self.assertEqual(len(records), coverage["input_unique"])
        self.assertEqual(len(dict(records)), len(records))
        for digest, status in records:
            self.assertRegex(digest, r"^[a-f0-9]{64}$")
        counts = collections.Counter(status for digest, status in records)
        self.assertEqual(dict(counts), {**coverage["withheld"], **coverage["reference_types"],
                                       "bundled": coverage["bundled"]})
        public = {sha: state for sha, state in records if state in coverage["reference_types"]}
        items = json.loads(toolbox.CATALOG.read_text(encoding="utf-8"))
        self.assertEqual(public, {row["sha256"]: row["reference"] for row in items})

    def test_publisher_supplement_is_searchable_and_deduplicated(self):
        folder = toolbox.CATALOG.parent
        data = json.loads((folder / "publisher-supplement.json").read_text(encoding="utf-8"))
        local_ids = {r[0] for r in json.loads(gzip.decompress(
            (folder / "skill-coverage-ledger.json.gz").read_bytes()))["records"]}
        self.assertTrue(set(data["overlap_sha256"]) <= local_ids)
        self.assertEqual(data["input_receipts"], data["overlap_with_primary"] + data["additional_candidates"])
        self.assertEqual(data["additional_candidates"], data["published"] + data["withheld"] + data["duplicate_receipts"])
        self.assertEqual(sum(data["verification"].values()), data["published"])
        self.assertFalse({r["sha256"] for r in data["items"]} & local_ids)
        for row in data["items"]:
            with self.subTest(guide=row["name"]):
                self.assertEqual(urlsplit(row["url"]).hostname, row["publisher"])
                matches = toolbox.search_skills(row["name"], limit=100, skills_dirs=[])["matches"]
                self.assertIn(row["sha256"], {r["sha256"] for r in matches})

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
            self.assertFalse(any(r["source"] == "installed" for r in
                                 toolbox.search_skills("incomplete", limit=5000, skills_dirs=roots)["matches"]))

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
