"""User-invoked Tokopedia add-to-cart flow; never places an order or pays."""
import json
import urllib.error
import urllib.request

from session.marketplace_probe import _NoRedirect, _cookie_header
from cart.store import save_cart
from cart.checkout_page import fetch_cart_info, CheckoutPageError

API_URL = "https://gql.tokopedia.com/graphql/"

LAYOUT_QUERY = """query PDPGetLayoutQuery($shopDomain: String, $productKey: String, $layoutID: String, $apiVersion: Float, $userLocation: pdpUserLocation, $extParam: String, $tokonow: pdpTokoNow, $deviceID: String) {
  pdpGetLayout(shopDomain: $shopDomain, productKey: $productKey, layoutID: $layoutID, apiVersion: $apiVersion, userLocation: $userLocation, extParam: $extParam, tokonow: $tokonow, deviceID: $deviceID) {
    pdpSession
    basicInfo { id: productID shopID }
    components { name data { ...ProductVariant } }
  }
}
fragment ProductVariant on pdpDataProductVariant {
  children { productID optionName productName stock { stock isBuyable } }
}"""

DATA_QUERY = """query PDPGetDataP2($productID: String!, $pdpSession: String!, $deviceID: String, $userLocation: pdpUserLocation, $affiliate: pdpAffiliate) {
  pdpGetData(productID: $productID, pdpSession: $pdpSession, deviceID: $deviceID, userLocation: $userLocation, affiliate: $affiliate) {
    error { Code Message }
    shopInfo { shopCore { shopID } }
    nearestWarehouse { warehouse_info { warehouse_id } }
  }
}"""

ADD_QUERY = """mutation AddToCartOCCMulti($param: OneClickCheckoutMultiATCParam) {
  add_to_cart_occ_multi(param: $param) {
    error_message
    status
    data {
      message
      success
      carts { cart_id notes product_id quantity shop_id warehouse_id __typename }
    }
  }
}"""


class AddToCartError(Exception):
    pass


def _graphql(cookie, operation, query, variables, akamai, timeout):
    body = json.dumps([{
        "operationName": operation, "variables": variables, "query": query
    }]).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "Accept": "*/*",
        "Origin": "https://www.tokopedia.com",
        "Referer": "https://www.tokopedia.com/",
        "User-Agent": "Mozilla/5.0",
        "X-Tkpd-Akamai": akamai,
        "X-Source": "tokopedia-lite",
        "X-Tkpd-Lite-Service": "zeus",
        "X-Device": "default_v3",
    }
    request = urllib.request.Request(API_URL + operation, data=body, headers=headers, method="POST")
    request.add_header("Cookie", cookie)
    opener = urllib.request.build_opener(_NoRedirect())
    try:
        with opener.open(request, timeout=timeout) as response:
            raw = response.read(2 * 1024 * 1024)
            status = response.status
    except urllib.error.HTTPError as exc:
        raise AddToCartError("Marketplace menolak request (HTTP {}).".format(exc.code)) from None
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise AddToCartError("Koneksi ke marketplace gagal atau timeout.") from None
    if status != 200:
        raise AddToCartError("Marketplace mengembalikan HTTP {}.".format(status))
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeError):
        raise AddToCartError("Response marketplace bukan JSON yang valid.") from None
    first = payload[0] if isinstance(payload, list) and payload else payload
    if not isinstance(first, dict):
        raise AddToCartError("Struktur response GraphQL tidak dikenali.")
    if first.get("errors"):
        message = first["errors"][0].get("message", "GraphQL error") if isinstance(first["errors"][0], dict) else "GraphQL error"
        raise AddToCartError("GraphQL menolak operasi: " + str(message)[:180])
    return first.get("data") or {}


def _address_variables(address):
    required = ("address_id", "district_id", "city_id", "postal_code", "latitude", "longitude")
    missing = [key for key in required if address.get(key) in (None, "")]
    if missing:
        raise AddToCartError("AddressProfile tidak lengkap: " + ", ".join(missing))
    try:
        lat, lon = float(address["latitude"]), float(address["longitude"])
    except (TypeError, ValueError):
        raise AddToCartError("Koordinat pada AddressProfile tidak valid.") from None
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise AddToCartError("Koordinat pada AddressProfile di luar rentang valid.")
    return {
        "cityID": str(address["city_id"]), "addressID": str(address["address_id"]),
        "districtID": str(address["district_id"]), "postalCode": str(address["postal_code"]),
        "latlon": "{},{}".format(address["latitude"], address["longitude"])
    }


