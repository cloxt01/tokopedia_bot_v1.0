import unittest
from datetime import datetime, timezone

if __package__:
    from .checkout.auto_order import evaluate_auto_order_plan
    from .cart.checkout_page import _extract_checkout_request_context
else:
    from checkout.auto_order import evaluate_auto_order_plan
    from cart.checkout_page import _extract_checkout_request_context


class AutoOrderPlanTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 31, 2, 0, tzinfo=timezone.utc)
        self.product = {"marketplace_product_id": "6724267653"}
        self.snapshot = {
            "price": 69800, "stock_value": "3",
            "captured_at": "2026-12-31T01:59:00+00:00",
        }
        self.checkout = {
            "cart_id": "cart-1", "product_id": "6724267653", "quantity": 1,
            "selected_payment_gateway": "BRIVA",
            "checkout_address": {
                "address_id": "addr-1", "district_id": "dist-1", "postal_code": "15111"
            },
            "checkout_request_context": {
                "orders": [{"shipping": {"tts_id": "ship-1"}}],
                "promo": {
                    "is_user_selected_voucher": True,
                    "attempted_promotion_payment_code": "",
                    "selected_voucher_meta": [],
                },
            },
        }
        self.cost = {"calculation": {
            "estimate_status": "COMPLETE", "currency": "IDR",
            "estimated_total": {"amount": 75000},
            "components": {"observed_grand_total": {"amount": 75000}},
        }}
        self.policy = {
            "max_product_price": 80000, "max_total": 100000,
            "max_quantity": 2, "max_evidence_age_seconds": 600,
        }
        self.account = {"authentication": "VALID"}

    def evaluate(self, **overrides):
        args = {
            "product": self.product, "latest_snapshot": self.snapshot,
            "checkout": self.checkout, "cost_snapshot": self.cost,
            "policy": self.policy, "account_report": self.account, "now": self.now,
        }
        args.update(overrides)
        return evaluate_auto_order_plan(**args)

    def test_none_voucher_policy_requires_no_promotion(self):
        policy = dict(self.policy, voucher_strategy="none")
        # Captured no-voucher request has the flag true; the empty list is decisive.
        promo = {"is_user_selected_voucher": True,
                 "attempted_promotion_payment_code": "", "selected_voucher_meta": []}
        checkout = dict(self.checkout, checkout_request_context={
            "orders": [{"shipping": {"tts_id": "ship-1"}}], "promo": promo})
        calc = dict(self.cost["calculation"])
        calc["components"] = dict(calc["components"], aggregate_voucher_discount={"amount": 0},
                                  aggregate_shipping_discount={"amount": 0})
        cost = {"calculation": calc}
        self.assertEqual("READY_FOR_TRANSACTION_AUTHORIZATION",
                         self.evaluate(policy=policy, checkout=checkout, cost_snapshot=cost)["status"])
        promo["selected_voucher_meta"] = [{"voucher_id": "test"}]
        self.assertIn("voucher_policy", self.evaluate(policy=policy, checkout=checkout, cost_snapshot=cost)["blocking_checks"])
        promo["selected_voucher_meta"] = []
        calc["components"]["aggregate_voucher_discount"] = {"amount": 1000}
        self.assertNotIn("voucher_policy", self.evaluate(policy=policy, checkout=checkout, cost_snapshot=cost)["blocking_checks"])
        self.assertIn("voucher_policy", self.evaluate(policy=dict(policy, voucher_strategy="cheapest"),
                      checkout=checkout, cost_snapshot=cost)["blocking_checks"])

    def test_recommended_and_cheapest_require_explicit_request_metadata(self):
        for strategy in ("recommended", "cheapest"):
            policy = dict(self.policy, voucher_strategy=strategy)
            checkout = dict(self.checkout, checkout_request_context={
                "orders": [{"shipping": {"tts_id": "ship-1"}}],
                "promo": {"selected_voucher_meta": [{"voucher_id": "v1"}],
                          "attempted_promotion_payment_code": ""},
            })
            result = self.evaluate(policy=policy, checkout=checkout)
            check = next(item for item in result["checks"] if item["name"] == "voucher_policy")
            self.assertEqual("PASS", check["status"], strategy)

    def test_empty_null_and_missing_strategy_default_to_none(self):
        checkout = dict(self.checkout, checkout_request_context={
            "orders": [{"shipping": {"tts_id": "ship-1"}}],
            "promo": {"selected_voucher_meta": [], "attempted_promotion_payment_code": ""},
        })
        for strategy in (None, "", "   "):
            policy = dict(self.policy, voucher_strategy=strategy)
            result = self.evaluate(policy=policy, checkout=checkout)
            check = next(item for item in result["checks"] if item["name"] == "voucher_policy")
            self.assertEqual("PASS", check["status"])
        result = self.evaluate(policy=self.policy, checkout=checkout)
        check = next(item for item in result["checks"] if item["name"] == "voucher_policy")
        self.assertEqual("PASS", check["status"])

    def test_unknown_voucher_strategy_is_blocked(self):
        result = self.evaluate(policy=dict(self.policy, voucher_strategy="aggressive"))
        self.assertIn("voucher_policy", result["blocking_checks"])

    def test_response_selected_vouchers_do_not_pollute_request_context(self):
        data = {
            "promo": {
                "is_user_selected_voucher": None,
                "selected_voucher_meta": [
                    {"voucher_id": "auto-shipping", "voucher_type_id": "shipping"},
                    {"voucher_id": "auto-discount", "voucher_type_id": "discount"},
                ],
            },
            "logistic": [{
                "unique_id": "order-1",
                "shipping_options": [{
                    "tts_id": "ship-1", "is_selected": True,
                    "insurance": {"is_selected": True},
                }],
            }],
        }
        product = {
            "cart_id": "cart-1",
            "purchase_protection_plan_data": {"is_selected": True},
        }
        context = _extract_checkout_request_context(data, product)
        self.assertTrue(context["promo"]["is_user_selected_voucher"])
        self.assertEqual([], context["promo"]["selected_voucher_meta"])
        self.assertEqual("", context["promo"]["attempted_promotion_payment_code"])

    def test_true_flag_with_empty_request_metadata_passes(self):
        policy = dict(self.policy, voucher_strategy="none")
        checkout = dict(self.checkout, checkout_request_context={
            "orders": [{"shipping": {"tts_id": "ship-1"}}],
            "promo": {"is_user_selected_voucher": True,
                      "attempted_promotion_payment_code": "",
                      "selected_voucher_meta": []},
        })
        result = self.evaluate(policy=policy, checkout=checkout)
        voucher_check = next(item for item in result["checks"] if item["name"] == "voucher_policy")
        self.assertEqual("PASS", voucher_check["status"])

    def test_selected_voucher_metadata_blocks_even_when_flag_is_true(self):
        policy = dict(self.policy, voucher_strategy="none")
        checkout = dict(self.checkout, checkout_request_context={
            "orders": [{"shipping": {"tts_id": "ship-1"}}],
            "promo": {"is_user_selected_voucher": True,
                      "attempted_promotion_payment_code": "",
                      "selected_voucher_meta": [{"voucher_id": "voucher-1"}]},
        })
        result = self.evaluate(policy=policy, checkout=checkout)
        self.assertIn("voucher_policy", result["blocking_checks"])

    def test_promotion_payment_code_blocks_with_empty_voucher_list(self):
        policy = dict(self.policy, voucher_strategy="none")
        checkout = dict(self.checkout, checkout_request_context={
            "orders": [{"shipping": {"tts_id": "ship-1"}}],
            "promo": {"is_user_selected_voucher": True,
                      "attempted_promotion_payment_code": "PROMO-CODE",
                      "selected_voucher_meta": []},
        })
        result = self.evaluate(policy=policy, checkout=checkout)
        self.assertIn("voucher_policy", result["blocking_checks"])

    def test_ready_plan_never_submits_order_or_payment(self):
        result = self.evaluate()
        self.assertEqual("READY_FOR_TRANSACTION_AUTHORIZATION", result["status"])
        self.assertEqual("NOT_EXECUTED", result["order_submission"])
        self.assertEqual("NOT_EXECUTED", result["payment_execution"])

    def test_blocks_price_above_cap(self):
        snapshot = dict(self.snapshot, price=90000)
        result = self.evaluate(latest_snapshot=snapshot)
        self.assertEqual("BLOCKED", result["status"])
        self.assertIn("product_price_cap", result["blocking_checks"])

    def test_blocks_stock_below_quantity(self):
        snapshot = dict(self.snapshot, stock_value="0")
        result = self.evaluate(latest_snapshot=snapshot)
        self.assertIn("stock", result["blocking_checks"])

    def test_blocks_total_mismatch(self):
        cost = {"calculation": {
            "estimate_status": "COMPLETE", "estimated_total": {"amount": 74000},
            "components": {"observed_grand_total": {"amount": 75000}},
        }}
        result = self.evaluate(cost_snapshot=cost)
        self.assertIn("total_cap_and_reconciliation", result["blocking_checks"])

    def test_blocks_stale_evidence(self):
        snapshot = dict(self.snapshot, captured_at="2026-12-31T01:00:00+00:00")
        result = self.evaluate(latest_snapshot=snapshot)
        self.assertIn("evidence_freshness", result["blocking_checks"])

    def test_blocks_unverified_account(self):
        result = self.evaluate(account_report={"authentication": "UNVERIFIED"})
        self.assertIn("account_authentication", result["blocking_checks"])

    def test_blocks_unexpected_variant(self):
        checkout = dict(self.checkout, product_id="999999")
        result = self.evaluate(checkout=checkout)
        self.assertIn("product_identity", result["blocking_checks"])

    def test_allows_only_explicitly_configured_variant(self):
        checkout = dict(self.checkout, product_id="999999")
        policy = dict(self.policy, expected_variant_product_id="999999")
        result = self.evaluate(checkout=checkout, policy=policy)
        self.assertEqual("READY_FOR_TRANSACTION_AUTHORIZATION", result["status"])


if __name__ == "__main__":
    unittest.main()
