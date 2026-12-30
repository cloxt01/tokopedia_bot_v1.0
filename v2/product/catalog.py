"""Local SQLite catalog for manual entries and read-only Tokopedia PDP snapshots."""
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlunparse

from product.url_parser import parse_product_url



PDP_COLUMNS = {
    "marketplace_product_id": "TEXT",
    "shop_name": "TEXT",
    "category": "TEXT",
    "currency": "TEXT",
    "stock_value": "TEXT",
    "rating": "REAL",
    "review_count": "INTEGER",
    "sold_label": "TEXT",
    "data_status": "TEXT",
    "verified_at": "TEXT",
    "pdp_snapshot_json": "TEXT",
}


def _ensure_schema(connection):
    connection.execute("""
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_url TEXT NOT NULL UNIQUE,
            shop_slug TEXT NOT NULL,
            product_slug TEXT NOT NULL,
            product_name TEXT NOT NULL,
            price INTEGER NOT NULL,
            variants_json TEXT NOT NULL,
            availability TEXT NOT NULL,
            source TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    """)
    existing = {row[1] for row in connection.execute("PRAGMA table_info(products)").fetchall()}
    for column, definition in PDP_COLUMNS.items():
        if column not in existing:
            connection.execute("ALTER TABLE products ADD COLUMN {} {}".format(column, definition))
    connection.execute("""
        CREATE TABLE IF NOT EXISTS product_snapshots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id INTEGER NOT NULL,
            captured_at TEXT NOT NULL,
            price INTEGER,
            currency TEXT,
            rating REAL,
            review_count INTEGER,
            sold_label TEXT,
            availability TEXT,
            stock_value TEXT,
            source TEXT NOT NULL,
            metadata_json TEXT,
            UNIQUE(product_id, captured_at),
            FOREIGN KEY(product_id) REFERENCES products(id) ON DELETE CASCADE
        )
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_product_snapshots_product_time
        ON product_snapshots(product_id, captured_at DESC)
    """)


def apply_product_snapshot(database_path, product_id, metadata):
    """Persist a read-only PDP snapshot without inventing missing values."""
    current = get_product(database_path, product_id)
    if current is None:
        raise KeyError("Produk dengan ID {} tidak ditemukan.".format(product_id))
    if not isinstance(metadata, dict) or not metadata.get("product_id"):
        raise ValueError("Metadata PDP tidak memiliki product_id.")
    price = metadata.get("price")
    if isinstance(price, bool) or not isinstance(price, (int, float)) or price <= 0:
        price = current["price"]
    else:
        price = int(price)
    name = metadata.get("product_name") or current["product_name"]
    availability = {
        "IN_STOCK": "in_stock",
        "OUT_OF_STOCK": "out_of_stock",
    }.get(metadata.get("availability"), "unknown")
    snapshot = json.dumps(metadata, ensure_ascii=False, separators=(",", ":"))
    now = datetime.now(timezone.utc).isoformat()
    captured_at = metadata.get("verified_at") or now
    with closing(sqlite3.connect(str(database_path))) as connection:
        with connection:
            _ensure_schema(connection)
            # Preserve the previously displayed PDP state before replacing it.
            if current.get("source") == "TOKOPEDIA_PDP_READ_ONLY" and current.get("verified_at"):
                connection.execute("""
                    INSERT OR IGNORE INTO product_snapshots (
                        product_id, captured_at, price, currency, rating,
                        review_count, sold_label, availability, stock_value,
                        source, metadata_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    product_id, current["verified_at"], current["price"],
                    current.get("currency"), current.get("rating"),
                    current.get("review_count"), current.get("sold_label"),
                    current.get("availability"), current.get("stock_value"),
                    current.get("source"), current.get("pdp_snapshot_json")
                ))
            connection.execute("""
                INSERT OR IGNORE INTO product_snapshots (
                    product_id, captured_at, price, currency, rating,
                    review_count, sold_label, availability, stock_value,
                    source, metadata_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                product_id, captured_at, price, metadata.get("currency"),
                metadata.get("rating"), metadata.get("review_count"),
                metadata.get("sold_label"), availability,
                None if metadata.get("stock") is None else str(metadata.get("stock")),
                "TOKOPEDIA_PDP_READ_ONLY", snapshot
            ))
            connection.execute("""
                UPDATE products SET
                    product_name=?, price=?, availability=?,
                    source='TOKOPEDIA_PDP_READ_ONLY', marketplace_product_id=?,
                    shop_name=?, category=?, currency=?, stock_value=?, rating=?,
                    review_count=?, sold_label=?, data_status=?, verified_at=?,
                    pdp_snapshot_json=?, updated_at=?
                WHERE id=?
            """, (
                name, price, availability, str(metadata.get("product_id")),
                metadata.get("shop_name"), metadata.get("category"),
                metadata.get("currency"),
                None if metadata.get("stock") is None else str(metadata.get("stock")),
                metadata.get("rating"), metadata.get("review_count"),
                metadata.get("sold_label"), metadata.get("data_status"),
                metadata.get("verified_at"), snapshot, now, product_id
            ))
    return get_product(database_path, product_id)


