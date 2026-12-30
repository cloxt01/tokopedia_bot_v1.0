import tempfile
import unittest
from pathlib import Path

from checkout.transaction_executor import (
    ExecutionError, TransactionExecutor, build_execution_identity,
)


class TransactionExecutorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.ledger = TransactionExecutor(Path(self.temp.name) / "ledger.sqlite3")
        self.summary = {
            "product_id": "6724267653", "variant_product_id": "6724267655",
            "cart_id": "10987171288", "quantity": 1, "gateway_code": "BCAVA",
            "address_id": "address-1", "shipping_id": "ship-1",
            "total": 90400, "currency": "IDR",
        }

    def tearDown(self):
        self.temp.cleanup()

    def test_prepare_is_idempotent_for_same_transaction(self):
        first = self.ledger.prepare(self.summary)
        second = self.ledger.prepare(self.summary)
        self.assertEqual(first["execution_id"], second["execution_id"])
        self.assertTrue(first["created"])
        self.assertFalse(second["created"])
        self.assertEqual("PREPARED", second["status"])

    def test_changed_checkout_for_same_active_cart_is_blocked(self):
        first = self.ledger.prepare(self.summary)
        changed = dict(self.summary, total=90500)
        with self.assertRaises(ExecutionError):
            self.ledger.prepare(changed)
        self.assertEqual("PREPARED", self.ledger.get(first["execution_id"])["status"])

    def test_identity_changes_when_total_or_shipping_changes(self):
        _, first = build_execution_identity(self.summary)
        changed = dict(self.summary, total=90500)
        _, second = build_execution_identity(changed)
        self.assertNotEqual(first, second)
        changed = dict(self.summary, shipping_id="ship-2")
        _, third = build_execution_identity(changed)
        self.assertNotEqual(first, third)

    def test_requires_transaction_specific_authorization(self):
        record = self.ledger.prepare(self.summary)
        with self.assertRaises(ExecutionError):
            self.ledger.authorize(record["execution_id"], "yes")
        authorized = self.ledger.authorize(
            record["execution_id"], record["confirmation_phrase"]
        )
        self.assertEqual("AUTHORIZED", authorized["status"])

    def test_authorization_is_single_use(self):
        record = self.ledger.prepare(self.summary)
        self.ledger.authorize(record["execution_id"], record["confirmation_phrase"])
        with self.assertRaises(ExecutionError):
            self.ledger.authorize(record["execution_id"], record["confirmation_phrase"])

    def test_unknown_submission_cannot_be_retried(self):
        record = self.ledger.prepare(self.summary)
        self.ledger.authorize(record["execution_id"], record["confirmation_phrase"])
        unknown = self.ledger.mark_submission_started(record["execution_id"])
        self.assertEqual("SUBMISSION_UNKNOWN", unknown["status"])
        with self.assertRaises(ExecutionError):
            self.ledger.mark_submission_started(record["execution_id"])
        with self.assertRaises(ExecutionError):
            self.ledger.authorize(record["execution_id"], record["confirmation_phrase"])

    def test_manual_payment_state_only_after_verified_order(self):
        record = self.ledger.prepare(self.summary)
        self.ledger.authorize(record["execution_id"], record["confirmation_phrase"])
        self.ledger.mark_submission_started(record["execution_id"])
        verified = self.ledger.mark_order_verified(
            record["execution_id"], "ORDER-123", "TX-456"
        )
        self.assertEqual("ORDER_CONFIRMED", verified["status"])
        self.assertEqual("MANUAL_PAYMENT_REQUIRED", verified["payment_status"])

    def test_payment_transaction_id_cannot_be_used_as_order_id(self):
        record = self.ledger.prepare(self.summary)
        self.ledger.authorize(record["execution_id"], record["confirmation_phrase"])
        self.ledger.mark_submission_started(record["execution_id"])
        with self.assertRaises(ValueError):
            self.ledger.mark_order_verified(
                record["execution_id"], "TX-456", "TX-456"
            )

    def test_cannot_mark_order_confirmed_without_verified_submission(self):
        record = self.ledger.prepare(self.summary)
        with self.assertRaises(ExecutionError):
            self.ledger.mark_order_verified(record["execution_id"], "ORDER-123")

    def test_address_is_not_persisted_in_plaintext(self):
        record = self.ledger.prepare(self.summary)
        loaded = self.ledger.get(record["execution_id"])
        self.assertNotIn("address-1", repr(loaded))
        self.assertNotIn("phone", repr(loaded))

    def test_rejects_incomplete_or_invalid_summary(self):
        with self.assertRaises(ValueError):
            self.ledger.prepare({"product_id": "1"})
        with self.assertRaises(ValueError):
            self.ledger.prepare(dict(self.summary, quantity=True))


if __name__ == "__main__":
    unittest.main()
