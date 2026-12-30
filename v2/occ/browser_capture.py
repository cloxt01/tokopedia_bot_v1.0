"""Capture OCC checkout traffic from a user-operated, persistent Playwright session.

The browser is the session holder: cookies and authentication headers are never
exported or written to capture files. The user performs the checkout-page action
manually; this command observes current and legacy OCC operations and then stops.
"""
import argparse
import hashlib
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit


GRAPHQL_HOST = "gql.tokopedia.com"
CAPTURE_OPERATIONS = {"marketplace_checkout_page", "update_cart_v2", "checkout", "update_cart_occ_multi", "one_click_checkout"}
SENSITIVE_KEY = re.compile(
    r"(cookie|authorization|x-auth|token|signature|pipo|payment_instrument|"
    r"phone|receiver|recipient|geolocation|latitude|longitude|address_name|address_id|"
    r"district_id|city_id|province_id|customer_id|postal_code|"
    r"address_line|postal_code|email|msisdn|customer_name|customer_email|"
    r"payment_parameter|payment_metadata|payload|form_json|form|device_id)",
    re.IGNORECASE,
)
SAFE_HEADER_NAMES = {
    "accept", "content-type", "x-device", "x-source", "x-version",
    "x-price-center", "x-tkpd-lite-service", "x-tkpd-akamai",
}
AUTH_HEADER_NAMES = {
    "cookie", "authorization", "x-auth-hash", "x-auth-signature",
    "x-auth-timestamp", "bd-device-id",
}


def sanitize(value, key=""):
    """Recursively redact secrets and direct personal contact/location fields."""
    if SENSITIVE_KEY.search(str(key)):
        return "[REDACTED]"
    if isinstance(value, dict):
        return {str(k): sanitize(v, str(k)) for k, v in value.items()}
    if isinstance(value, list):
        return [sanitize(item, key) for item in value]
    if isinstance(value, str):
        # Payment query strings can contain gateway signatures and identifiers.
        if key.lower() in ("query_string", "payment_instrument_summary"):
            return "[REDACTED]"
        return value[:20000]
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    return str(value)[:2000]


def _parse_graphql_request(request):
    try:
        body = request.post_data_json
    except Exception:
        return None
    if isinstance(body, list):
        candidates = body
    elif isinstance(body, dict):
        candidates = [body]
    else:
        return None
    for item in candidates:
        if isinstance(item, dict) and item.get("operationName") in CAPTURE_OPERATIONS:
            return item
    return None


def _safe_headers(headers):
    lower = {str(k).lower(): str(v) for k, v in (headers or {}).items()}
    safe = {k: lower[k] for k in SAFE_HEADER_NAMES if k in lower}
    safe["observed_header_names"] = sorted(lower)
    safe["sensitive_header_presence"] = {
        name: name in lower for name in sorted(AUTH_HEADER_NAMES)
    }
    return safe


def _hash_address(address_id):
    encoded = json.dumps(
        {"address_id": str(address_id)}, sort_keys=True,
        separators=(",", ":"), ensure_ascii=True
    )
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _amount(value):
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return int(value) if value >= 0 and int(value) == value else None
    if isinstance(value, str):
        digits = "".join(ch for ch in value if ch.isdigit())
        return int(digits) if digits else None
    return None


