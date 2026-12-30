"""Read-only checkout-page lookup used to verify an Add to Cart mutation."""
import json
import urllib.error
import urllib.request
from datetime import datetime

from session.marketplace_probe import _NoRedirect, _cookie_header

API_URL = "https://gql.tokopedia.com/graphql/marketplace_checkout_page"

CHECKOUT_QUERY = """query marketplace_checkout_page($param: CheckoutPageParam) {
  marketplace_checkout_page(param: $param) {
    status
    data {
      errors
      error_code
      group_address {
        errors
        group_shop {
          group_shop_v2_saf {
            shop { shop_id: shop_id_str_auto_ }
            cart_details {
              products {
                cart_id
                product_id_int: product_id
                product_id: product_id_str_auto_
                product_name
                product_quantity
                warehouse_id_int: warehouse_id
                warehouse_id: warehouse_id_str_auto_
                variant_description_detail {
                  variant_name
                  variant_description
                }
              }
            }
            warehouse {
              warehouse_id_int: warehouse_id
              warehouse_id: warehouse_id_str_auto_
            }
          }
        }
      }
    }
  }
}"""


class CheckoutPageError(Exception):
    pass


def _first_payload(payload):
    if isinstance(payload, list):
        return payload[0] if payload else {}
    return payload if isinstance(payload, dict) else {}


def _as_text(value):
    return str(value) if value not in (None, "") else ""


def extract_cart_info(payload, expected_product_id):
    """Extract one matching cart row from a checkout-page GraphQL response."""
    first = _first_payload(payload)
    if first.get("errors"):
        # Surface only safe GraphQL diagnostics; never echo request headers,
        # cookies, address variables, or the raw response body.
        errors = first.get("errors") or []
        summaries = []
        for item in errors[:3]:
            if not isinstance(item, dict):
                continue
            message = str(item.get("message") or "GraphQL error").replace("\\n", " ").strip()
            extensions = item.get("extensions") if isinstance(item.get("extensions"), dict) else {}
            code = extensions.get("code") or extensions.get("error_code")
            summary = message[:140]
            if code not in (None, ""):
                summary += " [code={}]".format(str(code)[:40])
            summaries.append(summary)
        detail = "; ".join(summaries) if summaries else "GraphQL error tanpa detail aman."
        raise CheckoutPageError("GraphQL checkout page: " + detail)
    root = ((first.get("data") or {}).get("marketplace_checkout_page") or {})
    data = root.get("data") or {}
    if root.get("status") != "OK":
        raise CheckoutPageError("Status checkout page bukan OK.")
    if data.get("error_code") not in (None, 0, "0") or data.get("errors"):
        raise CheckoutPageError("Checkout page melaporkan error pada data cart.")

    expected = _as_text(expected_product_id)
    for address_group in data.get("group_address") or []:
        if not isinstance(address_group, dict):
            continue
        for shop_group in address_group.get("group_shop") or []:
            if not isinstance(shop_group, dict):
                continue
            for safe_group in shop_group.get("group_shop_v2_saf") or []:
                if not isinstance(safe_group, dict):
                    continue
                shop = safe_group.get("shop") or {}
                warehouse = safe_group.get("warehouse") or {}
                for detail in safe_group.get("cart_details") or []:
                    if not isinstance(detail, dict):
                        continue
                    for item in detail.get("products") or []:
                        if not isinstance(item, dict):
                            continue
                        product_id = _as_text(item.get("product_id") or item.get("product_id_int"))
                        if product_id != expected:
                            continue
                        variant = item.get("variant_description_detail") or {}
                        warehouse_id = _as_text(
                            item.get("warehouse_id") or item.get("warehouse_id_int")
                            or warehouse.get("warehouse_id") or warehouse.get("warehouse_id_int")
                        )
                        record = {
                            "cart_id": _as_text(item.get("cart_id")),
                            "product_id": product_id,
                            "product_name": item.get("product_name") or "",
                            "quantity": item.get("product_quantity"),
                            "shop_id": _as_text(shop.get("shop_id") or shop.get("shop_id_int")),
                            "warehouse_id": warehouse_id,
                            "variant_description": variant.get("variant_description") or "",
                            "variant_name": variant.get("variant_name") or [],
                            "source": "marketplace_checkout_page",
                        }
                        required_fields = ("cart_id", "product_id", "quantity", "shop_id", "warehouse_id")
                        if all(record.get(key) not in (None, "") for key in required_fields):
                            return record
    raise CheckoutPageError(
        "Produk {} tidak ditemukan dengan identitas cart lengkap pada checkout page.".format(expected)
    )


def fetch_cart_info(cookie_file, address, expected_product_id, timeout=20):
    """Fetch checkout page and return only the cart row matching expected_product_id."""
    try:
        cookie, _ = _cookie_header(cookie_file)
    except (OSError, UnicodeError, ValueError):
        raise CheckoutPageError("Cookie file tidak dapat dibaca atau tidak valid.") from None

    required = ("address_id", "district_id", "postal_code", "latitude", "longitude")
    missing = [key for key in required if address.get(key) in (None, "")]
    if missing:
        raise CheckoutPageError("AddressProfile tidak lengkap: " + ", ".join(missing))

    variables = {
        "param": {
            "chosen_address": {
                "mode": 1,
                "address_id": str(address["address_id"]),
                "district_id": int(address["district_id"]),
                "postal_code": str(address["postal_code"]),
                "geolocation": "{},{}".format(address["latitude"], address["longitude"]),
                "tokonow": {
                    "shop_id": "", "warehouse_id": "", "warehouses": [],
                    "service_type": ""
                }
            },
            "last_action": ""
        }
    }
    body = json.dumps([{
        "operationName": "marketplace_checkout_page",
        "variables": variables,
        "query": CHECKOUT_QUERY
    }]).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "Accept": "*/*",
        "Origin": "https://www.tokopedia.com",
        "Referer": "https://www.tokopedia.com/cart/checkout",
        "User-Agent": "Mozilla/5.0",
        "X-Source": "tokopedia-lite",
        "X-Device": "default_v3",
        "X-Tkpd-Lite-Service": "backfunnel",
        "X-Price-Center": "true",
        "X-Version": "9bbfdde",
        "X-Date": datetime.now().astimezone().strftime("%a, %d %b %Y %H:%M:%S %z"),
    }
    request = urllib.request.Request(API_URL, data=body, headers=headers, method="POST")
    request.add_header("Cookie", cookie)
    opener = urllib.request.build_opener(_NoRedirect())
    try:
        with opener.open(request, timeout=timeout) as response:
            raw = response.read(4 * 1024 * 1024)
            status_code = response.status
    except urllib.error.HTTPError as exc:
        raise CheckoutPageError("Checkout page ditolak marketplace (HTTP {}).".format(exc.code)) from None
    except (urllib.error.URLError, TimeoutError, OSError):
        raise CheckoutPageError("Gagal membaca checkout page: koneksi gagal atau timeout.") from None
    if status_code != 200:
        raise CheckoutPageError("Checkout page mengembalikan HTTP {}.".format(status_code))
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeError):
        raise CheckoutPageError("Response checkout page bukan JSON yang valid.") from None

    return extract_cart_info(payload, expected_product_id)
