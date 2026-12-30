"""Read-only Tokopedia PDP API probe using a user-supplied local cookie file.

This verifies API reachability and whether a PDP query can be served. Public product
data is not proof that the account cookie is authenticated.
"""
import json
import urllib.error
import urllib.request
from pathlib import Path

if __package__ and __package__.startswith("v2."):
    from ..product.url_parser import parse_product_url
    from ..product.metadata import extract_product_metadata
else:
    from product.url_parser import parse_product_url
    from product.metadata import extract_product_metadata

API_URL = "https://gql.tokopedia.com/graphql/PDPGetLayoutQuery"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Never forward an account cookie through an HTTP redirect."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None
QUERY = """query PDPGetLayoutQuery($shopDomain: String, $productKey: String, $layoutID: String, $apiVersion: Float, $userLocation: pdpUserLocation, $extParam: String, $tokonow: pdpTokoNow, $deviceID: String) {
  pdpGetLayout(shopDomain: $shopDomain, productKey: $productKey, layoutID: $layoutID, apiVersion: $apiVersion, userLocation: $userLocation, extParam: $extParam, tokonow: $tokonow, deviceID: $deviceID) {
    requestID name pdpSession
    basicInfo { id: productID shopID shopName status url category { id name title } stats { countReview rating } txStats { countSold itemSoldFmt } }
    components {
      name type position
      data { ...ProductHighlight ...ProductVariant __typename }
      __typename
    }
    __typename
  }
}
fragment ProductHighlight on pdpDataProductContent {
  name
  price { value currency priceFmt slashPriceFmt discPercentage __typename }
  campaign { campaignID campaignType campaignTypeName percentageAmount originalPrice discountedPrice stock __typename }
  stock { useStock value stockWording __typename }
  variant { isVariant parentID __typename }
  wholesale { minQty price { value currency __typename } __typename }
  __typename
}
fragment ProductVariant on pdpDataProductVariant {
  errorCode parentID defaultChild totalStockFmt
  variants { productVariantID variantID name identifier option { productVariantOptionID variantUnitValueID value hex stock __typename } __typename }
  children { productID price priceFmt slashPriceFmt discPercentage optionID optionName productName stock { stock isBuyable stockWordingHTML minimumOrder maximumOrder __typename } __typename }
  __typename
}"""


def _cookie_header(path):
    raw = Path(path).read_text(encoding="utf-8").strip()
    if not raw:
        raise ValueError("Cookie file kosong.")
    try:
        parsed = json.loads(raw)
    except (ValueError, TypeError):
        parsed = None

    pairs = []
    if isinstance(parsed, list):
        for item in parsed:
            if not isinstance(item, dict):
                continue
            domain = str(item.get("domain", "")).lower()
            if domain and domain != "tokopedia.com" and not domain.endswith(".tokopedia.com"):
                continue
            name, value = item.get("name"), item.get("value")
            if name and value is not None:
                pairs.append((str(name), str(value)))
    elif isinstance(parsed, dict):
        cookies = parsed.get("cookies")
        if isinstance(cookies, list):
            for item in cookies:
                if not isinstance(item, dict):
                    continue
                domain = str(item.get("domain", "")).lower()
                if domain and domain != "tokopedia.com" and not domain.endswith(".tokopedia.com"):
                    continue
                if item.get("name") and item.get("value") is not None:
                    pairs.append((str(item["name"]), str(item["value"])))
        else:
            for name, value in parsed.items():
                if isinstance(value, (str, int)):
                    pairs.append((str(name), str(value)))
    else:
        # Cookie request-header format: name=value; name2=value2
        for part in raw.replace("\n", ";").split(";"):
            if "=" in part:
                name, value = part.split("=", 1)
                if name.strip():
                    pairs.append((name.strip(), value.strip()))

    # Preserve order while removing duplicate names.
    clean = {}
    for name, value in pairs:
        if (name and value and not any(ord(ch) < 32 or ord(ch) == 127 for ch in name)
                and not any(ord(ch) < 32 or ord(ch) == 127 for ch in value)):
            clean[name] = value
    if not clean:
        raise ValueError("Tidak ditemukan pasangan cookie yang dapat digunakan.")
    return "; ".join("{}={}".format(k, v) for k, v in clean.items()), len(clean)