def validate_browser_checkout(payload, expected):
    """Compare the browser's live checkout page with the authorized ledger row."""
    if not isinstance(expected, dict):
        return {"status": "NOT_REQUESTED", "checks": {}, "observed": {}}
    first = payload[0] if isinstance(payload, list) and payload else payload
    root = ((first or {}).get("data") or {}).get("marketplace_checkout_page") if isinstance(first, dict) else None
    data = root.get("data") if isinstance(root, dict) else None
    if not isinstance(data, dict) or root.get("status") != "OK":
        return {"status": "BLOCKED", "checks": {"checkout_page": False}, "observed": {}}

    rows = []
    address_hashes = set()
    for address_group in data.get("group_address") or []:
        if not isinstance(address_group, dict):
            continue
        user_address = address_group.get("user_address") or {}
        if user_address.get("address_id") not in (None, ""):
            address_hashes.add(_hash_address(user_address["address_id"]))
        for shop_group in address_group.get("group_shop") or []:
            for safe_group in (shop_group or {}).get("group_shop_v2_saf") or []:
                shop = (safe_group or {}).get("shop") or {}
                for detail in (safe_group or {}).get("cart_details") or []:
                    for product in (detail or {}).get("products") or []:
                        rows.append({
                            "cart_id": str(product.get("cart_id") or ""),
                            "product_id": str(product.get("product_id") or product.get("product_id_int") or ""),
                            "quantity": _amount(product.get("product_quantity")),
                            "shop_id": str(shop.get("shop_id") or shop.get("shop_id_int") or ""),
                        })

    matching = [row for row in rows if row["cart_id"] == str(expected.get("cart_id"))]
    row = matching[0] if len(matching) == 1 else {}
    logistic_ids = set()
    for logistic in data.get("logistic") or []:
        if not isinstance(logistic, dict):
            continue
        for option in logistic.get("shipping_options") or []:
            if not isinstance(option, dict):
                continue
            selected_children = [
                child for child in (option.get("children") or [])
                if isinstance(child, dict) and child.get("is_selected") is True
            ]
            selected = selected_children or ([option] if option.get("is_selected") is True else [])
            for choice in selected:
                if choice.get("tts_id") not in (None, ""):
                    logistic_ids.add(str(choice["tts_id"]))

    payment_widget = data.get("payment_widget") or {}
    gateways = payment_widget.get("gateway_list") if isinstance(payment_widget, dict) else []
    selected_gateways = [
        str(item.get("code") or "").upper() for item in (gateways or [])
        if isinstance(item, dict) and item.get("preselect") is True
    ]
    price_summary = data.get("price_summary") or {}
    grand_total = price_summary.get("grand_total") if isinstance(price_summary, dict) else {}
    observed_total = _amount((grand_total or {}).get("price"))
    expected_product = str(expected.get("variant_product_id") or expected.get("product_id") or "")
    expected_shipping = set(str(expected.get("shipping_id") or "").split(",")) - {""}
    checks = {
        "cart_id": bool(row) and row.get("cart_id") == str(expected.get("cart_id")),
        "product_id": bool(row) and row.get("product_id") == expected_product,
        "quantity": bool(row) and row.get("quantity") == int(expected.get("quantity") or 0),
        "address": expected.get("address_id_hash") in address_hashes,
        "shipping": bool(expected_shipping) and logistic_ids == expected_shipping,
        "payment_gateway": selected_gateways == [str(expected.get("gateway_code") or "").upper()],
        "grand_total": observed_total == expected.get("total"),
    }
    return {
        "status": "PASS" if all(checks.values()) else "BLOCKED",
        "checks": checks,
        "observed": {
            "cart_id": row.get("cart_id") if row else None,
            "product_id": row.get("product_id") if row else None,
            "quantity": row.get("quantity") if row else None,
            "shipping_ids": sorted(logistic_ids),
            "payment_gateway": selected_gateways,
            "grand_total": observed_total,
        },
    }


def _safe_response(response):
    result = {"http_status": None, "json": None, "content_type": None}
    if response is None:
        return result
    result["http_status"] = response.status
    try:
        headers = response.all_headers()
        result["content_type"] = headers.get("content-type")
    except Exception:
        pass
    try:
        payload = response.json()
    except Exception:
        return result
    result["json"] = sanitize(payload)
    return result


