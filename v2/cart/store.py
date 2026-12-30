"""SQLite persistence for checkout-page-verified cart records."""
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path


def _ensure_schema(connection):
    connection.execute("""
        CREATE TABLE IF NOT EXISTS cart_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id INTEGER NOT NULL,
            account_id TEXT,
            cart_id TEXT NOT NULL,
            marketplace_product_id TEXT NOT NULL,
            quantity INTEGER NOT NULL,
            shop_id TEXT NOT NULL,
            warehouse_id TEXT NOT NULL,
            notes TEXT,
            typename TEXT,
            status TEXT NOT NULL,
            response_json TEXT NOT NULL,
            verification_status TEXT NOT NULL DEFAULT 'UNVERIFIED',
            checkout_response_json TEXT,
            verified_at TEXT,
            created_at TEXT NOT NULL
        )
    """)
    columns = {row[1] for row in connection.execute("PRAGMA table_info(cart_records)")}
    for name, definition in {
        "verification_status": "TEXT NOT NULL DEFAULT 'UNVERIFIED'",
        "checkout_response_json": "TEXT",
        "verified_at": "TEXT",
    }.items():
        if name not in columns:
            connection.execute("ALTER TABLE cart_records ADD COLUMN {} {}".format(name, definition))
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_cart_records_product_time
        ON cart_records(product_id, created_at DESC, id DESC)
    """)


def save_cart(database_path, product_id, account_id, cart, checkout_data=None):
    """Persist only a cart that was found and matched on checkout page."""
    if not isinstance(checkout_data, dict):
        raise ValueError("Checkout-page verification data is required before saving cart.")
    required = ("cart_id", "product_id", "quantity", "shop_id", "warehouse_id")
    missing = [key for key in required if checkout_data.get(key) in (None, "")]
    if missing:
        raise ValueError("Checkout verification is incomplete: " + ", ".join(missing))
    for key in ("cart_id", "product_id"):
        if str(checkout_data[key]) != str(cart.get(key)):
            raise ValueError("Mutation and checkout {} do not match.".format(key))

    path = Path(database_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc).isoformat()
    verified_json = json.dumps(checkout_data, ensure_ascii=False, separators=(",", ":"))
    with closing(sqlite3.connect(str(path))) as connection:
        with connection:
            _ensure_schema(connection)
            connection.execute("""
                INSERT INTO cart_records (
                    product_id, account_id, cart_id, marketplace_product_id,
                    quantity, shop_id, warehouse_id, notes, typename, status,
                    response_json, verification_status, checkout_response_json,
                    verified_at, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'ACTIVE', ?, 'VERIFIED', ?, ?, ?)
            """, (
                int(product_id), str(account_id) if account_id else None,
                str(checkout_data["cart_id"]), str(checkout_data["product_id"]),
                int(checkout_data["quantity"]), str(checkout_data["shop_id"]),
                str(checkout_data["warehouse_id"]), str(cart.get("notes") or ""),
                str(cart.get("__typename") or ""), verified_json, verified_json, now, now
            ))
            row = connection.execute("SELECT last_insert_rowid()").fetchone()
    return {"id": row[0], "cart_id": str(checkout_data["cart_id"]),
            "created_at": now, "verified_at": now, "verification_status": "VERIFIED"}


def latest_cart(database_path, product_id):
    path = Path(database_path)
    if not path.exists():
        return None
    with closing(sqlite3.connect(str(path))) as connection:
        _ensure_schema(connection)
        connection.commit()
        connection.row_factory = sqlite3.Row
        row = connection.execute("""
            SELECT * FROM cart_records
            WHERE product_id=? AND status='ACTIVE' AND verification_status='VERIFIED'
            ORDER BY created_at DESC, id DESC LIMIT 1
        """, (int(product_id),)).fetchone()
    if row is None:
        return None
    item = dict(row)
    try:
        payload = json.loads(item.pop("response_json"))
    except (TypeError, ValueError):
        payload = None
    if isinstance(payload, dict):
        payload["_record_id"] = item["id"]
        payload["_created_at"] = item["created_at"]
        payload["_verified_at"] = item["verified_at"]
        payload["_verification_status"] = item["verification_status"]
        return payload
    return None


def update_cart_checkout_snapshot(database_path, product_id, checkout_data):
    """Refresh local checkout metadata for an already verified cart row."""
    if not isinstance(checkout_data, dict):
        raise ValueError("Checkout data is required.")
    required = ("cart_id", "product_id", "quantity", "shop_id", "warehouse_id")
    if any(checkout_data.get(key) in (None, "") for key in required):
        raise ValueError("Checkout identity is incomplete.")
    path = Path(database_path)
    if not path.exists():
        return False
    now = datetime.now(timezone.utc).isoformat()
    snapshot = json.dumps(checkout_data, ensure_ascii=False, separators=(",", ":"))
    with closing(sqlite3.connect(str(path))) as connection:
        with connection:
            _ensure_schema(connection)
            cursor = connection.execute("""
                UPDATE cart_records
                SET response_json=?, checkout_response_json=?, verified_at=?
                WHERE product_id=? AND cart_id=? AND status='ACTIVE'
                  AND verification_status='VERIFIED'
            """, (
                snapshot, snapshot, now, int(product_id), str(checkout_data["cart_id"])
            ))
    return cursor.rowcount > 0



def save_checkout_cost_snapshot(database_path, product_id, checkout_data):
    """Append a sanitized cost-audit snapshot; never mutates cart_records."""
    try:
        from ..checkout.cost_audit import calculate_checkout_cost
    except ImportError:
        # Script/discovery mode: v2 is the import root.
        from checkout.cost_audit import calculate_checkout_cost

    if not isinstance(checkout_data, dict):
        raise ValueError("Checkout data is required for cost audit.")
    source = checkout_data.get("checkout_cost_source")
    if not isinstance(source, dict):
        raise ValueError("Checkout cost observations are unavailable.")
    calculation = calculate_checkout_cost(source)
    path = Path(database_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc).isoformat()
    source_json = json.dumps(source, ensure_ascii=False, separators=(",", ":"))
    calculation_json = json.dumps(calculation, ensure_ascii=False, separators=(",", ":"))
    with closing(sqlite3.connect(str(path))) as connection:
        with connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS checkout_cost_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    product_id INTEGER NOT NULL,
                    cart_id TEXT,
                    marketplace_product_id TEXT,
                    source_json TEXT NOT NULL,
                    calculation_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
            """)
            connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_checkout_cost_product_time
                ON checkout_cost_snapshots(product_id, created_at DESC, id DESC)
            """)
            cursor = connection.execute("""
                INSERT INTO checkout_cost_snapshots (
                    product_id, cart_id, marketplace_product_id,
                    source_json, calculation_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?)
            """, (
                int(product_id),
                str(checkout_data.get("cart_id") or ""),
                str(checkout_data.get("product_id") or ""),
                source_json, calculation_json, now
            ))
            snapshot_id = cursor.lastrowid
    return {"id": snapshot_id, "created_at": now, "calculation": calculation}


def latest_checkout_cost_snapshot(database_path, product_id):
    """Read the newest append-only checkout cost snapshot for one catalog product."""
    path = Path(database_path)
    if not path.exists():
        return None
    with closing(sqlite3.connect(str(path))) as connection:
        connection.row_factory = sqlite3.Row
        row = connection.execute("""
            SELECT * FROM checkout_cost_snapshots
            WHERE product_id=?
            ORDER BY created_at DESC, id DESC LIMIT 1
        """, (int(product_id),)).fetchone()
    if row is None:
        return None
    result = dict(row)
    for key in ("source_json", "calculation_json"):
        try:
            result[key[:-5] if key.endswith("_json") else key] = json.loads(result.pop(key))
        except (TypeError, ValueError):
            result[key] = None
    return result
