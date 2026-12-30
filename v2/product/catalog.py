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
