"""Tests for the read-only PDP variant report."""
import json
import unittest
from pathlib import Path
import sys

V2_DIR = Path(__file__).resolve().parent
if str(V2_DIR) not in sys.path:
    sys.path.insert(0, str(V2_DIR))

from product.variants import inspect_product_variants


class ProductVariantTests(unittest.TestCase):
    def test_returns_variant_groups_options_and_children(self):
        product = {
            "variants": ["manual option"],
            "pdp_snapshot_json": json.dumps({
                "source": "TOKOPEDIA_PDP_READ_ONLY",
                "variant_status": "RETURNED",
                "variants": [{"name": "Warna", "identifier": "color",
                              "options": [{"value": "Hitam", "stock": 4},
                                          {"value": "Putih", "stock": None}]}],
                "variant_children": [{"product_id": "123-1", "name": "Mouse Hitam",
                                      "option_name": "Hitam", "price": 120000,
                                      "price_formatted": "Rp120.000", "stock": 4}]
            })
        }
        report = inspect_product_variants(product)
        self.assertEqual(report["status"], "VARIANT_DATA_RECEIVED")
        self.assertEqual(report["groups"][0]["name"], "Warna")
        self.assertEqual(report["groups"][0]["options"][0]["value"], "Hitam")
        self.assertEqual(report["children"][0]["product_id"], "123-1")
        self.assertEqual(report["manual_variants"], ["manual option"])

    def test_manual_variants_are_not_reported_as_verified(self):
        report = inspect_product_variants({"variants": ["Merah"], "pdp_snapshot_json": None})
        self.assertEqual(report["status"], "PDP_NOT_CHECKED")
        self.assertEqual(report["variant_status"], "UNKNOWN")
        self.assertEqual(report["source"], "MANUAL")

    def test_non_variant_product(self):
        report = inspect_product_variants({
            "variants": [],
            "pdp_snapshot_json": json.dumps({
                "variant_status": "NOT_APPLICABLE", "variants": [], "variant_children": []
            })
        })
        self.assertEqual(report["status"], "NOT_APPLICABLE")
        self.assertEqual(report["groups"], [])

    def test_invalid_snapshot_is_not_guessed(self):
        report = inspect_product_variants({"variants": [], "pdp_snapshot_json": "{bad"})
        self.assertEqual(report["status"], "SNAPSHOT_INVALID")
        self.assertEqual(report["variant_status"], "UNKNOWN")


if __name__ == "__main__":
    unittest.main()
