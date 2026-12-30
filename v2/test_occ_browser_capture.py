import unittest

from occ.browser_capture import sanitize, _safe_headers, _parse_graphql_request, _hash_address, validate_browser_checkout


class OccCaptureSanitizationTests(unittest.TestCase):
    def test_redacts_auth_payment_and_personal_fields_recursively(self):
        value = {
            "operationName": "checkout",
            "variables": {
                "address_id": "private-address-id",
                "district_id": 1530,
                "payment_instrument_summary": "pipoData=secret",
                "safe_total": 90400,
                "nested": {"customer_email": "person@example.test"},
            },
        }
        cleaned = sanitize(value)
        self.assertEqual("[REDACTED]", cleaned["variables"]["address_id"])
        self.assertEqual("[REDACTED]", cleaned["variables"]["district_id"])
        self.assertEqual("[REDACTED]", cleaned["variables"]["payment_instrument_summary"])
        self.assertEqual(90400, cleaned["variables"]["safe_total"])
        self.assertEqual("[REDACTED]", cleaned["variables"]["nested"]["customer_email"])

    def test_safe_headers_never_persist_auth_values(self):
        headers = {
            "content-type": "application/json",
            "x-device": "default_v3",
            "cookie": "session=secret",
            "x-auth-signature": "signature-secret",
            "x-auth-timestamp": "123456",
        }
        safe = _safe_headers(headers)
        self.assertEqual("application/json", safe["content-type"])
        self.assertNotIn("cookie", safe)
        self.assertNotIn("x-auth-signature", safe)
        self.assertTrue(safe["sensitive_header_presence"]["cookie"])
        self.assertTrue(safe["sensitive_header_presence"]["x-auth-signature"])

    def test_live_checkout_must_match_authorized_execution(self):
        payload = [{
            "data": {
                "marketplace_checkout_page": {
                    "status": "OK",
                    "data": {
                        "group_address": [{
                            "user_address": {"address_id": "address-1"},
                            "group_shop": [{
                                "group_shop_v2_saf": [{
                                    "shop": {"shop_id": "2048686"},
                                    "cart_details": [{
                                        "products": [{
                                            "cart_id": "10987171288",
                                            "product_id": "6724267653",
                                            "product_quantity": 1,
                                        }]
                                    }],
                                }]
                            }],
                        }],
                        "logistic": [{
                            "shipping_options": [{
                                "tts_id": "6956478737705600769",
                                "is_selected": True,
                            }]
                        }],
                        "payment_widget": {
                            "gateway_list": [{"code": "BCAVA", "preselect": True}]
                        },
                        "price_summary": {"grand_total": {"price": 90400}},
                    },
                }
            }
        }]
        expected = {
            "execution_id": "exec-1", "product_id": "6724267653",
            "variant_product_id": None, "cart_id": "10987171288",
            "quantity": 1, "address_id_hash": _hash_address("address-1"),
            "shipping_id": "6956478737705600769", "gateway_code": "BCAVA",
            "total": 90400,
        }
        result = validate_browser_checkout(payload, expected)
        self.assertEqual("PASS", result["status"])
        self.assertTrue(all(result["checks"].values()))

        expected["total"] = 90500
        blocked = validate_browser_checkout(payload, expected)
        self.assertEqual("BLOCKED", blocked["status"])
        self.assertFalse(blocked["checks"]["grand_total"])

    def test_only_target_operations_are_selected(self):
        class Request:
            post_data_json = [{"operationName": "checkout", "variables": {}, "query": "mutation"}]
        self.assertEqual("checkout", _parse_graphql_request(Request())["operationName"])

        class OtherRequest:
            post_data_json = [{"operationName": "Account", "variables": {}}]
        self.assertIsNone(_parse_graphql_request(OtherRequest()))


if __name__ == "__main__":
    unittest.main()
