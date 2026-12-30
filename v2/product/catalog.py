"""Local-only product catalog. Product facts are entered and verified manually."""
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlunparse

from product.url_parser import parse_product_url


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
        connection.row_factory = sqlite3.Row
        row = connection.execute(
            "SELECT * FROM products WHERE id = ?", (product_id,)
        ).fetchone()
    return _decode_product(row)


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
                connection.execute("""
                    UPDATE products SET
                        product_url=?, shop_slug=?, product_slug=?, product_name=?,
                        price=?, variants_json=?, availability=?, source='MANUAL',
                        updated_at=?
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
            cursor = connection.execute(
                "DELETE FROM products WHERE id = ?", (product_id,)
            )
    return cursor.rowcount > 0
