"""Capture OCC checkout traffic from a user-operated, persistent Playwright session.

The browser is the session holder: cookies and authentication headers are never
exported or written to capture files. The user performs the checkout-page action
manually; this command observes update_cart_v2 and checkout and then stops.
"""
import argparse
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit


GRAPHQL_HOST = "gql.tokopedia.com"
CAPTURE_OPERATIONS = {"update_cart_v2", "checkout", "update_cart_occ_multi", "one_click_checkout"}
SENSITIVE_KEY = re.compile(
    r"(cookie|authorization|x-auth|token|signature|pipo|payment_instrument|"
    r"phone|receiver|recipient|geolocation|latitude|longitude|address_name|"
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
    safe["sensitive_header_presence"] = {
        name: name in lower for name in sorted(AUTH_HEADER_NAMES)
    }
    return safe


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
            if name in captured:
                captured[name]["response"] = _safe_response(response)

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
        print("")
        print("Silakan lakukan sendiri aksi checkout yang ingin direkam di browser.")
        print("Capture akan berhenti setelah operation 'checkout' mendapat response.")
        print("Jangan lanjutkan pembayaran; OTP/PIN/konfirmasi keamanan tetap manual.")
        print("Menunggu maksimal {} detik...".format(int(timeout_seconds)))

        deadline = time.monotonic() + max(1, int(timeout_seconds))
        try:
            while time.monotonic() < deadline:
                if any(captured.get(name, {}).get("response") for name in ("checkout", "one_click_checkout")):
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