def capture_checkout(
    profile_dir, output_path, checkout_url="https://www.tokopedia.com/cart/checkout",
    timeout_seconds=300, headless=False, on_checkout_request=None,
    expected_execution=None,
):
    """Open a persistent local browser and passively observe the user's click."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise RuntimeError(
            "Playwright belum terpasang. Jalankan: pip install -r v2/requirements.txt "
            "lalu: playwright install chromium"
        )

    parsed_url = urlsplit(checkout_url)
    if parsed_url.scheme != "https" or parsed_url.hostname not in (
        "www.tokopedia.com", "tokopedia.com"
    ):
        raise ValueError("Checkout URL harus menggunakan domain resmi Tokopedia HTTPS.")

    profile = Path(profile_dir).resolve()
    output = Path(output_path).resolve()
    profile.mkdir(parents=True, exist_ok=True)
    output.parent.mkdir(parents=True, exist_ok=True)

    captured = {}
    errors = []
    checkout_validation = {"status": "NOT_CHECKED", "checks": {}, "observed": {}}
    blocked_final_mutations = []
    started = datetime.now(timezone.utc).isoformat()

    with sync_playwright() as playwright:
        context = playwright.chromium.launch_persistent_context(
            user_data_dir=str(profile),
            headless=bool(headless),
            viewport={"width": 1440, "height": 960},
            accept_downloads=False,
        )
        page = context.pages[0] if context.pages else context.new_page()

        def on_request(request):
            parsed = urlsplit(request.url)
            if parsed.hostname != GRAPHQL_HOST or not parsed.path.startswith("/graphql/"):
                return
            operation = _parse_graphql_request(request)
            if not operation:
                return
            name = operation["operationName"]
            is_new = name not in captured
            captured.setdefault(name, {
                "operation_name": name,
                "url_path": parsed.path,
                "method": request.method,
                "headers": _safe_headers(request.headers),
                "request": sanitize(operation),
                "captured_at": datetime.now(timezone.utc).isoformat(),
                "response": None,
            })
            if is_new and name in ("checkout", "one_click_checkout") and on_checkout_request:
                try:
                    on_checkout_request(name)
                    captured[name]["ledger_transition"] = "SUBMISSION_UNKNOWN"
                except Exception as exc:
                    captured[name]["ledger_transition_error"] = type(exc).__name__
                    errors.append("Execution ledger transition failed: {}".format(type(exc).__name__))

        def on_response(response):
            request = response.request
            parsed = urlsplit(request.url)
            if parsed.hostname != GRAPHQL_HOST or not parsed.path.startswith("/graphql/"):
                return
            operation = _parse_graphql_request(request)
            if not operation:
                return
            name = operation["operationName"]
            if name not in captured:
                on_request(request)
            if name == "marketplace_checkout_page":
                try:
                    checkout_validation = validate_browser_checkout(response.json(), expected_execution)
                except Exception:
                    checkout_validation = {
                        "status": "BLOCKED" if expected_execution is not None else "NOT_CHECKED",
                        "checks": {"checkout_page_parse": False},
                        "observed": {},
                    }
            if name in captured:
                captured[name]["response"] = _safe_response(response)
                if name == "marketplace_checkout_page":
                    captured[name]["checkout_validation"] = checkout_validation

        def guard_final_mutation(route):
            operation = _parse_graphql_request(route.request)
            if operation and operation.get("operationName") in ("checkout", "one_click_checkout"):
                if expected_execution is not None and checkout_validation.get("status") != "PASS":
                    blocked_final_mutations.append({
                        "operation": operation.get("operationName"),
                        "reason": "Browser checkout does not match the authorized transaction.",
                    })
                    route.abort()
                    return
            route.continue_()

        page.route("**/graphql/**", guard_final_mutation)
        page.on("request", on_request)
        page.on("response", on_response)
        try:
            page.goto(checkout_url, wait_until="domcontentloaded", timeout=60000)
        except Exception as exc:
            errors.append("Navigation did not complete: {}".format(type(exc).__name__))

        print("OCC CHECKOUT CAPTURE")
        print("Browser profile      : {}".format(profile))
        print("Checkout page        : {}".format(page.url))
        print("Login                : Verify in the opened browser.")
        print("Browser checkout     : {}".format(checkout_validation.get("status")))
        if expected_execution is not None:
            print("Execution ID         : {}".format(expected_execution.get("execution_id")))
            print("Final checkout guard : BLOCK until live browser checkout matches ledger.")
        print("")
        print("Silakan lakukan sendiri aksi checkout yang ingin direkam di browser.")
        print("Capture akan berhenti setelah operation 'checkout' mendapat response.")
        print("Jangan lanjutkan pembayaran; OTP/PIN/konfirmasi keamanan tetap manual.")
        print("Menunggu maksimal {} detik...".format(int(timeout_seconds)))

        deadline = time.monotonic() + max(1, int(timeout_seconds))
        try:
            while time.monotonic() < deadline:
                if blocked_final_mutations or any(captured.get(name, {}).get("response") for name in ("checkout", "one_click_checkout")):
                    break
                page.wait_for_timeout(250)
        except KeyboardInterrupt:
            errors.append("Capture dihentikan oleh user.")
        finally:
            context.close()

    result = {
        "schema_version": 1,
        "capture_type": "OCC_BROWSER_OBSERVATION",
        "started_at": started,
        "finished_at": datetime.now(timezone.utc).isoformat(),
        "operations": captured,
        "checkout_validation": checkout_validation,
        "blocked_final_mutations": blocked_final_mutations,
        "capture_errors": errors,
        "session_material_saved": False,
        "sensitive_headers_saved": False,
        "order_status": "NOT_VERIFIED",
        "payment_execution": "NOT_EXECUTED",
        "note": (
            "Capture adalah observasi trafik browser. Keberadaan response checkout/"
            "one_click_checkout atau transaction_id bukan bukti order telah tercatat."
        ),
    }
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print("")
    print("Capture file          : {}".format(output))
    print("Checkout validation   : {}".format(checkout_validation.get("status")))
    if blocked_final_mutations:
        print("Final mutation        : BLOCKED — authorized transaction mismatch")
    print("update_cart_v2        : {}".format("CAPTURED" if "update_cart_v2" in captured else "NOT_SEEN"))
    print("checkout request      : {}".format("CAPTURED" if any(name in captured for name in ("checkout", "one_click_checkout")) else "NOT_SEEN"))
    print("checkout response     : {}".format(
        "CAPTURED" if any(captured.get(name, {}).get("response") for name in ("checkout", "one_click_checkout")) else "NOT_RECEIVED"
    ))
    print("Session credentials  : NOT_EXPORTED")
    print("Payment               : NOT_EXECUTED BY CAPTURE TOOL")
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="https://www.tokopedia.com/cart/checkout")
    parser.add_argument("--profile-dir", default="v2/data/occ_browser_profile")
    parser.add_argument("--output", default="v2/data/occ_capture.json")
    parser.add_argument("--timeout", type=int, default=300)
    parser.add_argument("--headless", action="store_true",
                        help="Not recommended: user must be able to operate the browser.")
    args = parser.parse_args(argv)
    try:
        result = capture_checkout(
            args.profile_dir, args.output, args.url, args.timeout, args.headless
        )
    except (RuntimeError, ValueError, OSError) as exc:
        print("OCC CAPTURE FAILED: {}".format(str(exc)))
        return 2
    return 0 if any(result["operations"].get(name, {}).get("response") for name in ("checkout", "one_click_checkout")) else 1


if __name__ == "__main__":
    sys.exit(main())
