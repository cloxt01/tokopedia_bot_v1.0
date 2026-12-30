import unittest

from product.stock_checker import evaluate_stock


class StockCheckerTests(unittest.TestCase):
    def test_first_stock_capture_is_baseline(self):
        result = evaluate_stock(None, {"stock_value": "3"})
        self.assertEqual(result["status"], "BASELINE_SAVED")

    def test_missing_stock_is_unavailable(self):
        result = evaluate_stock(None, {"stock_value": None, "availability": "unknown"})
        self.assertEqual(result["status"], "DATA_UNAVAILABLE")

    def test_existing_snapshot_without_stock_starts_stock_baseline(self):
        result = evaluate_stock({"stock_value": None}, {"stock_value": "6"})
        self.assertEqual(result["status"], "BASELINE_SAVED")

    def test_product_stock_decrease(self):
        result = evaluate_stock({"stock_value": "8"}, {"stock_value": "3"})
        self.assertEqual(result["changes"][0]["event"], "STOCK_DOWN")

    def test_product_stock_increase(self):
        result = evaluate_stock({"stock_value": "3"}, {"stock_value": "8"})
        self.assertEqual(result["changes"][0]["event"], "STOCK_UP")

    def test_product_runs_out(self):
        result = evaluate_stock({"stock_value": "2"}, {"stock_value": "0"})
        self.assertEqual(result["changes"][0]["event"], "OUT_OF_STOCK")

    def test_product_returns_to_stock(self):
        result = evaluate_stock({"stock_value": "0"}, {"stock_value": "1"})
        self.assertEqual(result["changes"][0]["event"], "BACK_IN_STOCK")

    def test_unknown_current_stock_does_not_create_false_change(self):
        result = evaluate_stock({"stock_value": "4"}, {"stock_value": None})
        self.assertEqual(result["status"], "DATA_UNAVAILABLE")

    def test_variant_stock_change_uses_child_product_id(self):
        previous = {"metadata_json": {"variant_children": [
            {"product_id": "child-1", "name": "Cokelat",
             "stock": {"stock": "3", "isBuyable": True}}
        ]}}
        current = {"metadata_json": {"variant_children": [
            {"product_id": "child-1", "name": "Cokelat",
             "stock": {"stock": "0", "isBuyable": False}}
        ]}}
        result = evaluate_stock(previous, current)
        self.assertEqual(result["changes"][0]["identity"], "child-1")
        self.assertEqual(result["changes"][0]["event"], "OUT_OF_STOCK")

    def test_variant_option_stock_without_child_records(self):
        previous = {"metadata_json": {"variants": [{"name": "Warna", "identifier": "color",
            "options": [{"value": "Hitam", "stock": "2"}]}]}}
        current = {"metadata_json": {"variants": [{"name": "Warna", "identifier": "color",
            "options": [{"value": "Hitam", "stock": "0"}]}]}}
        result = evaluate_stock(previous, current)
        self.assertEqual(result["changes"][0]["event"], "OUT_OF_STOCK")

    def test_variant_stock_increase(self):
        previous = {"metadata_json": {"variant_children": [
            {"product_id": "child-1", "stock": {"stock": "2"}}
        ]}}
        current = {"metadata_json": {"variant_children": [
            {"product_id": "child-1", "stock": {"stock": "5"}}
        ]}}
        result = evaluate_stock(previous, current)
        self.assertEqual(result["changes"][0]["event"], "STOCK_UP")

    def test_missing_variant_stock_is_not_inferred(self):
        previous = {"metadata_json": {"variant_children": [
            {"product_id": "child-1", "stock": {"stock": "2"}}
        ]}}
        current = {"metadata_json": {"variant_children": [
            {"product_id": "child-1", "stock": None}
        ]}}
        result = evaluate_stock(previous, current)
        self.assertEqual(result["status"], "DATA_UNAVAILABLE")

    def test_same_stock_is_no_change(self):
        result = evaluate_stock({"stock_value": "5"}, {"stock_value": "5"})
        self.assertEqual(result["status"], "NO_CHANGE")


if __name__ == "__main__":
    unittest.main()
