"""Offline checkout preparation checks; no cart mutation or purchase action."""
import json
from pathlib import Path

if __package__ and __package__.startswith("v2."):
    from ..product.stock_checker import evaluate_stock
else:
    from product.stock_checker import evaluate_stock


def load_json_profile(path):
    """Load a local JSON object without echoing its contents in errors or reports."""
    if not path:
        return None, "NOT_CONFIGURED"
    try:
        value = json.loads(Path(path).expanduser().read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None, "FILE_NOT_FOUND"
    except (OSError, UnicodeError):
        return None, "FILE_UNREADABLE"
    except ValueError:
        return None, "INVALID_JSON"
    if not isinstance(value, dict):
        return None, "INVALID_SHAPE"
    return value, "LOADED"


def validate_cart(cart, product):
    if not isinstance(cart, dict):
        return {"status": "UNKNOWN", "reason": "Cart profile is not available."}
    required = ("cart_id", "product_id", "quantity", "shop_id", "warehouse_id")
    missing = [key for key in required if cart.get(key) in (None, "")]
    if missing:
        return {"status": "NOT_READY", "reason": "Missing required cart fields: " + ", ".join(missing)}
    quantity = cart.get("quantity")
    if isinstance(quantity, bool):
        return {"status": "NOT_READY", "reason": "Cart quantity must be a positive integer."}
    try:
        quantity = int(quantity)
    except (TypeError, ValueError):
        return {"status": "NOT_READY", "reason": "Cart quantity must be a positive integer."}
    if quantity <= 0 or str(quantity) != str(cart.get("quantity")).strip():
        return {"status": "NOT_READY", "reason": "Cart quantity must be a positive integer."}
    expected = str(product.get("marketplace_product_id") or "")
    actual = str(cart.get("product_id"))
    metadata = product.get("pdp_snapshot_json")
    try:
        metadata = json.loads(metadata) if isinstance(metadata, str) else metadata
    except (TypeError, ValueError):
        metadata = {}
    allowed_ids = {expected} if expected else set()
    if isinstance(metadata, dict):
        children = metadata.get("variant_children")
        if isinstance(children, list):
            allowed_ids.update(str(child.get("product_id")) for child in children
                               if isinstance(child, dict) and child.get("product_id") not in (None, ""))
    if not allowed_ids:
        return {"status": "UNKNOWN", "reason": "Catalog has no verified marketplace product identity."}
    if actual not in allowed_ids:
        return {"status": "NOT_READY", "reason": "Cart product ID does not match the catalog product or its verified child variants."}
    return {"status": "READY", "reason": "Cart identifiers and quantity are structurally valid."}


def validate_address(address):
    if not isinstance(address, dict):
        return {"status": "UNKNOWN", "reason": "Address profile is not available."}
    # Marketplace checkout snapshots may not expose city_id or coordinates.
    # Match the final-review contract: selected address identity + district + postal code.
    required = ("address_id", "district_id", "postal_code")
    missing = [key for key in required if address.get(key) in (None, "")]
    if missing:
        return {"status": "NOT_READY", "reason": "Missing required address fields: " + ", ".join(missing)}
    latitude, longitude = address.get("latitude"), address.get("longitude")
    if (latitude in (None, "")) != (longitude in (None, "")):
        return {"status": "NOT_READY", "reason": "Address coordinates must include both latitude and longitude."}
    if latitude not in (None, ""):
        try:
            latitude, longitude = float(latitude), float(longitude)
        except (TypeError, ValueError):
            return {"status": "NOT_READY", "reason": "Address coordinates are invalid."}
        if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
            return {"status": "NOT_READY", "reason": "Address coordinates are outside valid ranges."}
    return {"status": "READY", "reason": "Selected checkout address has the required identity, district, and postal code."}


def build_readiness(product, latest_snapshot, cookie_report, account_report, cart, address):
    """Build a conservative readiness report from already-observed local data."""
    checks = {}
    if not isinstance(product, dict):
        return {"status": "NOT_READY", "checks": {"product": {"status": "NOT_READY",
                "reason": "Catalog product was not found."}}}
    marketplace_id = str(product.get("marketplace_product_id") or "")
    checks["product_identity"] = {
        "status": "READY" if marketplace_id else "UNKNOWN",
        "reason": "Marketplace product ID is recorded." if marketplace_id else
                  "No verified marketplace product ID in catalog."
    }
    price = latest_snapshot.get("price") if isinstance(latest_snapshot, dict) else None
    checks["price_observation"] = {
        "status": "READY" if isinstance(price, (int, float)) and not isinstance(price, bool) and price > 0 else "UNKNOWN",
        "reason": "Latest PDP snapshot contains a numeric price." if isinstance(price, (int, float)) and not isinstance(price, bool) and price > 0 else
                  "No usable price in latest PDP snapshot."
    }
    stock = evaluate_stock(None, latest_snapshot) if isinstance(latest_snapshot, dict) else {"status": "DATA_UNAVAILABLE"}
    checks["stock_observation"] = {
        "status": "READY" if stock.get("status") != "DATA_UNAVAILABLE" else "UNKNOWN",
        "reason": "PDP returned a stock observation." if stock.get("status") != "DATA_UNAVAILABLE" else
                  "Latest PDP snapshot has no usable stock observation."
    }
    checks["cookie_file"] = {
        "status": "READY" if cookie_report.get("status") == "READY" else "NOT_READY",
        "reason": "Local cookie file is readable." if cookie_report.get("status") == "READY" else
                  "Local cookie file is missing or invalid."
    }
    checks["account_authentication"] = {
        "status": "READY" if account_report.get("authentication") == "VALID" else "NOT_READY",
        "reason": "Account endpoint confirmed an authenticated session." if account_report.get("authentication") == "VALID" else
                  "Account authentication was not confirmed."
    }
    checks["cart"] = validate_cart(cart, product)
    checks["address"] = validate_address(address)
    blocking = [name for name, item in checks.items() if item["status"] != "READY"]
    return {"status": "READY" if not blocking else "NOT_READY",
            "checks": checks, "blocking_checks": blocking,
            "note": "Readiness is a point-in-time preparation report, not a guarantee of stock or checkout success."}
