import unittest

from product.price_checker import evaluate_price


class PriceCheckerTests(unittest.TestCase):
    def test_first_valid_price_saves_baseline(self):
        self.assertEqual(evaluate_price(None, {"price": 55840, "currency": "IDR"})["status"], "BASELINE_SAVED")

    def test_price_increase(self):
        result = evaluate_price({"price": 50000, "currency": "IDR"}, {"price": 55840, "currency": "IDR"})
        self.assertEqual(result["status"], "PRICE_UP")
        self.assertEqual(result["delta"], 5840)
        self.assertEqual(result["delta_percent"], 11.68)

    def test_price_decrease(self):
        result = evaluate_price({"price": 55840, "currency": "IDR"}, {"price": 50000, "currency": "IDR"})
        self.assertEqual(result["status"], "PRICE_DOWN")
        self.assertEqual(result["delta"], -5840)

    def test_no_change(self):
        result = evaluate_price({"price": 55840, "currency": "IDR"}, {"price": 55840, "currency": "IDR"})
        self.assertEqual(result["status"], "NO_CHANGE")

    def test_currency_change_does_not_compare_amounts(self):
        result = evaluate_price({"price": 10, "currency": "USD"}, {"price": 15000, "currency": "IDR"})
        self.assertEqual(result["status"], "CURRENCY_CHANGED")
        self.assertNotIn("delta", result)
        self.assertNotIn("delta_percent", result)

    def test_missing_price_is_unavailable(self):
        result = evaluate_price({"price": 100, "currency": "IDR"}, {"price": None})
        self.assertEqual(result["status"], "DATA_UNAVAILABLE")

    def test_previous_snapshot_without_price_starts_baseline(self):
        result = evaluate_price({"price": None}, {"price": 100, "currency": "IDR"})
        self.assertEqual(result["status"], "BASELINE_SAVED")


if __name__ == "__main__":
    unittest.main()
