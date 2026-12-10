"""Check packaged identifiers, snapshot accounting, and portable lookup behavior."""
import gzip
import hashlib
import json
from collections import Counter
from pathlib import Path
import sys
import unittest
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from mcp_catalog import DATA, lookup, origin_link
from tools.build_mcp_catalog import classify


class PublicCatalogTest(unittest.TestCase):
    def test_all_published_rows_are_minimal_and_accounted_for(self):
        manifest = json.loads((DATA / "mcp-manifest.json").read_text(encoding="utf8"))
        coverage = manifest["coverage_ledger"]
        ledger_blob = (DATA / coverage["file"]).read_bytes()
        self.assertEqual(hashlib.sha256(ledger_blob).hexdigest(), coverage["file_sha256"])
        ledger = json.loads(gzip.decompress(ledger_blob))["sources"]
        self.assertEqual(set(ledger), set(manifest["sources"]))
        self.assertEqual(coverage["excluded_records"], sum(len(rows) for rows in ledger.values()))
        for source, stats in manifest["sources"].items():
            packed = (DATA / stats["file"]).read_bytes()
            self.assertEqual(hashlib.sha256(packed).hexdigest(), stats["file_sha256"])
            rows = json.loads(gzip.decompress(packed))
            self.assertEqual(len(rows), stats["counts"]["included"])
            self.assertEqual(stats["snapshot_records"], sum(stats["counts"].values()))
            self.assertEqual(len(rows), len({row[0] for row in rows}))
            self.assertTrue(all(len(row) == (3 if source == "docker" else 2) and isinstance(row[0], str)
                                and isinstance(row[1], list) and row[1] for row in rows))
            excluded = ledger[source]
            self.assertEqual(excluded, sorted(excluded))
            self.assertTrue(all(len(row) == 2 and len(row[0]) == 64 for row in excluded))
            for digest, reason in excluded:
                self.assertRegex(digest, r"^[0-9a-f]{64}$")
                self.assertIn(reason, {"needs_scope_review", "scope_or_sensitive", "unclassified",
                                       "private_or_internal", "prior_scope_review", "unverified_identity"})
            self.assertEqual(Counter(row[1] for row in excluded),
                             {k: v for k, v in stats["counts"].items() if k != "included"})
            withheld = {row[0] for row in excluded}
            included = {hashlib.sha256(row[0].encode("utf8")).hexdigest() for row in rows}
            self.assertEqual(len(withheld), len(excluded))
            self.assertFalse(included & withheld)
            entire_source = included | withheld
            self.assertEqual(len(entire_source), stats["snapshot_records"])
            self.assertEqual(hashlib.sha256("\n".join(sorted(entire_source)).encode("ascii")).hexdigest(),
                             stats["identity_set_sha256"])

    def test_discovery_pagination_and_docker_product_links(self):
        for source in ("registry", "community"):
            first = lookup("Blender", source=source, limit=1)
            self.assertEqual(first["next_offset"], 1)
            second = lookup("Blender", source=source, offset=1, limit=1)
            self.assertNotEqual(first["matches"], second["matches"])
            entry = first["matches"][0]
            self.assertEqual(set(entry), {"name", "topics", "source", "url"})
            self.assertEqual(lookup(entry["name"], source=source)["matches"][0], entry)
            self.assertEqual(urlsplit(entry["url"]).scheme, "https")
        self.assertEqual(lookup("zzqsynthetictestnomatch")["status"], "no_match")
        self.assertEqual(origin_link("community", "example/guide"), "https://github.com/example/guide")
        product = lookup("cloudflare-docs", source="docker", limit=1)["matches"][0]
        self.assertEqual(product["name"], "cloudflare-docs")
        self.assertEqual(product["url"], "https://hub.docker.com/mcp/server/cloudflare-docs/overview")
        docker_page = lookup("software", source="docker", limit=20)
        self.assertGreater(docker_page["total"], 20)
        self.assertTrue(any(m.get("repository_url", "").startswith("https://github.com/")
                            for m in docker_page["matches"]))

    def test_filter_uses_capability_evidence_and_drops_private_or_indeterminate_rows(self):
        base = {"name": "org.example/quartz", "categories": ["tablo-hesap"],
                "source": "official-mcp-registry", "description": "Organizes workbook sheets by calendar quarter."}
        self.assertEqual(classify(base, "registry")[0], "included")
        new_subject = {**base, "categories": ["genel"],
                       "description": "Computes tide phases for estuary buoys at selected stations."}
        self.assertEqual(classify(new_subject, "registry"), ("included", ["other public services"]))
        for description in ("Regional species taxonomy describing wildlife conservation for biology students.",
                            "Public security advisories summarize dependency updates and patch inventory."):
            self.assertEqual(classify({**base, "description": description}, "registry")[0], "included")
        for patch in [
            {"name": "x @example.invalid/abc"}, {"description": "Private repository for payroll"},
            {"description": "An intrusive exploit toolkit with workbook reporting features"},
            {"description": "Personal biological weapons resource"},
            {"description": "An unspecified integration.", "categories": []},
        ]:
            self.assertNotEqual(classify({**base, **patch}, "registry")[0], "included")
        community = {"name": "example/quartz", "source": "github-community-mcp-repositories",
                     "repositoryUrl": "https://example.invalid/private", "categories": ["Marketing"],
                     "description": "Prepares monthly content calendars."}
        self.assertEqual(classify(community, "community")[0], "unverified_identity")
