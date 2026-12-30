import unittest
from datetime import datetime, timezone, timedelta

from product.priority import score_product, rank_products


class ProductPriorityTests(unittest.TestCase):
    def test_complete_recent_pdp_scores_higher_than_manual_record(self):
        now = datetime(2026, 12, 30, tzinfo=timezone.utc)
        complete = {
            "id": 1, "product_name": "PDP", "source": "TOKOPEDIA_PDP_READ_ONLY",
            "marketplace_product_id": "123", "shop_name": "SHOP",
            "category": "Accessories", "currency": "IDR", "rating": 5,
            "review_count": 500, "sold_label": "5rb+", "verified_at": now.isoformat(),
        }
        manual = {"id": 2, "product_name": "Manual", "source": "MANUAL"}
        self.assertGreater(score_product(complete, now)["score"],
                           score_product(manual, now)["score"])

    def test_missing_signals_are_not_invented(self):
        result = score_product({"id": 3, "product_name": "Unknown", "source": "MANUAL"})
        self.assertEqual(result["score"], 0.0)
        self.assertEqual(result["signals_used"], [])

    def test_sold_label_suffix_is_parsed(self):
        now = datetime(2026, 12, 30, tzinfo=timezone.utc)
        product = {"id": 1, "sold_label": "1,2 rb", "verified_at": now.isoformat()}
        result = score_product(product, now)
        self.assertIn("sold", result["signals_used"])
        self.assertIn("1200 sold", result["reasons"][0])

    def test_old_snapshot_loses_freshness_score(self):
        now = datetime(2026, 12, 30, tzinfo=timezone.utc)
        fresh = {"id": 1, "verified_at": now.isoformat()}
        stale = {"id": 2, "verified_at": (now - timedelta(days=30)).isoformat()}
        self.assertGreater(score_product(fresh, now)["score"],
                           score_product(stale, now)["score"])

    def test_rank_is_descending_and_limit_applies(self):
        products = [
            {"id": 1, "source": "MANUAL"},
            {"id": 2, "source": "TOKOPEDIA_PDP_READ_ONLY", "rating": 5,
             "review_count": 500, "sold_label": "5rb+", "verified_at": "2026-12-30T00:00:00+00:00",
             "marketplace_product_id": "2", "shop_name": "S", "category": "C", "currency": "IDR"},
        ]
        result = rank_products(products, limit=1, now=datetime(2026, 12, 30, tzinfo=timezone.utc))
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["product_id"], 2)


if __name__ == "__main__":
    unittest.main()
