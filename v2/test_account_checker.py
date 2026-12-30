"""Tests for the authenticated Account API cookie check."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import sys

# Make the V2 package directory importable when tests run from the repo root.
V2_DIR = Path(__file__).resolve().parent
if str(V2_DIR) not in sys.path:
    sys.path.insert(0, str(V2_DIR))

from session.account_checker import check_account_cookie


class _Response:
    status = 200
    def __init__(self, payload):
        self.payload = json.dumps(payload).encode()
    def __enter__(self): return self
    def __exit__(self, *args): return False
    def read(self, limit): return self.payload


class _Opener:
    def __init__(self, payload): self.payload = payload
    def open(self, request, timeout):
        self.request = request
        return _Response(self.payload)


class AccountCheckerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.cookie = Path(self.temp.name) / "cookie.txt"
        self.cookie.write_text("TKPD=sample-session", encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def test_authenticated_account_and_shop(self):
        payload = [{"data": {
            "user": {"id": "123", "isLoggedIn": True, "name": "Tester"},
            "userShopInfo": {"info": {"shopId": "456", "shopName": "Test Shop"},
                             "owner": {"isPowerMerchant": True}},
            "wallet": {"ovoCash": "SHOULD_NOT_BE_READ"}
        }}]
        opener = _Opener(payload)
        with patch("session.account_checker.urllib.request.build_opener", return_value=opener):
            report = check_account_cookie(self.cookie)
        self.assertEqual(report["status"], "AUTHENTICATED")
        self.assertEqual(report["account_id"], "123")
        self.assertEqual(report["shop_name"], "Test Shop")
        self.assertTrue(report["power_merchant"])
        self.assertNotIn("wallet", report)

    def test_logged_out_cookie(self):
        with patch("session.account_checker.urllib.request.build_opener",
                   return_value=_Opener([{"data": {"user": {"isLoggedIn": False}}}])):
            report = check_account_cookie(self.cookie)
        self.assertEqual(report["status"], "NOT_AUTHENTICATED")
        self.assertEqual(report["authentication"], "INVALID")

    def test_missing_cookie_file(self):
        report = check_account_cookie(self.cookie.with_name("missing.txt"))
        self.assertEqual(report["status"], "COOKIE_FILE_ERROR")


if __name__ == "__main__":
    unittest.main()
