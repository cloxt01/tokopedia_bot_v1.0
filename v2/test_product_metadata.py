import unittest

from product.metadata import extract_product_metadata


class ProductMetadataTests(unittest.TestCase):
    def test_extracts_actual_name_from_product_component(self):
        payload = [{"data": {"pdpGetLayout": {
            "name": "Default Layout",
            "basicInfo": {
                "id": "123", "shopID": "456", "shopName": "Toko Contoh",
                "category": {"title": "Aksesoris"},
                "stats": {"rating": 4.9, "countReview": 120},
                "txStats": {"itemSoldFmt": "1 rb+"}
            },
            "components": [{"name": "ProductHighlight", "type": "PRODUCT_HIGHLIGHT",
                "data": {"name": "Mouse Gaming",
                    "price": {"value": 150000, "currency": "IDR", "priceFmt": "Rp150.000", "discPercentage": 10},
                    "stock": {"useStock": True, "value": 8, "stockWording": "Tersedia"},
                    "variants": [{"name": "Warna", "identifier": "color",
                        "option": [{"value": "Hitam", "stock": 5}]}],
                    "children": [{"productID": "124", "productName": "Mouse Gaming Hitam",
                        "optionName": "Hitam", "price": 150000}]}}]
        }}}]
        result = extract_product_metadata(payload, "https://www.tokopedia.com/toko/mouse")
        self.assertEqual(result["product_name"], "Mouse Gaming")
        self.assertEqual(result["shop_name"], "Toko Contoh")
        self.assertEqual(result["price"], 150000)
        self.assertEqual(result["availability"], "IN_STOCK")
        self.assertEqual(result["variants"][0]["options"][0]["value"], "Hitam")
        self.assertEqual(result["data_status"], "METADATA_RECEIVED")

    def test_extracts_metadata_from_component_data_list(self):
        payload = {"data": {"pdpGetLayout": {
            "basicInfo": {"id": "1", "shopID": "2", "shopName": "Toko"},
            "components": [{"name": "product_content", "type": "product_content",
                "data": [{"__typename": "pdpDataProductContent",
                    "name": "Mousepad Rexus KVlar T4",
                    "price": {"value": 125000, "currency": "IDR", "priceFmt": "Rp125.000"},
                    "stock": {"useStock": True, "value": 7, "stockWording": "Tersedia"},
                    "variant": {"isVariant": False, "parentID": "1"}}]}]
        }}}
        result = extract_product_metadata(payload)
        self.assertEqual(result["product_name"], "Mousepad Rexus KVlar T4")
        self.assertEqual(result["price"], 125000)
        self.assertEqual(result["price_formatted"], "Rp125.000")
        self.assertEqual(result["stock"], 7)
        self.assertEqual(result["availability"], "IN_STOCK")
        self.assertEqual(result["data_status"], "METADATA_RECEIVED")

    def test_currency_fallback_and_non_variant_product(self):
        payload = {"data": {"pdpGetLayout": {
            "basicInfo": {"id": "1", "shopID": "2", "shopName": "Toko"},
            "components": [{"name": "product_content", "type": "product_content",
                "data": [{"__typename": "pdpDataProductContent",
                    "name": "Mousepad",
                    "price": {"value": 22000, "currency": "UNKNOWN", "priceFmt": "Rp22.000"},
                    "stock": {"useStock": False, "value": "16", "stockWording": ""},
                    "variant": {"isVariant": False}}]}]
        }}}
        result = extract_product_metadata(payload)
        self.assertEqual(result["currency"], "IDR")
        self.assertEqual(result["variant_status"], "NOT_APPLICABLE")
        self.assertEqual(result["stock"], "16")
        # useStock=False means the displayed stock value is not authoritative for buyability.
        self.assertEqual(result["availability"], "UNKNOWN")

    def test_default_layout_without_product_content_is_not_complete(self):
        result = extract_product_metadata({"data": {"pdpGetLayout": {
            "name": "Default Layout",
            "basicInfo": {"id": "1", "shopName": "Toko"},
            "components": []
        }}})
        self.assertIsNone(result["product_name"])
        self.assertEqual(result["data_status"], "IDENTITY_ONLY")
        self.assertEqual(result["availability"], "UNKNOWN")
        self.assertEqual(result["variant_status"], "UNKNOWN")

    def test_missing_price_is_partial_not_received(self):
        result = extract_product_metadata({"data": {"pdpGetLayout": {
            "name": "Default Layout",
            "basicInfo": {"id": "1", "shopName": "Toko"},
            "components": [{"data": {"name": "Produk"}}]
        }}})
        self.assertEqual(result["product_name"], "Produk")
        self.assertEqual(result["data_status"], "METADATA_PARTIAL")
        self.assertIsNone(result["price"])


if __name__ == "__main__":
    unittest.main()
