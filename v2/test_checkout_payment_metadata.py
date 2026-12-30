"""Regression tests for checkout-captured address and payment gateway metadata."""
import unittest

from cart.checkout_page import extract_cart_info


class CheckoutPaymentMetadataTests(unittest.TestCase):
    def setUp(self):
        self.payload = [{
            "data": {
                "marketplace_checkout_page": {
                    "status": "OK",
                    "data": {
                        "errors": [],
                        "error_code": 0,
                        "group_address": [{
                            "user_address": {
                                "address_id": 268635881,
                                "address_name": "Rumah",
                                "address": "Jl. Raya Maja",
                                "receiver_name": "Buyer",
                                "phone": "628000000000",
                                "district_id": 1530,
                                "postal_code": "42381",
                                "latitude": "-6.343736",
                                "longitude": "106.399388",
                            },
                            "group_shop": [{
                                "group_shop_v2_saf": [{
                                    "shop": {"shop_id": "2048686"},
                                    "warehouse": {"warehouse_id": "1638953"},
                                    "cart_details": [{
                                        "products": [{
                                            "cart_id": 10987171288,
                                            "product_id": "6724267653",
                                            "product_name": "Sample product",
                                            "product_quantity": 1,
                                            "product_price": 69800,
                                            "product_original_price": 69800,
                                            "purchase_protection_plan_data": {
                                                "is_selected": False,
                                                "protection_price": 0,
                                            },
                                        }]
                                    }],
                                }]
                            }],
                        }],
                        "logistic": [{
                            "unique_id": "2048686-0-1638953-268635881",
                            "shipping_options": [{
                                "tts_id": "6956478737705600769",
                                "is_selected": True,
                                "insurance": {"is_selected": True, "price": 600},
                            }],
                        }],
                        "payment_widget": {
                            "gateway_list": [{
                                "code": "ALFAMART",
                                "name": "Alfamart",
                                "sub_name": "",
                                "is_disabled": False,
                                "preselect": False,
                                "validate_promo_param": '{"scrooge_gateway_code":"ALFAMART"}',
                                "has_payment_plan": False,
                                "payment_instrument_summary": (
                                    '{"pipoData":"DO_NOT_PERSIST_THIS_SECRET"}'
                                ),
                                "fee_details": [{
                                    "code": "",
                                    "title": "Biaya Layanan",
                                    "amount": 2500,
                                    "slashed_amount": 0,
                                    "show_slashed": False,
                                }],
                                "installment_options": [],
                            }]
                        },
                    },
                }
            }
        }]

    def test_extracts_checkout_address_and_gateway_fee_without_secrets(self):
        checkout = extract_cart_info(self.payload, "6724267653")

        self.assertEqual(checkout["cart_id"], "10987171288")
        self.assertEqual(checkout["checkout_address"]["address_id"], "268635881")
        self.assertEqual(checkout["checkout_address"]["address_name"], "Rumah")
        self.assertEqual(checkout["checkout_address"]["district_id"], 1530)
        self.assertEqual(checkout["payment_methods"][0]["code"], "ALFAMART")
        self.assertEqual(checkout["payment_methods"][0]["fee_details"][0]["amount"], 2500)
        self.assertNotIn("phone", checkout["checkout_address"])
        self.assertNotIn("payment_instrument_summary", checkout["payment_methods"][0])
        self.assertNotIn("DO_NOT_PERSIST_THIS_SECRET", repr(checkout))
        self.assertEqual(checkout["checkout_request_context"]["orders"][0]["unique_id"],
                         "2048686-0-1638953-268635881")
        self.assertEqual(
            checkout["checkout_request_context"]["orders"][0]["products"][0]["cart_id"],
            "10987171288",
        )
        self.assertFalse(checkout["checkout_request_context"]["orders"][0]["products"][0]["is_ppp"])
        self.assertEqual(
            checkout["checkout_request_context"]["orders"][0]["shipping"]["tts_id"],
            "6956478737705600769",
        )
        self.assertEqual(checkout["payment_methods"][0]["validate_promo_param"],
                         '{"scrooge_gateway_code":"ALFAMART"}')


if __name__ == "__main__":
    unittest.main()