def probe_cookie_api(cookie_file, product_url, timeout=15):
    cookie_report = {"status": "NOT_CHECKED", "api_status": "NOT_REQUESTED",
                     "http_status": "UNKNOWN", "authentication": "UNVERIFIED",
                     "product_id": None, "note": ""}
    parsed = parse_product_url(product_url)
    if not parsed["valid"]:
        cookie_report.update(status="INVALID_PRODUCT_URL",
                             note="URL produk Tokopedia tidak valid.")
        return cookie_report

    try:
        cookie, count = _cookie_header(cookie_file)
    except (OSError, UnicodeError, ValueError) as exc:
        cookie_report.update(status="COOKIE_FILE_ERROR",
                             note=str(exc))
        return cookie_report

    variables = {
        "shopDomain": parsed["shop_slug"],
        "productKey": parsed["product_slug"],
        "layoutID": "",
        "apiVersion": 1,
        "tokonow": {"shopID": "0", "whID": "0", "serviceType": "ooc"},
        "deviceID": "",
        "userLocation": {
            "cityID": "0", "addressID": "0", "districtID": "0",
            "postalCode": "", "latlon": ""
        },
        "extParam": ""
    }
    body = json.dumps([{
        "operationName": "PDPGetLayoutQuery",
        "variables": variables,
        "query": QUERY
    }]).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "Origin": "https://www.tokopedia.com",
        "Referer": "https://www.tokopedia.com/",
        "User-Agent": "Mozilla/5.0",
        "X-Tkpd-Akamai": "pdpGetLayout"
    }
    request = urllib.request.Request(API_URL, data=body, headers=headers, method="POST")
    cookie_sent = False
    try:
        request.add_header("Cookie", cookie)
        cookie_sent = True
        opener = urllib.request.build_opener(_NoRedirect())
        with opener.open(request, timeout=timeout) as response:
            status = response.status
            raw = response.read(2 * 1024 * 1024)
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeError):
            cookie_report.update(status="API_RESPONSE_INVALID",
                                 api_status="RESPONSE_RECEIVED",
                                 http_status=status,
                                 note="API merespons, tetapi body bukan JSON yang dikenali.")
            return cookie_report

        first = payload[0] if isinstance(payload, list) and payload else payload
        data = first.get("data", {}) if isinstance(first, dict) else {}
        layout = data.get("pdpGetLayout", {}) if isinstance(data, dict) else {}
        basic = layout.get("basicInfo", {}) if isinstance(layout, dict) else {}
        product_id = basic.get("id") if isinstance(basic, dict) else None
        metadata = extract_product_metadata(first, product_url)
        errors = first.get("errors") if isinstance(first, dict) else None
        safe_errors = []
        if isinstance(errors, list):
            for error in errors[:5]:
                if not isinstance(error, dict):
                    continue
                message = str(error.get("message", "GraphQL error"))
                # Expose only short error text and stable GraphQL metadata; never echo request data.
                safe_item = {"message": message[:240]}
                if isinstance(error.get("extensions"), dict):
                    ext = error["extensions"]
                    for key in ("code", "status", "classification"):
                        value = ext.get(key)
                        if isinstance(value, (str, int, float, bool)):
                            safe_item[key] = str(value)[:80]
                if isinstance(error.get("path"), list):
                    safe_item["path"] = [str(part)[:80] for part in error["path"][:8]]
                safe_errors.append(safe_item)

        cookie_report.update(
            status="API_OK" if status == 200 else "API_HTTP_ERROR",
            api_status="PRODUCT_DATA_RECEIVED" if product_id else (
                "GRAPHQL_ERRORS" if errors else "NO_PRODUCT_DATA"
            ),
            http_status=status,
            product_id=str(product_id) if product_id is not None else None,
            product_metadata=metadata,
            graphql_errors=safe_errors,
            cookie_entries=count,
            cookie_sent=cookie_sent,
            authentication="UNVERIFIED",
            note=("Product PDP data returned. This does not prove account login."
                  if product_id else
                  ("GraphQL rejected the query; inspect graphql_errors for the sanitized reason."
                   if errors else
                   "API responded but did not return a product ID."))
        )
        return cookie_report
    except urllib.error.HTTPError as exc:
        # Never include response body or request headers in diagnostics.
        cookie_report.update(status="API_HTTP_ERROR",
                             api_status="REQUEST_REJECTED",
                             http_status=exc.code,
                             cookie_entries=count,
                             cookie_sent=cookie_sent,
                             note="Marketplace API menolak request. Nilai cookie tidak ditampilkan.")
        return cookie_report
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        reason = getattr(exc, "reason", None)
        label = "TIMEOUT" if isinstance(exc, TimeoutError) or "timed out" in str(reason).lower() else "NETWORK_ERROR"
        cookie_report.update(status=label,
                             api_status="NO_RESPONSE",
                             cookie_entries=count,
                             cookie_sent=cookie_sent,
                             note="API tidak dapat dijangkau atau koneksi timeout.")
        return cookie_report
