import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import json
from core.environment import check_environment
from session.cookie_manager import inspect_cookie_file
from session.session_checker import inspect_session
from product.url_parser import parse_product_url
from product.catalog import save_product
from session.marketplace_probe import probe_cookie_api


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

    def test_marketplace_probe_returns_product_id_without_claiming_auth(self):
        class FakeResponse:
            status = 200
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read(self, size):
                return json.dumps([{"data": {"pdpGetLayout": {
                    "basicInfo": {"id": "123456789"}, "pdpSession": "opaque"
                }}}]).encode("utf-8")

        with tempfile.TemporaryDirectory() as tmp:
            cookie = Path(tmp) / "cookie.txt"
            cookie.write_text("sid=secret-value; other=abc", encoding="utf-8")
            fake_opener = unittest.mock.Mock()
            fake_opener.open.return_value = FakeResponse()
            with patch("session.marketplace_probe.urllib.request.build_opener",
                       return_value=fake_opener):
                result = probe_cookie_api(
                    cookie,
                    "https://www.tokopedia.com/toko/produk?aff=tracking"
                )
            request = fake_opener.open.call_args.args[0]
            self.assertEqual(request.full_url,
                "https://gql.tokopedia.com/graphql/PDPGetLayoutQuery")
            self.assertEqual(result["status"], "API_OK")
            self.assertEqual(result["product_id"], "123456789")
            self.assertEqual(result["authentication"], "UNVERIFIED")
            self.assertNotIn("secret-value", str(result))

    def test_marketplace_probe_rejects_invalid_url_without_network(self):
        with tempfile.TemporaryDirectory() as tmp:
            cookie = Path(tmp) / "cookie.txt"
            cookie.write_text("sid=secret-value", encoding="utf-8")
            with patch("session.marketplace_probe.urllib.request.build_opener") as mocked:
                result = probe_cookie_api(cookie, "https://example.com/a/b")
            mocked.assert_not_called()
            self.assertEqual(result["status"], "INVALID_PRODUCT_URL")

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
