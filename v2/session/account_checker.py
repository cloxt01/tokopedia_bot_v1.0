"""Read-only authenticated account check against Tokopedia's Account GraphQL operation."""
import json
import urllib.error
import urllib.request

from session.marketplace_probe import _NoRedirect, _cookie_header

API_URL = "https://gql.tokopedia.com/graphql/Account"
QUERY = """query Account {
  user { id isLoggedIn name completion phoneVerified: phone_verified __typename }
  userShopInfo {
    info { shopId: shop_id shopName: shop_name shopDomain: shop_domain isOfficial: shop_is_official __typename }
    owner { isPowerMerchant: is_gold_merchant pmStatus: pm_status __typename }
    __typename
  }
}"""


def check_account_cookie(cookie_file, timeout=15):
    """Validate whether supplied cookies represent a logged-in Tokopedia account.

    Only minimal account/shop identity is returned. Wallet, balances, rewards,
    profile image and phone verification details are deliberately not retained.
    """
    report = {
        "status": "NOT_CHECKED", "api_status": "NOT_REQUESTED",
        "http_status": "UNKNOWN", "authentication": "UNVERIFIED",
        "account_id": None, "account_name": None, "shop_id": None,
        "shop_name": None, "power_merchant": None, "cookie_entries": None,
        "note": ""
    }
    try:
        cookie, count = _cookie_header(cookie_file)
    except (OSError, UnicodeError, ValueError) as exc:
        report.update(status="COOKIE_FILE_ERROR", api_status="NOT_REQUESTED",
                      note=str(exc))
        return report

    body = json.dumps([{
        "operationName": "Account", "variables": {}, "query": QUERY
    }]).encode("utf-8")
    headers = {
        "Accept": "*/*",
        "Accept-Language": "en-US,en;q=0.9,id;q=0.8",
        "Content-Type": "application/json",
        "Origin": "https://www.tokopedia.com",
        "Referer": "https://www.tokopedia.com/",
        "User-Agent": "Mozilla/5.0",
        "bd-device-id": "7706465066250454548",
        "x-price-center": "true",
        "x-source": "tokopedia-lite",
        "x-tkpd-lite-service": "zeus",
        "x-version": "3ea8f2e",
    }
    request = urllib.request.Request(API_URL, data=body, headers=headers, method="POST")
    request.add_header("Cookie", cookie)
    try:
        opener = urllib.request.build_opener(_NoRedirect())
        with opener.open(request, timeout=timeout) as response:
            http_status = response.status
            raw = response.read(1024 * 1024)
        payload = json.loads(raw.decode("utf-8"))
        first = payload[0] if isinstance(payload, list) and payload else payload
        if not isinstance(first, dict):
            raise ValueError("Unexpected GraphQL response shape.")
        errors = first.get("errors") or []
        data = first.get("data")
        user = data.get("user") if isinstance(data, dict) else None
        if not isinstance(user, dict) or "isLoggedIn" not in user:
            report.update(status="ACCOUNT_DATA_MISSING",
                          api_status="GRAPHQL_ERRORS" if errors else "NO_ACCOUNT_DATA",
                          http_status=http_status, cookie_entries=count,
                          note="Account API tidak mengembalikan status login yang valid.")
            return report

        shop_root = data.get("userShopInfo") if isinstance(data, dict) else {}
        shop_info = shop_root.get("info") if isinstance(shop_root, dict) else {}
        shop_owner = shop_root.get("owner") if isinstance(shop_root, dict) else {}
        logged_in = user.get("isLoggedIn") is True
        report.update(
            status="AUTHENTICATED" if logged_in else "NOT_AUTHENTICATED",
            api_status="ACCOUNT_DATA_RECEIVED",
            http_status=http_status,
            authentication="VALID" if logged_in else "INVALID",
            account_id=str(user.get("id")) if user.get("id") is not None else None,
            account_name=str(user.get("name"))[:100] if user.get("name") else None,
            shop_id=str(shop_info.get("shopId")) if isinstance(shop_info, dict) and shop_info.get("shopId") not in (None, "", "-1") else None,
            shop_name=str(shop_info.get("shopName"))[:120] if isinstance(shop_info, dict) and shop_info.get("shopName") else None,
            power_merchant=shop_owner.get("isPowerMerchant") if isinstance(shop_owner, dict) and isinstance(shop_owner.get("isPowerMerchant"), bool) else None,
            cookie_entries=count,
            note=("Account GraphQL mengonfirmasi sesi login."
                  if logged_in else
                  "Account GraphQL merespons, tetapi sesi tidak terautentikasi.")
        )
        return report
    except urllib.error.HTTPError as exc:
        report.update(status="API_HTTP_ERROR", api_status="REQUEST_REJECTED",
                      http_status=exc.code, cookie_entries=count,
                      note="Account API menolak request; cookie tidak ditampilkan.")
        return report
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        reason = getattr(exc, "reason", None)
        timeout_error = isinstance(exc, TimeoutError) or "timed out" in str(reason).lower()
        report.update(status="TIMEOUT" if timeout_error else "NETWORK_ERROR",
                      api_status="NO_RESPONSE", cookie_entries=count,
                      note="Account API tidak dapat dijangkau atau koneksi timeout.")
        return report
    except (ValueError, UnicodeError, TypeError):
        report.update(status="API_RESPONSE_INVALID", api_status="INVALID_RESPONSE",
                      cookie_entries=count,
                      note="Account API merespons dengan JSON atau struktur yang tidak dikenali.")
        return report
