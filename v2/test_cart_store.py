"""Offline tests for checkout verification and cart persistence."""
import tempfile
import unittest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from cart.checkout_page import CheckoutPageError, extract_cart_info
from cart.store import latest_cart, save_cart


def checkout_payload(product_id="987654"):
    return [{
        "data": {
            "marketplace_checkout_page": {
                "status": "OK",
                "data": {
                    "errors": [],
                    "error_code": 0,
                    "group_address": [{
                        "errors": [],
                        "group_shop": [{
                            "group_shop_v2_saf": [{
                                "shop": {"shop_id": "12345"},
                                "warehouse": {"warehouse_id": "67890"},
                                "cart_details": [{
                                    "products": [{
                                        "cart_id": "cart-123",
                                        "product_id_int": int(product_id),
                                        "product_id": product_id,
                                        "product_name": "Test Product",
                                        "product_quantity": 2,
                                        "warehouse_id_int": 67890,
                                        "warehouse_id": "67890",
                                        "variant_description_detail": {
                                            "variant_name": ["Blue"],
                                            "variant_description": "Blue",
                                        },
                                    }]
                                }],
                            }]
                        }],
                    }],
                },
            }
        }
    }]


class CartStoreTests(unittest.TestCase):
    def test_latest_cart_is_none_before_first_add(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "products.sqlite3"
            self.assertIsNone(latest_cart(database, 2))

    def test_save_requires_checkout_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "products.sqlite3"
            mutation_cart = {
                "cart_id": "cart-123", "product_id": "987654", "quantity": 2,
                "shop_id": "12345", "warehouse_id": "67890",
            }
            with self.assertRaises(ValueError):
                save_cart(database, 2, "account-1", mutation_cart)
            self.assertIsNone(latest_cart(database, 2))

    def test_verified_cart_is_persisted_and_read_back(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "products.sqlite3"
            verified = extract_cart_info(checkout_payload(), "987654")
            mutation_cart = {
                "cart_id": verified["cart_id"],
                "product_id": verified["product_id"],
                "quantity": verified["quantity"],
                "shop_id": verified["shop_id"],
                "warehouse_id": verified["warehouse_id"],
            }
            saved = save_cart(database, 2, "account-1", mutation_cart, checkout_data=verified)
            loaded = latest_cart(database, 2)
            self.assertEqual(saved["id"], loaded["_record_id"])
            self.assertEqual("cart-123", loaded["cart_id"])
            self.assertEqual("987654", loaded["product_id"])
            self.assertEqual(2, loaded["quantity"])
            self.assertEqual("12345", loaded["shop_id"])
            self.assertEqual("67890", loaded["warehouse_id"])
            self.assertEqual("VERIFIED", loaded["_verification_status"])
            self.assertEqual("Blue", loaded["variant_description"])

    def test_checkout_parser_matches_requested_product_only(self):
        with self.assertRaises(CheckoutPageError):
            extract_cart_info(checkout_payload(), "111111")

    def test_checkout_parser_rejects_non_ok_status(self):
        payload = checkout_payload()
        payload[0]["data"]["marketplace_checkout_page"]["status"] = "FAILED"
        with self.assertRaises(CheckoutPageError):
            extract_cart_info(payload, "987654")

    def test_cart_history_is_scoped_to_local_product_id(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "products.sqlite3"
            verified = extract_cart_info(checkout_payload(), "987654")
            save_cart(database, 2, None, verified, checkout_data=verified)
            self.assertIsNone(latest_cart(database, 3))


if __name__ == "__main__":
    unittest.main()
