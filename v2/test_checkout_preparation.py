import json
import tempfile
import unittest
from pathlib import Path

from checkout.preparation import (
    build_readiness, load_json_profile, validate_address, validate_cart,
)


class CheckoutPreparationTests(unittest.TestCase):
    def setUp(self):
        self.product = {
            "marketplace_product_id": "6724267653",
            "pdp_snapshot_json": json.dumps({
                "variant_children": [{"product_id": "6724267655", "name": "PINK"}]
            }),
        }
        self.cart = {
            "cart_id": "cart-1", "product_id": "6724267655",
            "quantity": 1, "shop_id": "shop-1", "warehouse_id": "wh-1",
        }
        self.address = {
            "address_id": "addr-1", "district_id": "d-1", "city_id": "c-1",
            "postal_code": "15111", "latitude": "-6.2", "longitude": "106.6",
        }

    def test_cart_accepts_verified_variant_child_id(self):
        self.assertEqual("READY", validate_cart(self.cart, self.product)["status"])

    def test_cart_rejects_mismatched_product_id(self):
        cart = dict(self.cart, product_id="999")
        self.assertEqual("NOT_READY", validate_cart(cart, self.product)["status"])

    def test_cart_rejects_missing_fields(self):
        self.assertEqual("NOT_READY", validate_cart({"product_id": "6724267653"}, self.product)["status"])

    def test_cart_rejects_zero_quantity(self):
        self.assertEqual("NOT_READY", validate_cart(dict(self.cart, quantity=0), self.product)["status"])

    def test_cart_rejects_boolean_quantity(self):
        self.assertEqual("NOT_READY", validate_cart(dict(self.cart, quantity=True), self.product)["status"])

    def test_cart_unknown_without_catalog_identity(self):
        self.assertEqual("UNKNOWN", validate_cart(self.cart, {})["status"])

    def test_address_ready_when_complete(self):
        self.assertEqual("READY", validate_address(self.address)["status"])

    def test_address_rejects_missing_fields(self):
        self.assertEqual("NOT_READY", validate_address({"address_id": "a"})["status"])

    def test_address_rejects_invalid_coordinates(self):
        bad = dict(self.address, latitude=120)
        self.assertEqual("NOT_READY", validate_address(bad)["status"])

    def test_profile_loader_does_not_echo_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "profile.json"
            path.write_text('{"phone":"secret"}', encoding="utf-8")
            data, status = load_json_profile(path)
        self.assertEqual("LOADED", status)
        self.assertEqual("secret", data["phone"])

    def test_profile_loader_reports_missing_file(self):
        _, status = load_json_profile("missing-profile-file.json")
        self.assertEqual("FILE_NOT_FOUND", status)

    def test_readiness_blocks_unverified_authentication(self):
        snapshot = {"price": 1000, "stock_value": "3", "metadata_json": "{}"}
        report = build_readiness(
            self.product, snapshot, {"status": "READY"},
            {"authentication": "UNVERIFIED"}, self.cart, self.address,
        )
        self.assertEqual("NOT_READY", report["status"])
        self.assertIn("account_authentication", report["blocking_checks"])

    def test_readiness_passes_only_when_all_checks_pass(self):
        snapshot = {"price": 1000, "stock_value": "3", "metadata_json": "{}"}
        report = build_readiness(
            self.product, snapshot, {"status": "READY"},
            {"authentication": "VALID"}, self.cart, self.address,
        )
        self.assertEqual("READY", report["status"])
        self.assertEqual([], report["blocking_checks"])

    def test_unknown_stock_does_not_pass(self):
        snapshot = {"price": 1000, "stock_value": None, "metadata_json": "{}"}
        report = build_readiness(
            self.product, snapshot, {"status": "READY"},
            {"authentication": "VALID"}, self.cart, self.address,
        )
        self.assertEqual("UNKNOWN", report["checks"]["stock_observation"]["status"])


if __name__ == "__main__":
    unittest.main()
