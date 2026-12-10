from decimal import Decimal
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]


class DeliveryTest(unittest.TestCase):
    @unittest.skipUnless(importlib.util.find_spec("PIL"), "The delivery runner needs Pillow")
    def test_archive_handoff_preserves_both_pages(self):
        with tempfile.TemporaryDirectory() as temporary:
            destination = Path(temporary) / "delivery"
            call = subprocess.run(
                [sys.executable, ROOT / "workflows/run.py", "delivery-workflow",
                 "--input", ROOT / "examples/page-handoff.json", "--output", destination],
                cwd=temporary, capture_output=True, check=True, encoding="utf8")
            self.assertEqual(json.loads(call.stdout)["steps"][1]["result"]["verifiedFiles"], 1)
            with ZipFile(destination / "assemble/book.cbz") as book:
                self.assertEqual(book.read("0001.png"), (ROOT / "examples/weaving/drawdown.png").read_bytes())
                self.assertEqual(book.read("0002.png"), (ROOT / "examples/vector/overlay.png").read_bytes())

    @unittest.skipUnless(importlib.util.find_spec("openpyxl"), "Invoice export needs openpyxl")
    def test_invoice_reopens_with_literal_description_and_missing_price(self):
        from openpyxl import load_workbook
        from workflows.invoice_workbook import write_workbook

        report = {"source": "example.png", "assessment": "NEEDS_REVIEW", "currencyCodesObserved": [],
                  "controls": {"total": "10.05"}, "issues": [],
                  "rows": [{"page": 1, "description": "=1+2", "quantity": "1", "unitPrice": None,
                            "amount": "10.05", "issues": ["missing_or_ambiguous_unitPrice"]}]}
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "invoice.xlsx"
            write_workbook(report, path)
            workbook = load_workbook(path)
            try:
                sheet = workbook.active
                self.assertEqual(sheet["C9"].data_type, "s")
                self.assertEqual(sheet["C9"].value, "=1+2")
                self.assertIsNone(sheet["E9"].value)
                self.assertIsNotNone(sheet["E9"].comment)
                self.assertEqual(Decimal(str(sheet["F9"].value)), Decimal("10.05"))
                self.assertEqual(sheet["G9"].data_type, "f")
            finally:
                workbook.close()
