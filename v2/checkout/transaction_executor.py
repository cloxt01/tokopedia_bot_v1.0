"""Transaction execution ledger and single-use authorization state machine.

This module deliberately does not call Tokopedia or perform payment. The
marketplace submission adapter must be connected only after its fresh,
browser-observed contract is verified. A submission attempt is marked UNKNOWN
before the external action so a timeout can never trigger an automatic retry.
"""
import hashlib
import json
import sqlite3
import uuid
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path


class ExecutionError(Exception):
    """Raised when an execution state transition is invalid."""


def _now():
    return datetime.now(timezone.utc).isoformat()


def _positive_int(value, field):
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError("{} must be a positive integer.".format(field))
    return value


def _canonical_hash(value):
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def build_execution_identity(summary):
    """Build a stable idempotency identity from transaction-defining fields."""
    if not isinstance(summary, dict):
        raise ValueError("Transaction summary must be an object.")
    required = (
        "product_id", "cart_id", "quantity", "gateway_code",
        "address_id", "shipping_id", "total",
    )
    missing = [key for key in required if summary.get(key) in (None, "")]
    if missing:
        raise ValueError("Missing transaction fields: " + ", ".join(missing))
    quantity = _positive_int(summary["quantity"], "quantity")
    total = _positive_int(summary["total"], "total")
    identity = {
        "product_id": str(summary["product_id"]),
        "variant_product_id": str(summary.get("variant_product_id") or ""),
        "cart_id": str(summary["cart_id"]),
        "quantity": quantity,
        "gateway_code": str(summary["gateway_code"]).strip().upper(),
        "address_id": str(summary["address_id"]),
        "shipping_id": str(summary["shipping_id"]),
        "total": total,
        "currency": str(summary.get("currency") or "IDR").upper(),
    }
    if not identity["gateway_code"]:
        raise ValueError("gateway_code is required.")
    return identity, _canonical_hash(identity)


