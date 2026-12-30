"""Parse product URL structure without requesting marketplace pages."""
from urllib.parse import urlparse, unquote

ALLOWED_HOST = "tokopedia.com"

def parse_product_url(value):
    try:
        parsed = urlparse(value.strip())
        host = (parsed.hostname or "").lower()
        parts = [unquote(part) for part in parsed.path.split("/") if part]
        valid_host = host == ALLOWED_HOST or host.endswith("." + ALLOWED_HOST)
        valid = parsed.scheme in ("http", "https") and valid_host and len(parts) >= 2
        if not valid:
            return {"valid": False, "host": host or "UNKNOWN", "shop_slug": None,
                    "product_slug": None, "product_id": None, "data_status": "NOT_FETCHED",
                    "note": "Masukkan URL Tokopedia berbentuk /nama-toko/nama-produk."}
        return {"valid": True, "host": host, "shop_slug": parts[0],
                "product_slug": parts[-1], "product_id": None,
                "data_status": "URL_PARSED_ONLY",
                "note": "Nama, harga, varian, dan stok belum diambil atau diverifikasi."}
    except (AttributeError, ValueError):
        return {"valid": False, "host": "UNKNOWN", "shop_slug": None,
                "product_slug": None, "product_id": None, "data_status": "NOT_FETCHED",
                "note": "URL tidak valid."}
