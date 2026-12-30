import unittest

if __package__:
    from .checkout.preflight import evaluate_checkout_preflight
else:
    from checkout.preflight import evaluate_checkout_preflight


class CheckoutPreflightTests(unittest.TestCase):
    def setUp(self):
        self.product = {"marketplace_product_id": "6724267653"}
        self.snapshot = {"price": 69800, "stock_value": "3"}
        self.cookie = {"status": "READY"}
        self.account = {"authentication": "VALID"}
        self.cart = {
            "cart_id": "cart-1", "product_id": "6724267653", "quantity": 1,
            "shop_id": "shop-1", "warehouse_id": "warehouse-1",
            "checkout_address": {
                "address_id": "address-1", "district_id": "district-1",
                "city_id": "city-1", "postal_code": "15111",
                "latitude": "-6.2", "longitude": "106.6",
            },
            "selected_payment_gateway": "ALFAMART",
            "checkout_request_context": {
                "orders": [{"shipping": {"tts_id": "shipping-1"}}]
            },
        }
        self.address = self.cart["checkout_address"]
        self.cost = {
            "id": 9,
            "calculation": {
                "estimate_status": "COMPLETE",
                "estimated_total": {"amount": 63440},
                "components": {
                    "product_subtotal": {"amount": 69800},
                    "observed_grand_total": {"amount": 63440},
                },
            },
        }

    def test_ready_when_preparation_and_final_review_pass(self):
        result = evaluate_checkout_preflight(
            self.product, self.snapshot, self.cookie, self.account,
            self.cart, self.address, self.cost,
        )
        self.assertEqual("READY_FOR_MANUAL_REVIEW", result["status"])
        self.assertEqual(0, result["reconciliation_delta"])
        self.assertEqual(9, result["cost_snapshot_id"])
        self.assertEqual("NOT_EXECUTED", result["order_submission"])

    def test_missing_cost_snapshot_blocks_preflight(self):
        result = evaluate_checkout_preflight(
            self.product, self.snapshot, self.cookie, self.account,
            self.cart, self.address, None,
        )
        self.assertEqual("BLOCKED", result["status"])
        self.assertIn("checkout_cost_snapshot", result["blocking_checks"])

    def test_preparation_blocker_prevents_ready_status(self):
        account = {"authentication": "UNVERIFIED"}
        result = evaluate_checkout_preflight(
            self.product, self.snapshot, self.cookie, account,
            self.cart, self.address, self.cost,
        )
        self.assertEqual("BLOCKED", result["status"])
        self.assertIn("account_authentication", result["blocking_checks"])

    def test_total_mismatch_requires_review(self):
        cost = {
            "id": 10,
            "calculation": {
                "estimate_status": "COMPLETE",
                "estimated_total": {"amount": 64000},
                "components": {
                    "product_subtotal": {"amount": 69800},
                    "observed_grand_total": {"amount": 63440},
                },
            },
        }
        result = evaluate_checkout_preflight(
            self.product, self.snapshot, self.cookie, self.account,
            self.cart, self.address, cost,
        )
        self.assertEqual("REVIEW_REQUIRED", result["status"])
        self.assertEqual(-560, result["reconciliation_delta"])


if __name__ == "__main__":
    unittest.main()
