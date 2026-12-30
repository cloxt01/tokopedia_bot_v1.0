"""Tests for the read-only final checkout review gate."""
import unittest

from checkout.final_review import evaluate_final_checkout


class FinalCheckoutReviewTests(unittest.TestCase):
    def _checkout(self):
        return {
            "cart_id": "cart-1", "product_id": "product-1", "quantity": 1,
            "shop_id": "shop-1", "warehouse_id": "warehouse-1",
            "checkout_address": {"address_id": "address-1", "district_id": 1, "postal_code": "12345"},
            "selected_payment_gateway": "BRIVA",
            "checkout_request_context": {"orders": [{"shipping": {"tts_id": "ship-1"}}]},
        }

    def _calculation(self, observed=100, estimated=100, status="COMPLETE"):
        return {
            "estimate_status": status,
            "estimated_total": {"amount": estimated},
            "components": {
                "product_subtotal": {"amount": 100},
                "observed_grand_total": {"amount": observed},
            },
        }

    def test_ready_when_checkout_is_complete_and_totals_reconcile(self):
        result = evaluate_final_checkout(self._checkout(), self._calculation())
        self.assertEqual(result["status"], "READY_FOR_MANUAL_REVIEW")
        self.assertEqual(result["reconciliation_delta"], 0)
        self.assertEqual(result["order_submission"], "NOT_EXECUTED")
        self.assertEqual(result["payment_execution"], "NOT_EXECUTED")

    def test_mismatch_requires_review_and_is_not_silently_adjusted(self):
        result = evaluate_final_checkout(self._checkout(), self._calculation(observed=80, estimated=100))
        self.assertEqual(result["status"], "REVIEW_REQUIRED")
        self.assertEqual(result["reconciliation_delta"], -20)

    def test_missing_service_fee_blocks_incomplete_estimate(self):
        result = evaluate_final_checkout(self._checkout(), self._calculation(estimated=None, status="PARTIAL"))
        self.assertEqual(result["status"], "BLOCKED")
        self.assertIn("cost_estimate", [item["name"] for item in result["checks"]])

    def test_missing_payment_or_shipping_blocks_review(self):
        checkout = self._checkout()
        checkout["selected_payment_gateway"] = ""
        checkout["checkout_request_context"]["orders"] = []
        result = evaluate_final_checkout(checkout, self._calculation())
        self.assertEqual(result["status"], "BLOCKED")


if __name__ == "__main__":
    unittest.main()
