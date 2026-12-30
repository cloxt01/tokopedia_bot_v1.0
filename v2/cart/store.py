"""SQLite persistence for explicit add-to-cart results."""
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path


def save_cart(database_path, product_id, account_id, cart):
    path = Path(database_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc).isoformat()
    with closing(sqlite3.connect(str(path))) as connection:
        with connection:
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
                    created_at TEXT NOT NULL
                )
            """)
            connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_cart_records_product_time
                ON cart_records(product_id, created_at DESC, id DESC)
            """)
            connection.execute("""
                INSERT INTO cart_records (
                    product_id, account_id, cart_id, marketplace_product_id,
                    quantity, shop_id, warehouse_id, notes, typename, status,
                    response_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'ACTIVE', ?, ?)
            """, (
                int(product_id), str(account_id) if account_id else None,
                str(cart["cart_id"]), str(cart["product_id"]), int(cart["quantity"]),
                str(cart["shop_id"]), str(cart["warehouse_id"]),
                str(cart.get("notes") or ""), str(cart.get("__typename") or ""),
                json.dumps(cart, ensure_ascii=False, separators=(",", ":")), now
            ))
            row = connection.execute("SELECT last_insert_rowid()").fetchone()
    return {"id": row[0], "cart_id": str(cart["cart_id"]), "created_at": now}


def latest_cart(database_path, product_id):
    path = Path(database_path)
    if not path.exists():
        return None
    with closing(sqlite3.connect(str(path))) as connection:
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
                created_at TEXT NOT NULL
            )
        """)
        connection.commit()
        connection.row_factory = sqlite3.Row
        row = connection.execute("""
            SELECT * FROM cart_records
            WHERE product_id=? AND status='ACTIVE'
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
        return payload
    return None
