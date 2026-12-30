"""Tests for local cart persistence without contacting the marketplace."""
import tempfile
import unittest
from pathlib import Path

from cart.store import latest_cart, save_cart


class CartStoreTests(unittest.TestCase):
    def test_latest_cart_is_none_before_first_add(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "products.sqlite3"
            self.assertIsNone(latest_cart(database, 2))

    def test_successful_cart_is_persisted_and_read_back(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "products.sqlite3"
            cart = {
                "cart_id": "cart-123",
                "product_id": "987654",
                "quantity": 2,
                "shop_id": "12345",
                "warehouse_id": "67890",
                "notes": "",
                "__typename": "Cart",
            }
            saved = save_cart(database, 2, "account-1", cart)
            loaded = latest_cart(database, 2)
            self.assertEqual(saved["id"], loaded["_record_id"])
            self.assertEqual("cart-123", loaded["cart_id"])
            self.assertEqual("987654", loaded["product_id"])
            self.assertEqual(2, loaded["quantity"])
            self.assertEqual("12345", loaded["shop_id"])
            self.assertEqual("67890", loaded["warehouse_id"])

    def test_cart_history_is_scoped_to_local_product_id(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "products.sqlite3"
            cart = {
                "cart_id": "cart-123", "product_id": "987654", "quantity": 1,
                "shop_id": "12345", "warehouse_id": "67890",
            }
            save_cart(database, 2, None, cart)
            self.assertIsNone(latest_cart(database, 3))


if __name__ == "__main__":
    unittest.main()
