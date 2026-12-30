import tempfile
import unittest
from pathlib import Path

from product.catalog import (
    save_product, list_products, get_product, update_product, remove_product,
)


class ProductCatalogTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "products.sqlite3"
        self.saved = save_product(
            self.db,
            "https://www.tokopedia.com/toko/produk?aff=tracking",
            "Produk Uji", 22000, variants=["Hitam", "Biru"],
        )

    def tearDown(self):
        self.tmp.cleanup()

    def test_list_and_get_product(self):
        products = list_products(self.db)
        self.assertEqual(len(products), 1)
        self.assertEqual(products[0]["id"], self.saved["product_id"])
        self.assertEqual(products[0]["variants"], ["Hitam", "Biru"])
        self.assertEqual(get_product(self.db, self.saved["product_id"])["price"], 22000)

    def test_update_product_fields(self):
        updated = update_product(
            self.db, self.saved["product_id"],
            name="Produk Uji Updated", price=25000,
            variants=["Merah", "Merah"], availability="in_stock",
        )
        self.assertEqual(updated["product_name"], "Produk Uji Updated")
        self.assertEqual(updated["price"], 25000)
        self.assertEqual(updated["variants"], ["Merah"])
        self.assertEqual(updated["availability"], "in_stock")

    def test_update_can_clear_variants(self):
        updated = update_product(
            self.db, self.saved["product_id"], clear_variants=True
        )
        self.assertEqual(updated["variants"], [])

    def test_update_url_canonicalizes_tracking_parameters(self):
        updated = update_product(
            self.db, self.saved["product_id"],
            url="https://www.tokopedia.com/toko/produk?source=share",
        )
        self.assertEqual(
            updated["product_url"],
            "https://www.tokopedia.com/toko/produk",
        )

    def test_update_missing_product_raises(self):
        with self.assertRaises(KeyError):
            update_product(self.db, 999, name="Tidak ada")

    def test_remove_product(self):
        self.assertTrue(remove_product(self.db, self.saved["product_id"]))
        self.assertFalse(remove_product(self.db, self.saved["product_id"]))
        self.assertEqual(list_products(self.db), [])

    def test_list_missing_database_is_empty(self):
        missing = Path(self.tmp.name) / "missing.sqlite3"
        self.assertEqual(list_products(missing), [])


if __name__ == "__main__":
    unittest.main()
