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

    @unittest.skipUnless(sys.platform == "win32" and importlib.util.find_spec("PIL"),
                         "Short path names are a Windows feature and the workflow needs Pillow")
    def test_archive_handoff_through_windows_short_path(self):
        import ctypes

        with tempfile.TemporaryDirectory(prefix="toolbox-long-directory-name-") as temporary:
            long_path = str(Path(temporary).resolve())
            get_short_name = ctypes.windll.kernel32.GetShortPathNameW
            length = get_short_name(long_path, None, 0)
            if not length:
                self.skipTest("The volume did not supply a short path")
            short_path = ctypes.create_unicode_buffer(length)
            self.assertTrue(get_short_name(long_path, short_path, length))
            if short_path.value.casefold() == long_path.casefold():
                self.skipTest("The volume does not create distinct short names")
            output = Path(short_path.value) / "delivery"
            call = subprocess.run(
                [sys.executable, ROOT / "workflows/run.py", "delivery-workflow",
                 "--input", ROOT / "examples/page-handoff.json", "--output", output],
                capture_output=True, encoding="utf8")
            self.assertEqual(call.returncode, 0, call.stderr)
            self.assertEqual(json.loads(call.stdout)["steps"][1]["result"]["verifiedFiles"], 1)
            self.assertTrue((Path(long_path) / "delivery/assemble/book.cbz").is_file())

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