def save_product(database_path, url, name, price, variants=None, availability="unknown"):
    parsed = parse_product_url(url)
    if not parsed["valid"]:
        raise ValueError("URL Tokopedia tidak valid.")
    clean_name = (name or "").strip()
    if not clean_name:
        raise ValueError("Nama produk wajib diisi.")
    if isinstance(price, bool) or not isinstance(price, int) or price <= 0:
        raise ValueError("Harga harus berupa bilangan bulat positif.")
    allowed = {"unknown", "in_stock", "out_of_stock"}
    if availability not in allowed:
        raise ValueError("Availability harus unknown, in_stock, atau out_of_stock.")
    clean_variants = []
    for variant in variants or []:
        value = str(variant).strip()
        if value and value not in clean_variants:
            clean_variants.append(value)

    # Drop affiliate/tracking query strings so the same product has one catalog key.
    canonical_url = urlunparse((
        "https", "www.tokopedia.com",
        "/{}/{}".format(parsed["shop_slug"], parsed["product_slug"]),
        "", "", ""
    ))

    path = Path(database_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(str(path))) as connection:
        with connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS products (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    product_url TEXT NOT NULL UNIQUE,
                    shop_slug TEXT NOT NULL,
                    product_slug TEXT NOT NULL,
                    product_name TEXT NOT NULL,
                    price INTEGER NOT NULL,
                    variants_json TEXT NOT NULL,
                    availability TEXT NOT NULL,
                    source TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)
            _ensure_schema(connection)
            now = datetime.now(timezone.utc).isoformat()
            connection.execute("""
                INSERT INTO products (
                    product_url, shop_slug, product_slug, product_name, price,
                    variants_json, availability, source, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'MANUAL', ?, ?)
                ON CONFLICT(product_url) DO UPDATE SET
                    shop_slug=excluded.shop_slug,
                    product_slug=excluded.product_slug,
                    product_name=excluded.product_name,
                    price=excluded.price,
                    variants_json=excluded.variants_json,
                    availability=excluded.availability,
                    source='MANUAL',
                    marketplace_product_id=NULL, shop_name=NULL, category=NULL,
                    currency=NULL, stock_value=NULL, rating=NULL, review_count=NULL,
                    sold_label=NULL, data_status='MANUALLY_RECORDED',
                    verified_at=NULL, pdp_snapshot_json=NULL,
                    updated_at=excluded.updated_at
            """, (
                canonical_url, parsed["shop_slug"], parsed["product_slug"], clean_name,
                price, json.dumps(clean_variants, ensure_ascii=False), availability,
                now, now
            ))
            row = connection.execute(
                "SELECT id FROM products WHERE product_url = ?", (canonical_url,)
            ).fetchone()
    return {
        "status": "SAVED",
        "product_id": row[0],
        "shop_slug": parsed["shop_slug"],
        "product_slug": parsed["product_slug"],
        "product_name": clean_name,
        "price": price,
        "variants": clean_variants,
        "availability": availability,
        "source": "MANUAL",
        "data_status": "MANUALLY_RECORDED"
    }


def _canonical_product_url(url):
    parsed = parse_product_url(url)
    if not parsed["valid"]:
        raise ValueError("URL Tokopedia tidak valid.")
    return urlunparse((
        "https", "www.tokopedia.com",
        "/{}/{}".format(parsed["shop_slug"], parsed["product_slug"]),
        "", "", ""
    )), parsed


