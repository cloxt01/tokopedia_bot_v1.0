import unittest

from product.metadata import extract_product_metadata


class ProductMetadataTests(unittest.TestCase):
    def test_extracts_product_shop_price_stock_and_variants(self):
        payload = [
            {
                "data": {
                    "pdpGetLayout": {
                        "name": "Mouse Gaming",
                        "basicInfo": {
                            "id": "123",
                            "shopID": "456",
                            "shopName": "Toko Contoh",
                            "category": {"title": "Aksesoris"},
                            "stats": {"rating": 4.9, "countReview": 120},
                            "txStats": {"itemSoldFmt": "1 rb+"},
                        },
                        "components": [
                            {
                                "data": {
                                    "price": {
                                        "value": 150000,
                                        "currency": "IDR",
                                        "priceFmt": "Rp150.000",
                                        "discPercentage": 10,
                                    },
                                    "stock": {
                                        "useStock": True,
                                        "value": 8,
                                        "stockWording": "Tersedia",
                                    },
                                    "variants": [
                                        {
                                            "name": "Warna",
                                            "identifier": "color",
                                            "option": [{"value": "Hitam", "stock": 5}],
                                        }
                                    ],
                                    "children": [
                                        {
                                            "productID": "124",
                                            "productName": "Mouse Gaming Hitam",
                                            "optionName": "Hitam",
                                            "price": 150000,
                                        }
                                    ],
                                }
                            }
                        ],
                    }
                }
            }
        ]

        result = extract_product_metadata(
            payload, "https://www.tokopedia.com/toko/mouse"
        )
        self.assertEqual(result["product_name"], "Mouse Gaming")
        self.assertEqual(result["shop_name"], "Toko Contoh")
        self.assertEqual(result["price"], 150000)
        self.assertEqual(result["availability"], "IN_STOCK")
        self.assertEqual(result["variants"][0]["options"][0]["value"], "Hitam")
        self.assertEqual(result["data_status"], "METADATA_RECEIVED")

    def test_missing_stock_stays_unknown(self):
        result = extract_product_metadata(
            {
                "data": {
                    "pdpGetLayout": {
                        "name": "Produk",
                        "basicInfo": {"id": "1", "shopName": "Toko"},
                        "components": [],
                    }
                }
            }
        )
        self.assertEqual(result["availability"], "UNKNOWN")
        self.assertIsNone(result["price"])


if __name__ == "__main__":
    unittest.main()
