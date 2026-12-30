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


    def test_apply_pdp_snapshot_updates_catalog_and_preserves_unknown_stock(self):
        from product.catalog import apply_product_snapshot

        metadata = {
            "product_id": "3700400211",
            "product_name": "REXUS KVLAR T4 Gaming Mousepad",
            "shop_name": "GGSTORESBY",
            "category": "Mouse Pad Gaming",
            "price": 22000,
            "currency": "IDR",
            "price_formatted": "Rp22.000",
            "stock": "16",
            "availability": "UNKNOWN",
            "rating": 5,
            "review_count": 53,
            "sold_label": "148",
            "data_status": "METADATA_RECEIVED",
            "verified_at": "2026-12-30T15:42:12+00:00",
            "variants": [],
        }
        updated = apply_product_snapshot(self.db, self.saved["product_id"], metadata)
        self.assertEqual(updated["product_name"], metadata["product_name"])
        self.assertEqual(updated["price"], 22000)
        self.assertEqual(updated["currency"], "IDR")
        self.assertEqual(updated["stock_value"], "16")
        self.assertEqual(updated["availability"], "unknown")
        self.assertEqual(updated["source"], "TOKOPEDIA_PDP_READ_ONLY")
        self.assertEqual(updated["marketplace_product_id"], "3700400211")
        self.assertEqual(updated["data_status"], "METADATA_RECEIVED")
        self.assertIn('"product_id":"3700400211"', updated["pdp_snapshot_json"])

    def test_partial_pdp_snapshot_does_not_overwrite_price(self):
        from product.catalog import apply_product_snapshot

        metadata = {
            "product_id": "12345",
            "product_name": "Produk Uji",
            "price": None,
            "availability": "UNKNOWN",
            "data_status": "METADATA_PARTIAL",
        }
        updated = apply_product_snapshot(self.db, self.saved["product_id"], metadata)
        self.assertEqual(updated["price"], 22000)
        self.assertEqual(updated["availability"], "unknown")
        self.assertEqual(updated["data_status"], "METADATA_PARTIAL")

    def test_snapshot_requires_marketplace_product_id(self):
        from product.catalog import apply_product_snapshot

        with self.assertRaises(ValueError):
            apply_product_snapshot(self.db, self.saved["product_id"], {"price": 1})


    def test_pdp_checks_append_history_and_preserve_previous_price(self):
        from product.catalog import apply_product_snapshot, get_product_history

        product_id = self.saved["product_id"]
        first = {
            "product_id": "3700400211", "product_name": "Produk Uji",
            "price": 22000, "currency": "IDR", "rating": 5,
            "review_count": 53, "sold_label": "148",
            "availability": "UNKNOWN", "data_status": "METADATA_RECEIVED",
            "verified_at": "2026-12-30T10:00:00+00:00",
        }
        second = dict(first, price=25000, review_count=54,
                      verified_at="2026-12-30T11:00:00+00:00")
        apply_product_snapshot(self.db, product_id, first)
        apply_product_snapshot(self.db, product_id, second)

        history = get_product_history(self.db, product_id)
        self.assertEqual(len(history), 2)
        self.assertEqual(history[0]["price"], 25000)
        self.assertEqual(history[1]["price"], 22000)
        self.assertEqual(history[0]["review_count"], 54)
        self.assertEqual(history[1]["review_count"], 53)

    def test_manual_update_clears_previous_pdp_snapshot(self):
        from product.catalog import apply_product_snapshot

        apply_product_snapshot(self.db, self.saved["product_id"], {
            "product_id": "3700400211",
            "product_name": "PDP Name",
            "price": 22000,
            "currency": "IDR",
            "availability": "UNKNOWN",
            "data_status": "METADATA_RECEIVED",
        })
        updated = update_product(
            self.db, self.saved["product_id"], name="Manual Override"
        )
        self.assertEqual(updated["source"], "MANUAL")
        self.assertIsNone(updated["marketplace_product_id"])
        self.assertIsNone(updated["pdp_snapshot_json"])
        self.assertEqual(updated["data_status"], "MANUALLY_RECORDED")


if __name__ == "__main__":
    unittest.main()