class TransactionExecutor:
    """Persistent local ledger; no network or payment side effects."""

    def __init__(self, database_path):
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self):
        connection = sqlite3.connect(str(self.database_path), timeout=15)
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize(self):
        with closing(self._connect()) as connection:
            with connection:
                connection.execute("""
                    CREATE TABLE IF NOT EXISTS transaction_executions (
                        execution_id TEXT PRIMARY KEY,
                        idempotency_key TEXT NOT NULL UNIQUE,
                        request_fingerprint TEXT NOT NULL,
                        status TEXT NOT NULL,
                        product_id TEXT NOT NULL,
                        variant_product_id TEXT,
                        cart_id TEXT NOT NULL,
                        quantity INTEGER NOT NULL,
                        gateway_code TEXT NOT NULL,
                        address_id_hash TEXT NOT NULL,
                        shipping_id TEXT NOT NULL,
                        total INTEGER NOT NULL,
                        currency TEXT NOT NULL,
                        authorization_phrase_hash TEXT,
                        authorized_at TEXT,
                        submission_started_at TEXT,
                        marketplace_transaction_id TEXT,
                        order_id TEXT,
                        payment_status TEXT NOT NULL DEFAULT 'NOT_STARTED',
                        last_error_code TEXT,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    )
                """)
                connection.execute("""
                    CREATE INDEX IF NOT EXISTS idx_transaction_executions_status
                    ON transaction_executions(status, updated_at DESC)
                """)

    @staticmethod
    def _row(row):
        return dict(row) if row is not None else None

    def prepare(self, summary):
        identity, fingerprint = build_execution_identity(summary)
        execution_id = str(uuid.uuid4())
        now = _now()
        address_hash = _canonical_hash({"address_id": identity["address_id"]})
        with closing(self._connect()) as connection:
            with connection:
                existing = connection.execute(
                    "SELECT * FROM transaction_executions WHERE idempotency_key=?",
                    (fingerprint,),
                ).fetchone()
                if existing is None:
                    active = connection.execute("""
                        SELECT execution_id, status FROM transaction_executions
                        WHERE cart_id=? AND status IN (
                            'PREPARED','AUTHORIZED','SUBMISSION_UNKNOWN','ORDER_CONFIRMED'
                        )
                        ORDER BY created_at DESC LIMIT 1
                    """, (identity["cart_id"],)).fetchone()
                    if active is not None:
                        raise ExecutionError(
                            "Cart already has an active execution {} ({}). Reconcile or close it before preparing changed checkout data."
                            .format(active["execution_id"], active["status"])
                        )
                connection.execute("""
                    INSERT OR IGNORE INTO transaction_executions (
                        execution_id, idempotency_key, request_fingerprint, status,
                        product_id, variant_product_id, cart_id, quantity,
                        gateway_code, address_id_hash, shipping_id, total, currency,
                        created_at, updated_at
                    ) VALUES (?, ?, ?, 'PREPARED', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    execution_id, fingerprint, fingerprint, identity["product_id"],
                    identity["variant_product_id"] or None, identity["cart_id"],
                    identity["quantity"], identity["gateway_code"], address_hash,
                    identity["shipping_id"], identity["total"], identity["currency"],
                    now, now,
                ))
                row = connection.execute(
                    "SELECT * FROM transaction_executions WHERE idempotency_key=?",
                    (fingerprint,),
                ).fetchone()
        record = self._row(row)
        record["created"] = record["execution_id"] == execution_id
        record["confirmation_phrase"] = "ORDER {} TOTAL {}".format(
            record["execution_id"], record["total"]
        )
        return record

    def authorize(self, execution_id, confirmation_phrase):
        with closing(self._connect()) as connection:
            with connection:
                row = connection.execute(
                    "SELECT * FROM transaction_executions WHERE execution_id=?",
                    (str(execution_id),),
                ).fetchone()
                if row is None:
                    raise ExecutionError("Execution record not found.")
                if row["status"] != "PREPARED":
                    raise ExecutionError("Only a PREPARED execution can be authorized.")
                expected = "ORDER {} TOTAL {}".format(row["execution_id"], row["total"])
                if not isinstance(confirmation_phrase, str) or confirmation_phrase != expected:
                    raise ExecutionError("Transaction-specific authorization phrase does not match.")
                now = _now()
                cursor = connection.execute("""
                    UPDATE transaction_executions
                    SET status='AUTHORIZED', authorization_phrase_hash=?,
                        authorized_at=?, updated_at=?
                    WHERE execution_id=? AND status='PREPARED'
                """, (_canonical_hash(confirmation_phrase), now, now, str(execution_id)))
                if cursor.rowcount != 1:
                    raise ExecutionError("Execution authorization was already consumed.")
                updated = connection.execute(
                    "SELECT * FROM transaction_executions WHERE execution_id=?",
                    (str(execution_id),),
                ).fetchone()
        return self._row(updated)

    def mark_submission_started(self, execution_id):
        """Set UNKNOWN before external I/O; never re-open this attempt for retry."""
        with closing(self._connect()) as connection:
            with connection:
                cursor = connection.execute("""
                    UPDATE transaction_executions
                    SET status='SUBMISSION_UNKNOWN', submission_started_at=?,
                        updated_at=?
                    WHERE execution_id=? AND status='AUTHORIZED'
                """, (_now(), _now(), str(execution_id)))
                if cursor.rowcount != 1:
                    raise ExecutionError("Submission requires a single AUTHORIZED execution.")
                row = connection.execute(
                    "SELECT * FROM transaction_executions WHERE execution_id=?",
                    (str(execution_id),),
                ).fetchone()
        return self._row(row)

    def mark_order_verified(self, execution_id, order_id, transaction_id=None):
        if not str(order_id or "").strip():
            raise ValueError("A marketplace-verified order_id is required.")
        if transaction_id not in (None, "") and str(order_id).strip() == str(transaction_id).strip():
            raise ValueError("Checkout/payment transaction_id cannot be used as order_id.")
        with closing(self._connect()) as connection:
            with connection:
                cursor = connection.execute("""
                    UPDATE transaction_executions
                    SET status='ORDER_CONFIRMED', order_id=?,
                        marketplace_transaction_id=?, payment_status='MANUAL_PAYMENT_REQUIRED',
                        updated_at=?
                    WHERE execution_id=? AND status='SUBMISSION_UNKNOWN'
                """, (str(order_id), str(transaction_id) if transaction_id else None,
                      _now(), str(execution_id)))
                if cursor.rowcount != 1:
                    raise ExecutionError("Order verification requires SUBMISSION_UNKNOWN state.")
                row = connection.execute(
                    "SELECT * FROM transaction_executions WHERE execution_id=?",
                    (str(execution_id),),
                ).fetchone()
        return self._row(row)

    def mark_definitive_rejection(self, execution_id, error_code):
        """Close only on an explicit, definitive marketplace rejection."""
        if not str(error_code or "").strip():
            raise ValueError("A definitive marketplace error code is required.")
        with closing(self._connect()) as connection:
            with connection:
                cursor = connection.execute("""
                    UPDATE transaction_executions
                    SET status='FAILED', last_error_code=?, updated_at=?
                    WHERE execution_id=? AND status IN ('AUTHORIZED','SUBMISSION_UNKNOWN')
                """, (str(error_code)[:100], _now(), str(execution_id)))
                if cursor.rowcount != 1:
                    raise ExecutionError("Execution cannot be marked failed from its current state.")
                row = connection.execute(
                    "SELECT * FROM transaction_executions WHERE execution_id=?",
                    (str(execution_id),),
                ).fetchone()
        return self._row(row)

    def get(self, execution_id):
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT * FROM transaction_executions WHERE execution_id=?",
                (str(execution_id),),
            ).fetchone()
        return self._row(row)

    def get_by_idempotency_key(self, key):
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT * FROM transaction_executions WHERE idempotency_key=?",
                (str(key),),
            ).fetchone()
        return self._row(row)
