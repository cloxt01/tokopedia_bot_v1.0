import unittest
import tempfile
import sqlite3
from contextlib import closing
from pathlib import Path

if __package__:
    from .checkout.cost_audit import calculate_checkout_cost
    from .cart.store import save_checkout_cost_snapshot, latest_checkout_cost_snapshot
else:
    from checkout.cost_audit import calculate_checkout_cost
    from cart.store import save_checkout_cost_snapshot, latest_checkout_cost_snapshot


class CheckoutCostAuditTests(unittest.TestCase):
    def test_complete_explicit_cost_components(self):
        result = calculate_checkout_cost({
            "unit_price": 100000, "original_unit_price": 120000, "quantity": 2,
            "shipping_options_selected": [{
                "normal_price": 20000, "sale_price": 15000,
                "insurance": {"is_selected": True, "price": 3000},
            }],
            "purchase_protection": {"is_selected": True, "protection_price": 2000},
            "price_components": [{"label": "Biaya Layanan", "final_price": 1000}],
            "observed_grand_total": 190000,
        })
        self.assertEqual(result["components"]["product_subtotal"]["amount"], 200000)
        self.assertEqual(result["components"]["product_discount_observed"]["amount"], 40000)
        self.assertEqual(result["components"]["shipping_selected"]["amount"], 15000)
        self.assertEqual(result["components"]["shipping_discount_observed"]["amount"], 5000)
        self.assertEqual(result["estimated_total"]["amount"], 221000)
        self.assertEqual(result["estimate_status"], "COMPLETE")

    def test_unselected_shipping_options_are_not_added(self):
        result = calculate_checkout_cost({
            "unit_price": 50000, "quantity": 1,
            "shipping_options_selected": [],
        })
        self.assertIsNone(result["components"]["shipping_selected"]["amount"])
        self.assertEqual(result["estimate_status"], "PARTIAL")

    def test_unknown_values_remain_null(self):
        result = calculate_checkout_cost({
            "unit_price": None, "quantity": 1,
            "shipping_options_selected": [{
                "sale_price": None, "normal_price": None,
                "insurance": {"is_selected": None, "price": None},
            }],
            "purchase_protection": {"is_selected": None},
            "price_components": [],
        })
        self.assertIsNone(result["components"]["product_subtotal"]["amount"])
        self.assertIsNone(result["components"]["shipping_selected"]["amount"])
        self.assertIsNone(result["components"]["purchase_protection"]["amount"])
        self.assertIsNone(result["estimated_total"]["amount"])

    def test_aggregate_discounts_are_observation_only(self):
        result = calculate_checkout_cost({
            "unit_price": 100000, "original_unit_price": 100000, "quantity": 1,
            "shipping_options_selected": [{
                "normal_price": 10000, "sale_price": 10000,
                "insurance": {"is_selected": False},
            }],
            "purchase_protection": {"is_selected": False},
            "price_components": [{"label": "Biaya Layanan", "final_price": 0}],
            "promo_observations": {
                "total_discount_amount": 25000, "total_shipping_discount": 5000
            },
        })
        self.assertEqual(result["components"]["aggregate_voucher_discount"]["amount"], 25000)
        self.assertEqual(result["components"]["aggregate_shipping_discount"]["amount"], 5000)
        self.assertEqual(result["components"]["product_discount_observed"]["amount"], 0)
        self.assertEqual(result["estimated_total"]["amount"], 85000)


    def test_deduplicates_same_gateway_service_fee_and_applies_voucher_once(self):
        result = calculate_checkout_cost({
            "unit_price": 69800, "original_unit_price": 69800, "quantity": 1,
            "shipping_options_selected": [{
                "normal_price": 15500, "sale_price": 0,
                "insurance": {"is_selected": True, "price": 600},
            }],
            "purchase_protection": {"is_selected": True, "protection_price": 4500},
            "price_components": [{"label": "Biaya Layanan", "final_price": 2500}],
            "selected_payment_gateway": {
                "code": "ALFAMART", "fee": 2500,
                "fee_details": [{"title": "Biaya Layanan", "amount": 2500}],
            },
            "promo_observations": {
                "total_discount_amount": 13960, "total_shipping_discount": 15500,
            },
            "observed_grand_total": 63440,
        })
        self.assertEqual(result["components"]["gateway_fee_duplicate_of_service_fee"]["status"], "DETECTED")
        self.assertEqual(result["components"]["voucher_discount_applied"]["amount"], 13960)
        self.assertEqual(result["estimated_total"]["amount"], 63440)
        self.assertEqual(result["components"]["aggregate_shipping_discount"]["amount"], 15500)

    def test_does_not_deduct_voucher_when_item_markdown_is_already_applied(self):
        result = calculate_checkout_cost({
            "unit_price": 90000, "original_unit_price": 100000, "quantity": 1,
            "shipping_options_selected": [{
                "normal_price": 0, "sale_price": 0,
                "insurance": {"is_selected": False},
            }],
            "purchase_protection": {"is_selected": False},
            "price_components": [{"label": "Biaya Layanan", "final_price": 0}],
            "promo_observations": {"total_discount_amount": 5000},
        })
        self.assertEqual(result["components"]["product_subtotal"]["amount"], 90000)
        self.assertEqual(result["components"]["product_discount_observed"]["amount"], 10000)
        self.assertEqual(result["components"]["voucher_discount_applied"]["amount"], 0)
        self.assertEqual(result["estimated_total"]["amount"], 90000)

    def test_empty_gateway_fee_list_is_zero_but_missing_is_unknown(self):
        if __package__:
            from .cart.checkout_page import _extract_checkout_cost_source
        else:
            from cart.checkout_page import _extract_checkout_cost_source
        product = {"product_price": 69800, "product_quantity": 1}
        gateway = {"code": "BCAVA", "preselect": True, "fee_details": []}
        data = {"payment_widget": {"gateway_list": [gateway]}}
        source = _extract_checkout_cost_source(data, product)
        self.assertEqual(source["selected_payment_gateway"]["fee"], 0)
        del gateway["fee_details"]
        source = _extract_checkout_cost_source(data, product)
        self.assertIsNone(source["selected_payment_gateway"]["fee"])

    def test_no_voucher_checkout_90400(self):
        result = calculate_checkout_cost({
            "unit_price": 69800, "original_unit_price": 69800, "quantity": 1,
            "shipping_options_selected": [{
                "normal_price": 15500, "sale_price": 15500,
                "insurance": {"is_selected": True, "price": 600},
            }],
            "purchase_protection": {"is_selected": True, "protection_price": 4500},
            "price_components": [{"label": "Biaya Layanan", "final_price": 0}],
            "selected_payment_gateway": {"code": "BCAVA", "fee": 0, "fee_details": []},
            "promo_observations": {"total_discount_amount": 0, "total_shipping_discount": 0},
            "observed_grand_total": 90400,
        })
        self.assertEqual(result["estimate_status"], "COMPLETE")
        self.assertEqual(result["components"]["voucher_discount_applied"]["amount"], 0)
        self.assertEqual(result["estimated_total"]["amount"], 90400)
        self.assertEqual(result["components"]["observed_grand_total"]["amount"], 90400)

    def test_cost_snapshots_are_append_only_and_readable(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "products.sqlite3"
            checkout = {
                "cart_id": "cart-1",
                "product_id": "987654",
                "checkout_cost_source": {
                    "unit_price": 50000,
                    "original_unit_price": 50000,
                    "quantity": 1,
                    "shipping_options_selected": [{
                        "normal_price": 10000, "sale_price": 10000,
                        "insurance": {"is_selected": False},
                    }],
                    "purchase_protection": {"is_selected": False},
                    "price_components": [{"label": "Biaya Layanan", "final_price": 0}],
                },
            }
            first = save_checkout_cost_snapshot(database, 2, checkout)
            second = save_checkout_cost_snapshot(database, 2, checkout)
            latest = latest_checkout_cost_snapshot(database, 2)
            self.assertNotEqual(first["id"], second["id"])
            self.assertEqual(second["id"], latest["id"])
            self.assertEqual("cart-1", latest["cart_id"])
            self.assertEqual(50000, latest["calculation"]["components"]["product_subtotal"]["amount"])
            with closing(sqlite3.connect(str(database))) as connection:
                count = connection.execute(
                    "SELECT COUNT(*) FROM checkout_cost_snapshots WHERE product_id=2"
                ).fetchone()[0]
            self.assertEqual(2, count)

    def test_boolean_and_invalid_amounts_are_not_numbers(self):
        result = calculate_checkout_cost({
            "unit_price": True, "quantity": True,
            "shipping_options_selected": [],
        })
        self.assertIsNone(result["components"]["product_subtotal"]["amount"])
        self.assertEqual(result["estimate_status"], "PARTIAL")


if __name__ == "__main__":
    unittest.main()