def add_product_to_cart(database_path, product, cookie_file, address, quantity=1,
                        variant_product_id=None, account_id=None, timeout=20):
    """Add one selected catalog product/verified variant to the user's marketplace cart."""
    if not isinstance(product, dict) or not product.get("product_url"):
        raise AddToCartError("Produk katalog tidak memiliki URL yang valid.")
    if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 1 or quantity > 99:
        raise AddToCartError("Quantity harus integer antara 1 dan 99.")
    user_location = _address_variables(address)
    try:
        cookie, cookie_count = _cookie_header(cookie_file)
    except (OSError, UnicodeError, ValueError):
        raise AddToCartError("Cookie file tidak dapat dibaca atau tidak valid.") from None

    from product.url_parser import parse_product_url
    parsed = parse_product_url(product["product_url"])
    if not parsed.get("valid"):
        raise AddToCartError("URL produk katalog tidak valid.")

    layout_data = _graphql(cookie, "PDPGetLayoutQuery", LAYOUT_QUERY, {
        "shopDomain": parsed["shop_slug"], "productKey": parsed["product_slug"],
        "layoutID": "", "apiVersion": 1, "tokonow": {"shopID": "0", "whID": "0", "serviceType": "ooc"},
        "deviceID": "", "userLocation": user_location, "extParam": ""
    }, "pdpGetLayout", timeout).get("pdpGetLayout") or {}
    basic = layout_data.get("basicInfo") or {}
    parent_id = str(basic.get("id") or "")
    pdp_session = layout_data.get("pdpSession")
    expected_id = str(product.get("marketplace_product_id") or "")
    if not parent_id or not pdp_session:
        raise AddToCartError("PDP tidak mengembalikan product ID dan pdpSession.")
    if expected_id and parent_id != expected_id:
        raise AddToCartError("Product ID PDP berbeda dari ID katalog; refresh product-check dahulu.")

    selected_id = str(variant_product_id or parent_id)
    allowed_ids = {parent_id}
    child_ids = set()
    child_buyability = {}
    for component in layout_data.get("components") or []:
        data = component.get("data") if isinstance(component, dict) else None
        if isinstance(data, dict):
            for child in data.get("children") or []:
                if isinstance(child, dict) and child.get("productID") is not None:
                    child_id = str(child["productID"])
                    allowed_ids.add(child_id)
                    child_ids.add(child_id)
                    stock_info = child.get("stock") or {}
                    if isinstance(stock_info, dict) and isinstance(stock_info.get("isBuyable"), bool):
                        child_buyability[child_id] = stock_info["isBuyable"]
    if child_ids and not variant_product_id:
        raise AddToCartError("Produk memiliki varian; pilih child product ID dari product-variants.")
    if selected_id not in allowed_ids or (child_ids and selected_id not in child_ids):
        raise AddToCartError("Variant product ID tidak ditemukan pada PDP produk ini.")
    if child_buyability.get(selected_id) is False:
        raise AddToCartError("Varian yang dipilih dilaporkan tidak dapat dibeli oleh PDP.")

    data_result = _graphql(cookie, "PDPGetDataP2", DATA_QUERY, {
        "affiliate": None, "productID": parent_id, "pdpSession": pdp_session,
        "deviceID": "", "userLocation": user_location,
        "tokonow": {"shopID": str(basic.get("shopID") or "0"), "whID": "0", "serviceType": "ooc"}
    }, "pdpGetData", timeout).get("pdpGetData") or {}
    shop_core = ((data_result.get("shopInfo") or {}).get("shopCore") or {})
    warehouses = data_result.get("nearestWarehouse") or []
    warehouse_id = None
    for item in warehouses:
        info = item.get("warehouse_info") if isinstance(item, dict) else None
        if isinstance(info, dict) and info.get("warehouse_id") not in (None, ""):
            warehouse_id = str(info["warehouse_id"])
            break
    shop_id = str(shop_core.get("shopID") or basic.get("shopID") or "")
    if not shop_id or not warehouse_id:
        raise AddToCartError("PDP tidak menyediakan shop_id atau nearest warehouse yang valid.")

    add_data = _graphql(cookie, "AddToCartOCCMulti", ADD_QUERY, {
        "param": {
            "carts": [{
                "product_id": selected_id, "quantity": quantity, "notes": "",
                "shop_id": shop_id, "warehouse_id": warehouse_id
            }],
            "source": "pdp", "lang": "id", "tracker_data": "",
            "chosen_address": {
                "mode": 1, "address_id": str(address["address_id"]),
                "district_id": str(address["district_id"]),
                "postal_code": str(address["postal_code"]),
                "geolocation": user_location["latlon"]
            }
        }
    }, "atcoccmulti", timeout).get("add_to_cart_occ_multi") or {}
    # Mutation responses vary by account/session. Do not treat their message alone
    # as proof of success; read the cart page and match the selected product instead.
    try:
        matching = fetch_cart_info(
            cookie_file, address, selected_id, timeout=timeout
        )
    except CheckoutPageError as exc:
        raise AddToCartError(
            "Mutation sudah dikirim, tetapi checkout page belum dapat memverifikasi cart. "
            "JANGAN ulangi add-to-cart; cek keranjang Tokopedia terlebih dahulu. "
            + str(exc)[:180]
        ) from None

    persisted_cart = {
        "cart_id": matching["cart_id"],
        "product_id": matching["product_id"],
        "quantity": matching["quantity"],
        "shop_id": matching["shop_id"],
        "warehouse_id": matching["warehouse_id"],
        "notes": "",
        "__typename": "CheckoutPageCartProductType",
    }
    saved = save_cart(
        database_path, product["id"], account_id, persisted_cart,
        checkout_data=matching
    )
    return {
        "status": "CART_VERIFIED",
        "cart": persisted_cart,
        "checkout": matching,
        "record_id": saved["id"],
        "created_at": saved["created_at"],
        "verified_at": saved["verified_at"],
        "verification_status": saved["verification_status"],
        "cookie_entries": cookie_count,
        "message": "Cart ditemukan dan diverifikasi melalui marketplace_checkout_page."
    }
