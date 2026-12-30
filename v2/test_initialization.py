import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from core.environment import check_environment
from session.cookie_manager import inspect_cookie_file
from session.session_checker import inspect_session
from product.url_parser import parse_product_url
from product.catalog import save_product


class InitializationTests(unittest.TestCase):
    def test_environment(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "data").mkdir()
            report = check_environment(root)
            self.assertEqual(report["v2_directory"], "OK")
            self.assertEqual(report["data_directory"], "OK")

    def test_missing_cookie(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(inspect_cookie_file(None)["status"], "MISSING")

    def test_cookie_values_are_not_returned(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "cookie.txt"
            path.write_text("session_secret=do-not-print; preference=abc", encoding="utf-8")
            result = inspect_cookie_file(path)
            self.assertEqual(result["format"], "COOKIE_HEADER")
            self.assertNotIn("do-not-print", str(result))

    def test_session_is_unverified(self):
        result = inspect_session({"status": "READY"})
        self.assertEqual(result["verification"], "UNVERIFIED")

    def test_tokopedia_url(self):
        result = parse_product_url("https://www.tokopedia.com/toko-contoh/produk-contoh")
        self.assertTrue(result["valid"])
        self.assertEqual(result["shop_slug"], "toko-contoh")
        self.assertEqual(result["data_status"], "URL_PARSED_ONLY")

    def test_reject_other_host(self):
        self.assertFalse(parse_product_url("https://example.com/shop/product")["valid"])

    def test_save_manual_product(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "data" / "products.sqlite3"
            result = save_product(
                db,
                "https://www.tokopedia.com/toko/produk",
                "Produk Uji",
                125000,
                variants=["Hitam", "Biru", "Hitam"],
                availability="unknown",
            )
            self.assertEqual(result["status"], "SAVED")
            self.assertEqual(result["variants"], ["Hitam", "Biru"])
            self.assertEqual(result["source"], "MANUAL")
            self.assertTrue(db.exists())

    def test_invalid_manual_product_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                save_product(
                    Path(tmp) / "products.sqlite3",
                    "https://example.com/toko/produk",
                    "Produk Uji",
                    1000,
                )


if __name__ == "__main__":
    unittest.main()
