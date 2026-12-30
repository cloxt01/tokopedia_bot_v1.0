import json
import unittest

from product.monitoring import compare_snapshots, latest_changes


class ProductMonitoringTests(unittest.TestCase):
    def test_detects_price_direction_and_percentage(self):
        changes = compare_snapshots(
            {"price": 22000, "currency": "IDR"},
            {"price": 25000, "currency": "IDR"},
        )
        price = next(item for item in changes if item["field"] == "price")
        self.assertEqual(price["direction"], "UP")
        self.assertEqual(price["delta"], 3000)
        self.assertEqual(price["delta_percent"], 13.64)

    def test_detects_price_drop(self):
        changes = compare_snapshots(
            {"price": 25000, "currency": "IDR"},
            {"price": 22000, "currency": "IDR"},
        )
        price = next(item for item in changes if item["field"] == "price")
        self.assertEqual(price["direction"], "DOWN")
        self.assertEqual(price["delta_percent"], -12.0)

    def test_does_not_calculate_percentage_across_currencies(self):
        changes = compare_snapshots(
            {"price": 10, "currency": "USD"},
            {"price": 15000, "currency": "IDR"},
        )
        price = next(item for item in changes if item["field"] == "price")
        self.assertNotIn("delta_percent", price)

    def test_detects_review_sold_rating_and_availability_changes(self):
        changes = compare_snapshots(
            {"rating": 4.8, "review_count": 10, "sold_label": "10",
             "availability": "unknown", "stock_value": "10"},
            {"rating": 4.9, "review_count": 12, "sold_label": "12",
             "availability": "in_stock", "stock_value": "8"},
        )
        self.assertEqual(
            {item["field"] for item in changes},
            {"rating", "review_count", "sold_label", "availability", "stock_value"},
        )

    def test_detects_variant_stock_price_and_buyable_changes(self):
        previous = {"metadata_json": json.dumps({"variant_children": [
            {"product_id": "6724267653", "name": "Cokelat", "price": 55840,
             "stock": {"stock": "3", "isBuyable": True}},
            {"product_id": "6724267655", "name": "PINK", "price": 55840,
             "stock": {"stock": "9", "isBuyable": True}},
        ]})}
        current = {"metadata_json": json.dumps({"variant_children": [
            {"product_id": "6724267653", "name": "Cokelat", "price": 52840,
             "stock": {"stock": "2", "isBuyable": True}},
            {"product_id": "6724267655", "name": "PINK", "price": 55840,
             "stock": {"stock": "9", "isBuyable": False}},
        ]})}
        changes = compare_snapshots(previous, current)
        fields = {item["field"] for item in changes}
        self.assertEqual(fields, {
            "variant[6724267653].price",
            "variant[6724267653].stock",
            "variant[6724267655].is_buyable",
        })

    def test_detects_variant_added_and_removed(self):
        previous = {"metadata_json": json.dumps({"variant_children": [
            {"product_id": "one", "price": 100, "stock": {"stock": "2"}}
        ]})}
        current = {"metadata_json": json.dumps({"variant_children": [
            {"product_id": "two", "price": 100, "stock": {"stock": "2"}}
        ]})}
        changes = compare_snapshots(previous, current)
        self.assertEqual(
            {item["field"] for item in changes},
            {"variant[one].presence", "variant[two].presence"},
        )

    def test_ignores_missing_variant_metadata(self):
        self.assertEqual(compare_snapshots({}, {"metadata_json": "{bad"}), [])

    def test_baseline_when_only_one_snapshot_exists(self):
        result = latest_changes([{"id": 1, "captured_at": "2026-12-30T00:00:00+00:00"}])
        self.assertEqual(result["status"], "BASELINE_ONLY")

    def test_latest_changes_compares_two_newest_rows(self):
        history = [
            {"id": 3, "captured_at": "2026-12-03", "price": 25000, "currency": "IDR"},
            {"id": 2, "captured_at": "2026-12-02", "price": 22000, "currency": "IDR"},
            {"id": 1, "captured_at": "2026-12-01", "price": 20000, "currency": "IDR"},
        ]
        result = latest_changes(history)
        self.assertEqual(result["status"], "CHANGES_DETECTED")
        self.assertEqual(result["previous"]["id"], 2)
        self.assertEqual(result["current"]["id"], 3)


if __name__ == "__main__":
    unittest.main()