def _decode_product(row):
    if row is None:
        return None
    item = dict(row)
    item["variants"] = json.loads(item.pop("variants_json"))
    return item


def list_products(database_path):
    path = Path(database_path)
    if not path.exists():
        return []
    with closing(sqlite3.connect(str(path))) as connection:
        _ensure_schema(connection)
        connection.row_factory = sqlite3.Row
        rows = connection.execute(
            "SELECT * FROM products ORDER BY id ASC"
        ).fetchall()
    return [_decode_product(row) for row in rows]


def get_product(database_path, product_id):
    path = Path(database_path)
    if not path.exists():
        return None
    with closing(sqlite3.connect(str(path))) as connection:
        _ensure_schema(connection)
        connection.row_factory = sqlite3.Row
        row = connection.execute(
            "SELECT * FROM products WHERE id = ?", (product_id,)
        ).fetchone()
    return _decode_product(row)


def get_product_history(database_path, product_id, limit=50):
    """Return newest-first read-only PDP snapshots for one catalog product."""
    path = Path(database_path)
    if not path.exists():
        return []
    with closing(sqlite3.connect(str(path))) as connection:
        _ensure_schema(connection)
        connection.row_factory = sqlite3.Row
        rows = connection.execute("""
            SELECT * FROM product_snapshots
            WHERE product_id=?
            ORDER BY captured_at DESC, id DESC
            LIMIT ?
        """, (product_id, max(0, int(limit)))).fetchall()
    return [dict(row) for row in rows]


def update_product(database_path, product_id, url=None, name=None, price=None,
                   variants=None, clear_variants=False, availability=None):
    current = get_product(database_path, product_id)
    if current is None:
        raise KeyError("Produk dengan ID {} tidak ditemukan.".format(product_id))

    product_url = current["product_url"]
    shop_slug = current["shop_slug"]
    product_slug = current["product_slug"]
    if url is not None:
        product_url, parsed = _canonical_product_url(url)
        shop_slug, product_slug = parsed["shop_slug"], parsed["product_slug"]

    clean_name = current["product_name"] if name is None else name.strip()
    if not clean_name:
        raise ValueError("Nama produk wajib diisi.")

    clean_price = current["price"] if price is None else price
    if isinstance(clean_price, bool) or not isinstance(clean_price, int) or clean_price <= 0:
        raise ValueError("Harga harus berupa bilangan bulat positif.")

    allowed = {"unknown", "in_stock", "out_of_stock"}
    clean_availability = current["availability"] if availability is None else availability
    if clean_availability not in allowed:
        raise ValueError("Availability harus unknown, in_stock, atau out_of_stock.")

    clean_variants = [] if clear_variants else list(current["variants"])
    if variants is not None:
        clean_variants = []
        for variant in variants:
            value = str(variant).strip()
            if value and value not in clean_variants:
                clean_variants.append(value)

    now = datetime.now(timezone.utc).isoformat()
    try:
        with closing(sqlite3.connect(str(database_path))) as connection:
            with connection:
                _ensure_schema(connection)
                connection.execute("""
                    UPDATE products SET
                        product_url=?, shop_slug=?, product_slug=?, product_name=?,
                        price=?, variants_json=?, availability=?, source='MANUAL',
                        marketplace_product_id=NULL, shop_name=NULL, category=NULL,
                        currency=NULL, stock_value=NULL, rating=NULL, review_count=NULL,
                        sold_label=NULL, data_status='MANUALLY_RECORDED',
                        verified_at=NULL, pdp_snapshot_json=NULL, updated_at=?
                    WHERE id=?
                """, (
                    product_url, shop_slug, product_slug, clean_name, clean_price,
                    json.dumps(clean_variants, ensure_ascii=False),
                    clean_availability, now, product_id
                ))
    except sqlite3.IntegrityError as exc:
        raise ValueError("URL produk tersebut sudah terdaftar di katalog.") from exc

    return get_product(database_path, product_id)


def remove_product(database_path, product_id):
    path = Path(database_path)
    if not path.exists():
        return False
    with closing(sqlite3.connect(str(path))) as connection:
        with connection:
            connection.execute(
                "DELETE FROM product_snapshots WHERE product_id = ?", (product_id,)
            )
            cursor = connection.execute(
                "DELETE FROM products WHERE id = ?", (product_id,)
            )
    return cursor.rowcount > 0
