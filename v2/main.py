"""V2 CLI entry point for local product management and read-only PDP checks."""
import argparse
from pathlib import Path
from core.environment import check_environment
from session.cookie_manager import inspect_cookie_file
from session.session_checker import inspect_session
from session.account_checker import check_account_cookie
from session.marketplace_probe import probe_cookie_api
from product.url_parser import parse_product_url
from product.catalog import save_product, list_products, get_product, get_product_history, update_product, remove_product, apply_product_snapshot
from product.monitoring import latest_changes
from product.price_checker import evaluate_price
from product.stock_checker import evaluate_stock
from product.priority import rank_products
from product.variants import inspect_product_variants
from checkout.preparation import build_readiness, load_json_profile
from cart.add_to_cart import add_product_to_cart, AddToCartError
from cart.checkout_page import fetch_cart_info, CheckoutPageError
from checkout.final_review import evaluate_final_checkout
from checkout.preflight import evaluate_checkout_preflight
from checkout.auto_order import evaluate_auto_order_plan
from checkout.transaction_executor import TransactionExecutor, ExecutionError
from occ.browser_capture import capture_checkout
from cart.store import latest_cart, latest_checkout_cost_snapshot, save_cart, save_checkout_cost_snapshot, update_cart_checkout_snapshot

DATA_DIR = Path(__file__).resolve().parent / "data"


def show(report, title):
    print(title)
    for key, value in report.items():
        print("{:20} : {}".format(key, value))


def run_init():
    report = check_environment(Path(__file__).resolve().parent)
    show(report, "SYSTEM INITIALIZATION")
    return 0 if all(value == "OK" for value in report.values()) else 1


def run_cookie(path):
    report = inspect_cookie_file(path)
    show(report, "COOKIE CHECK")
    return 0 if report["status"] == "READY" else 1


def run_account_check(path):
    report = check_account_cookie(path)
    show(report, "TOKOPEDIA ACCOUNT COOKIE CHECK")
    return 0 if report["status"] == "AUTHENTICATED" else 2


def run_session(path):
    report = inspect_session(inspect_cookie_file(path))
    show(report, "SESSION CHECK")
    return 0


def run_cookie_api(path, url):
    report = probe_cookie_api(path, url)
    show({key: value for key, value in report.items() if key != "product_metadata"},
         "TOKOPEDIA PRODUCT CHECK")
    metadata = report.get("product_metadata")
    if isinstance(metadata, dict):
        print("\nPRODUCT METADATA")
        fields = (
            ("Product", "product_name"), ("Product ID", "product_id"),
            ("Shop", "shop_name"), ("Shop ID", "shop_id"),
            ("Category", "category"), ("Price", "price_formatted"),
            ("Currency", "currency"), ("Discount", "discount_percent"),
            ("Stock", "stock"), ("Availability", "availability"),
            ("Rating", "rating"), ("Reviews", "review_count"),
            ("Sold", "sold_label"), ("Data status", "data_status"), ("Variant status", "variant_status"),
            ("Source", "source"), ("Verified at", "verified_at"),
        )
        for label, key in fields:
            value = metadata.get(key)
            print("{:20} : {}".format(label, value if value is not None else "NOT_RETURNED"))
        variants = metadata.get("variants") or []
        print("Variants             : {}".format(len(variants)))
        for variant in variants:
            values = [item.get("value") for item in variant.get("options", [])
                      if isinstance(item, dict) and item.get("value") is not None]
            print("  - {}: {}".format(variant.get("name") or "Variant",
                                      ", ".join(str(value) for value in values) or "NO_OPTIONS_RETURNED"))
        diagnostics = metadata.get("price_stock_diagnostics") or []
        if diagnostics:
            print("PDP PRICE/STOCK RAW FIELDS:")
            for index, item in enumerate(diagnostics, 1):
                print("  product_content[{}].price : {}".format(index, item.get("price")))
                print("  product_content[{}].stock : {}".format(index, item.get("stock")))
        print("Layout component count: {}".format(metadata.get("layout_component_count", "NOT_RETURNED")))
        print("Layout fields        : {}".format(", ".join(metadata.get("layout_keys", [])) or "NOT_RETURNED"))
        if metadata.get("component_diagnostics"):
            print("PDP components       :")
            for item in metadata["component_diagnostics"]:
                print("  - {} [{}] fields={}".format(
                    item.get("component"), item.get("type"),
                    "{} len={} item_types={} item_fields={}".format(
                        item.get("data_type"), item.get("data_length"),
                        ",".join(item.get("data_item_types", [])),
                        ",".join(item.get("data_item_fields", []))
                    )
                ))
        print("Note                 : Missing fields are not inferred; inspect PDP component fields if price/name are absent.")
    return 0 if report["status"] == "API_OK" else 2


def run_product(url):
    report = parse_product_url(url)
    show(report, "PRODUCT URL CHECK")
    return 0 if report["valid"] else 2


def run_product_init(url, name, price, variants, availability):
    try:
        report = save_product(
            DATA_DIR / "products.sqlite3", url, name, price,
            variants=variants, availability=availability
        )
    except (ValueError, OSError) as exc:
        print("PRODUCT INITIALIZATION FAILED")
        print("reason               : {}".format(exc))
        return 2
    show(report, "PRODUCT INITIALIZATION")
    print("database             : {}".format(DATA_DIR / "products.sqlite3"))
    return 0



def run_product_list():
    products = list_products(DATA_DIR / "products.sqlite3")
    print("PRODUCT CATALOG")
    if not products:
        print("Belum ada produk terdaftar.")
        return 0
    print("{:<5} {:<34} {:>14}  {:<16}".format("ID", "PRODUCT", "PRICE (IDR)", "AVAILABILITY"))
    for item in products:
        print("{:<5} {:<34} {:>14,}  {:<16}".format(
            item["id"], item["product_name"][:34], item["price"], item["availability"]
        ))
    print("Total products       : {}".format(len(products)))
    return 0


def run_product_show(product_id):
    item = get_product(DATA_DIR / "products.sqlite3", product_id)
    if item is None:
        print("Produk dengan ID {} tidak ditemukan.".format(product_id))
        return 2
    show({key: value for key, value in item.items() if key != "id"}, "PRODUCT DETAIL #{}".format(product_id))
    return 0


def run_product_priority(limit=20):
    products = list_products(DATA_DIR / "products.sqlite3")
    ranked = rank_products(products, limit=limit)
    print("PRODUCT PRIORITY RANKING")
    if not ranked:
        print("Belum ada produk di katalog.")
        return 0
    print("{:<5} {:<8} {:>7}  {}".format("RANK", "LEVEL", "SCORE", "PRODUCT"))
    for index, item in enumerate(ranked, 1):
        print("{:<5} {:<8} {:>7.2f}  {} (ID {})".format(
            index, item["priority"], item["score"],
            item["product_name"][:52], item["product_id"]
        ))
        print("      signals: {}".format(", ".join(item["signals_used"]) or "none"))
        print("      basis  : {}".format("; ".join(item["reasons"])))
    print("Scoring note         : only available PDP signals are scored; missing values are excluded.")
    print("Price note           : price is shown in catalog but not scored without a market benchmark.")
    return 0


def run_product_variants(product_id):
    product = get_product(DATA_DIR / "products.sqlite3", product_id)
    if product is None:
        print("Produk dengan ID {} tidak ditemukan.".format(product_id))
        return 2
    report = inspect_product_variants(product)
    print("PRODUCT VARIANT REPORT #{}".format(product_id))
    print("Product              : {}".format(product.get("product_name")))
    print("Status               : {}".format(report["status"]))
    print("Source               : {}".format(report.get("source") or "NOT_AVAILABLE"))
    print("Variant status       : {}".format(report["variant_status"]))
    if report["manual_variants"]:
        print("Manual catalog variants (not PDP-verified):")
        for value in report["manual_variants"]:
            print("  - {}".format(value))
    if report["groups"]:
        for group in report["groups"]:
            print("\n{} [{}]".format(group["name"], group.get("identifier") or "no identifier"))
            if not group["options"]:
                print("  No options returned")
            for option in group["options"]:
                print("  - {} | stock: {}".format(
                    option.get("value") if option.get("value") is not None else "NOT_RETURNED",
                    option.get("stock") if option.get("stock") is not None else "NOT_RETURNED"
                ))
    if report["children"]:
        print("\nVARIANT CHILD PRODUCTS")
        for child in report["children"]:
            print("  - {} | {} | {} | stock: {}".format(
                child.get("product_id") or "NO_ID",
                child.get("name") or "NO_NAME",
                child.get("price_formatted") or child.get("price") or "PRICE_NOT_RETURNED",
                child.get("stock") if child.get("stock") is not None else "NOT_RETURNED"
            ))
    print("Note                 : {}".format(report["note"]))
    return 0 if report["status"] in ("VARIANT_DATA_RECEIVED", "NOT_APPLICABLE") else 2


def run_product_history(product_id, limit=20):
    product = get_product(DATA_DIR / "products.sqlite3", product_id)
    if product is None:
        print("Produk dengan ID {} tidak ditemukan.".format(product_id))
        return 2
    history = get_product_history(DATA_DIR / "products.sqlite3", product_id, limit=limit)
    print("PRODUCT SNAPSHOT HISTORY #{}".format(product_id))
    if not history:
        print("Belum ada snapshot. Jalankan product-check untuk membuat baseline.")
        return 0
    print("{:<3} {:<32} {:>14}  {:<8} {:>7} {:>7}  {}".format(
        "#", "CAPTURED AT", "PRICE", "CURRENCY", "RATING", "REVIEWS", "SOLD"
    ))
    for index, row in enumerate(history, 1):
        print("{:<3} {:<32} {:>14}  {:<8} {:>7} {:>7}  {}".format(
            index, (row.get("captured_at") or "")[:32],
            "{:,}".format(row["price"]) if row.get("price") is not None else "-",
            row.get("currency") or "-", row.get("rating") if row.get("rating") is not None else "-",
            row.get("review_count") if row.get("review_count") is not None else "-",
            row.get("sold_label") or "-"
        ))
    print("Snapshots shown      : {}".format(len(history)))
    return 0


def run_product_changes(product_id):
    product = get_product(DATA_DIR / "products.sqlite3", product_id)
    if product is None:
        print("Produk dengan ID {} tidak ditemukan.".format(product_id))
        return 2
    history = get_product_history(DATA_DIR / "products.sqlite3", product_id, limit=2)
    report = latest_changes(history)
    print("PRODUCT CHANGE REPORT #{}".format(product_id))
    if report["status"] == "BASELINE_ONLY":
        print("Status               : BASELINE_ONLY")
        print("Belum ada snapshot pembanding. Jalankan product-check lagi setelah snapshot pertama.")
        return 0
    print("Status               : {}".format(report["status"]))
    print("Previous captured    : {}".format(report["previous"].get("captured_at")))
    print("Current captured     : {}".format(report["current"].get("captured_at")))
    if not report["changes"]:
        print("Tidak ada perubahan pada field yang dipantau.")
        return 0
    for change in report["changes"]:
        line = "{}: {} -> {}".format(change["field"], change.get("before"), change.get("after"))
        if change.get("delta") is not None:
            line += " (delta {:+,}; {:+.2f}%)".format(
                change["delta"], change["delta_percent"]
            )
            line += " [{}]".format(change["direction"])
        print("- " + line)
    print("Note                 : variant prices/stocks are PDP-reported values; stock is not guaranteed sellable inventory.")
    return 0


def run_product_update(product_id, url, name, price, variants, clear_variants, availability):
    if all(value is None for value in (url, name, price, availability)) and not variants and not clear_variants:
        print("Tidak ada perubahan. Isi minimal satu opsi update.")
        return 2
    try:
        item = update_product(
            DATA_DIR / "products.sqlite3", product_id, url=url, name=name,
            price=price, variants=variants if variants else None,
            clear_variants=clear_variants, availability=availability
        )
    except (ValueError, KeyError, OSError) as exc:
        print("PRODUCT UPDATE FAILED")
        print("reason               : {}".format(exc))
        return 2
    show(item, "PRODUCT UPDATED")
    return 0


def run_product_remove(product_id, confirmed=False):
    if not confirmed:
        answer = input("Hapus produk ID {} dari katalog? [y/N]: ".format(product_id)).strip().lower()
        if answer not in ("y", "yes"):
            print("Dibatalkan.")
            return 1
    if not remove_product(DATA_DIR / "products.sqlite3", product_id):
        print("Produk dengan ID {} tidak ditemukan.".format(product_id))
        return 2
    print("PRODUCT REMOVED")
    print("product_id           : {}".format(product_id))
    return 0



def run_product_check(cookie_path, product_id):
    item = get_product(DATA_DIR / "products.sqlite3", product_id)
    if item is None:
        print("Produk dengan ID {} tidak ditemukan.".format(product_id))
        return 2
    report = probe_cookie_api(cookie_path, item["product_url"])
    metadata = report.get("product_metadata")
    show({key: value for key, value in report.items() if key != "product_metadata"},
         "CATALOG PRODUCT CHECK #{}".format(product_id))
    if report.get("status") != "API_OK" or not isinstance(metadata, dict) or not metadata.get("product_id"):
        print("Catalog not updated: PDP response did not contain usable product metadata.")
        return 2
    try:
        updated = apply_product_snapshot(DATA_DIR / "products.sqlite3", product_id, metadata)
    except (ValueError, KeyError, OSError) as exc:
        print("CATALOG UPDATE FAILED")
        print("reason               : {}".format(exc))
        return 2
    print("CATALOG SNAPSHOT SAVED")
    print("product_id           : {}".format(product_id))
    print("marketplace_id       : {}".format(updated.get("marketplace_product_id")))
    print("product_name         : {}".format(updated["product_name"]))
    print("price                : {}".format(updated["price"]))
    print("currency             : {}".format(updated.get("currency") or "NOT_RETURNED"))
    print("availability         : {}".format(updated["availability"]))
    print("stock_value          : {}".format(updated.get("stock_value") or "NOT_RETURNED"))
    print("source               : {}".format(updated["source"]))
    print("data_status          : {}".format(updated.get("data_status") or "UNKNOWN"))
    print("verified_at          : {}".format(updated.get("verified_at") or "NOT_RETURNED"))
    return 0



def run_price_check(cookie_path, product_id):
    database = DATA_DIR / "products.sqlite3"
    item = get_product(database, product_id)
    if item is None:
        print("Produk dengan ID {} tidak ditemukan.".format(product_id))
        return 2
    history = get_product_history(database, product_id, limit=1)
    previous = history[0] if history else None
    report = probe_cookie_api(cookie_path, item["product_url"])
    metadata = report.get("product_metadata")
    show({key: value for key, value in report.items() if key != "product_metadata"},
         "PRICE CHECK REQUEST #{}".format(product_id))
    if report.get("status") != "API_OK" or not isinstance(metadata, dict) or not metadata.get("product_id"):
        print("PRICE CHECK FAILED: PDP did not return usable product identity.")
        return 2
    expected_id = item.get("marketplace_product_id")
    actual_id = str(metadata.get("product_id"))
    if expected_id and str(expected_id) != actual_id:
        print("PRICE CHECK FAILED: PDP product ID does not match the catalog product.")
        print("expected_marketplace_id: {}".format(expected_id))
        print("returned_marketplace_id: {}".format(actual_id))
        return 2
    try:
        updated = apply_product_snapshot(database, product_id, metadata)
    except (ValueError, KeyError, OSError) as exc:
        print("PRICE CHECK FAILED")
        print("reason               : {}".format(exc))
        return 2
    result = evaluate_price(previous, {"price": metadata.get("price"), "currency": metadata.get("currency")})
    print("PRICE CHECK REPORT #{}".format(product_id))
    print("Product              : {}".format(updated.get("product_name")))
    print("Marketplace ID       : {}".format(actual_id))
    print("Status               : {}".format(result["status"]))
    for label, key in (("Previous price", "previous_price"), ("Current price", "current_price")):
        value = result.get(key)
        print("{:<21}: {}".format(label, "{:,}".format(value) if value is not None else "NOT_AVAILABLE"))
    print("Currency             : {}".format(result.get("current_currency") or "NOT_RETURNED"))
    if result.get("delta") is not None:
        print("Difference           : {:+,}".format(result["delta"]))
    if result.get("delta_percent") is not None:
        print("Change percent       : {:+.2f}%".format(result["delta_percent"]))
    if result.get("reason"):
        print("Reason               : {}".format(result["reason"]))
    print("Snapshot saved       : {}".format(updated.get("verified_at") or "YES"))
    print("Source               : TOKOPEDIA_PDP_READ_ONLY")
    print("Note                 : Harga PDP produk, bukan total checkout atau ongkir.")
    return 0 if result["status"] != "DATA_UNAVAILABLE" else 2


def run_stock_check(cookie_path, product_id):
    database = DATA_DIR / "products.sqlite3"
    item = get_product(database, product_id)
    if item is None:
        print("Produk dengan ID {} tidak ditemukan.".format(product_id))
        return 2
    history = get_product_history(database, product_id, limit=1)
    previous = history[0] if history else None
    report = probe_cookie_api(cookie_path, item["product_url"])
    metadata = report.get("product_metadata")
    show({key: value for key, value in report.items() if key != "product_metadata"},
         "STOCK CHECK REQUEST #{}".format(product_id))
    if report.get("status") != "API_OK" or not isinstance(metadata, dict) or not metadata.get("product_id"):
        print("STOCK CHECK FAILED: PDP did not return usable product identity.")
        return 2
    expected_id = item.get("marketplace_product_id")
    actual_id = str(metadata.get("product_id"))
    if expected_id and str(expected_id) != actual_id:
        print("STOCK CHECK FAILED: PDP product ID does not match the catalog product.")
        print("expected_marketplace_id: {}".format(expected_id))
        print("returned_marketplace_id: {}".format(actual_id))
        return 2
    try:
        updated = apply_product_snapshot(database, product_id, metadata)
    except (ValueError, KeyError, OSError) as exc:
        print("STOCK CHECK FAILED")
        print("reason               : {}".format(exc))
        return 2
    current = {
        "stock_value": None if metadata.get("stock") is None else str(metadata.get("stock")),
        "availability": {"IN_STOCK": "in_stock", "OUT_OF_STOCK": "out_of_stock"}.get(
            metadata.get("availability"), "unknown"
        ),
        "metadata_json": metadata,
    }
    result = evaluate_stock(previous, current)
    print("STOCK CHECK REPORT #{}".format(product_id))
    print("Product              : {}".format(updated.get("product_name")))
    print("Marketplace ID       : {}".format(actual_id))
    print("Status               : {}".format(result["status"]))
    product_stock = result["current"]
    print("Product stock        : {} ({})".format(
        product_stock.get("quantity") if product_stock.get("quantity") is not None else "UNKNOWN",
        product_stock.get("status")
    ))
    if result["variants"]:
        print("VARIANT STOCK")
        for identity, stock in sorted(result["variants"].items()):
            quantity = stock.get("quantity") if stock.get("quantity") is not None else "UNKNOWN"
            print("  - {} [{}] : {} ({})".format(stock.get("name"), identity, quantity, stock.get("status")))
    if result["status"] == "BASELINE_SAVED":
        print("Note                 : Baseline stok pertama berhasil disimpan.")
    elif result["status"] == "DATA_UNAVAILABLE":
        print("Note                 : PDP tidak mengembalikan data stok yang dapat diverifikasi.")
    elif result["status"] == "NO_CHANGE":
        print("No stock movement detected.")
    for change in result["changes"]:
        before = change["before"].get("quantity")
        after = change["after"].get("quantity")
        print("- {} {}: {} -> {} [{}]".format(
            change["item"], change.get("name") or "",
            before if before is not None else change["before"]["status"],
            after if after is not None else change["after"]["status"],
            change["event"]
        ))
    print("Snapshot saved       : {}".format(updated.get("verified_at") or "YES"))
    print("Source               : TOKOPEDIA_PDP_READ_ONLY")
    print("Note                 : Stok adalah observasi PDP saat diperiksa, bukan jaminan stok checkout.")
    return 0 if result["status"] != "DATA_UNAVAILABLE" else 2




def run_checkout_preflight(cookie_path, product_id, address_path=None):
    """Combine local preparation and latest saved checkout evidence; no checkout request."""
    database = DATA_DIR / "products.sqlite3"
    product = get_product(database, product_id)
    if product is None:
        print("CHECKOUT PREFLIGHT FAILED")
        print("reason               : Catalog product {} was not found.".format(product_id))
        return 2

    history = get_product_history(database, product_id, limit=1)
    latest = history[0] if history else None
    cookie_report = inspect_cookie_file(cookie_path)
    account_report = check_account_cookie(cookie_path)
    cart = latest_cart(database, product_id)
    address, address_source = _checkout_address_for_product(
        database, product_id, address_path
    )
    cost_snapshot = latest_checkout_cost_snapshot(database, product_id)
    report = evaluate_checkout_preflight(
        product, latest, cookie_report, account_report,
        cart, address, cost_snapshot,
    )

    print("UNIFIED CHECKOUT PREFLIGHT #{}".format(product_id))
    print("Product              : {}".format(product.get("product_name")))
    print("Marketplace ID       : {}".format(product.get("marketplace_product_id") or "UNKNOWN"))
    print("PDP snapshot          : {}".format((latest or {}).get("captured_at") or "NOT_AVAILABLE"))
    print("Cart record           : {}".format("LOADED" if cart else "NOT_AVAILABLE"))
    print("Address source        : {}".format(address_source))
    print("Account authentication: {}".format(account_report.get("authentication") or "UNVERIFIED"))
    print("Cost snapshot ID      : {}".format(report.get("cost_snapshot_id") or "NOT_AVAILABLE"))
    print("")
    print("[PREPARATION]")
    for name, item in report["checks"]["preparation"].items():
        print("  {:24} {}".format(name, item.get("status")))
    print("[FINAL CHECKOUT]")
    for item in report["checks"]["final_checkout"]:
        print("  {:24} {}".format(item.get("name"), item.get("status")))
    print("")
    print("Preparation status    : {}".format(report["preparation_status"]))
    print("Final checkout status : {}".format(report["final_checkout_status"]))
    print("Reconciliation delta  : {}".format(report.get("reconciliation_delta")))
    print("FINAL PREFLIGHT       : {}".format(report["status"]))
    print("Cart mutation         : {}".format(report["cart_mutation"]))
    print("Order submission      : {}".format(report["order_submission"]))
    print("Payment execution     : {}".format(report["payment_execution"]))
    print("Note                  : {}".format(report["note"]))
    return 0 if report["status"] == "READY_FOR_MANUAL_REVIEW" else 2



def run_checkout_ready(cookie_path, product_id, address_path):
    database = DATA_DIR / "products.sqlite3"
    product = get_product(database, product_id)
    if product is None:
        print("CHECKOUT READINESS FAILED")
        print("reason               : Catalog product {} was not found.".format(product_id))
        return 2

    history = get_product_history(database, product_id, limit=1)
    latest = history[0] if history else None
    cookie_report = inspect_cookie_file(cookie_path)
    account_report = check_account_cookie(cookie_path)
    cart = latest_cart(database, product_id)
    cart_status = "LOADED_FROM_DATABASE" if cart else "NOT_CONFIGURED"
    address, address_status = load_json_profile(address_path)
    report = build_readiness(product, latest, cookie_report, account_report, cart, address)

    print("CHECKOUT READINESS #{}".format(product_id))
    print("Product              : {}".format(product.get("product_name")))
    print("Marketplace ID       : {}".format(product.get("marketplace_product_id") or "UNKNOWN"))
    print("Latest PDP snapshot  : {}".format((latest or {}).get("captured_at") or "NOT_AVAILABLE"))
    print("Cart database record : {}".format(cart_status))
    print("Address profile file : {}".format(address_status))
    print("Account API status   : {}".format(account_report.get("status") or "UNKNOWN"))
    print("Authentication       : {}".format(account_report.get("authentication") or "UNVERIFIED"))
    print("")
    for name, item in report["checks"].items():
        print("{:<22}: {} — {}".format(name.replace("_", " ").title(),
                                         item["status"], item["reason"]))
    print("")
    print("Overall              : {}".format(report["status"]))
    print("Purchase action      : NOT EXECUTED")
    print("Note                 : {}".format(report["note"]))
    return 0 if report["status"] == "READY" else 2



def run_add_to_cart(cookie_path, product_id, address_path, quantity=1, variant_product_id=None):
    database = DATA_DIR / "products.sqlite3"
    product = get_product(database, product_id)
    if product is None:
        print("ADD TO CART FAILED")
        print("reason               : Catalog product {} was not found.".format(product_id))
        return 2
    address, address_status = load_json_profile(address_path)
    if address_status != "LOADED":
        print("ADD TO CART FAILED")
        print("address_profile      : {}".format(address_status))
        return 2
    cookie_report = inspect_cookie_file(cookie_path)
    if cookie_report.get("status") != "READY":
        print("ADD TO CART FAILED")
        print("cookie_file          : {}".format(cookie_report.get("status")))
        return 2
    account = check_account_cookie(cookie_path)
    if account.get("authentication") != "VALID":
        print("ADD TO CART BLOCKED")
        print("authentication      : {}".format(account.get("authentication") or "UNVERIFIED"))
        print("note                 : Account login must be confirmed before Add to Cart.")
        return 2
    try:
        result = add_product_to_cart(
            database, product, cookie_path, address, quantity,
            variant_product_id=variant_product_id, account_id=account.get("account_id")
        )
    except (AddToCartError, OSError, ValueError) as exc:
        print("ADD TO CART FAILED")
        print("reason               : {}".format(str(exc)[:240]))
        print("Cart database        : NOT UPDATED")
        print("Safety               : Jika mutation sudah terkirim, cek cart-sync sebelum add-to-cart ulang.")
        return 2
    cart = result["cart"]
    print("ADD TO CART V2")
    print("[1/3] ADD TO CART")
    print("      Mutation             : REQUEST SENT")
    print("[2/3] GET CART INFO")
    print("      Checkout Page        : VERIFIED")
    print("      Cart ID              : {}".format(cart.get("cart_id")))
    print("      Marketplace Product  : {}".format(cart.get("product_id")))
    print("      Product              : {}".format(product.get("product_name")))
    print("      Quantity             : {}".format(cart.get("quantity")))
    print("      Shop ID              : {}".format(cart.get("shop_id")))
    print("      Warehouse ID         : {}".format(cart.get("warehouse_id")))
    checkout = result.get("checkout") or {}
    print("      Variant              : {}".format(checkout.get("variant_description") or "NOT_RETURNED"))
    print("[3/3] SAVE CART")
    print("      Database             : SUCCESS")
    print("      Record ID            : {}".format(result.get("record_id")))
    print("      Verified At          : {}".format(result.get("verified_at")))
    print("      Verification         : {}".format(result.get("verification_status")))
    print("FINAL STATUS              : {}".format(result.get("status")))
    print("Checkout / payment        : NOT EXECUTED")
    return 0



def run_cart_sync(cookie_path, product_id, address_path):
    """Read an existing marketplace cart and persist it without sending AddToCart mutation."""
    database = DATA_DIR / "products.sqlite3"
    product = get_product(database, product_id)
    if product is None:
        print("CART SYNC FAILED")
        print("reason               : Catalog product {} was not found.".format(product_id))
        return 2
    address, address_status = load_json_profile(address_path)
    if address_status != "LOADED":
        print("CART SYNC FAILED")
        print("address_profile      : {}".format(address_status))
        return 2
    cookie_report = inspect_cookie_file(cookie_path)
    if cookie_report.get("status") != "READY":
        print("CART SYNC FAILED")
        print("cookie_file          : {}".format(cookie_report.get("status")))
        return 2
    account = check_account_cookie(cookie_path)
    if account.get("authentication") != "VALID":
        print("CART SYNC BLOCKED")
        print("authentication      : {}".format(account.get("authentication") or "UNVERIFIED"))
        return 2
    try:
        checkout = fetch_cart_info(
            cookie_path, address, product.get("marketplace_product_id")
        )
        cart = {
            "cart_id": checkout["cart_id"],
            "product_id": checkout["product_id"],
            "quantity": checkout["quantity"],
            "shop_id": checkout["shop_id"],
            "warehouse_id": checkout["warehouse_id"],
            "notes": "",
            "__typename": "CheckoutPageCartProductType",
        }
        saved = save_cart(
            database, product["id"], account.get("account_id"), cart,
            checkout_data=checkout
        )
    except (CheckoutPageError, OSError, ValueError) as exc:
        print("CART SYNC FAILED")
        print("reason               : {}".format(str(exc)[:240]))
        print("Add to Cart mutation : NOT EXECUTED")
        return 2
    print("CART SYNC RESULT")
    print("Product              : {}".format(product.get("product_name")))
    print("Cart ID              : {}".format(cart["cart_id"]))
    print("Marketplace Product  : {}".format(cart["product_id"]))
    print("Quantity             : {}".format(cart["quantity"]))
    print("Shop ID              : {}".format(cart["shop_id"]))
    print("Warehouse ID         : {}".format(cart["warehouse_id"]))
    print("Database record      : {}".format(saved["id"]))
    print("Verification         : {}".format(saved["verification_status"]))
    print("Add to Cart mutation : NOT EXECUTED")
    return 0



def _checkout_address_for_product(database, product_id, address_path=None):
    """Prefer the selected address captured from marketplace_checkout_page."""
    cart = latest_cart(database, product_id)
    address = cart.get("checkout_address") if isinstance(cart, dict) else None
    if isinstance(address, dict) and all(
        address.get(key) not in (None, "") for key in
        ("address_id", "district_id", "postal_code", "latitude", "longitude")
    ):
        return address, "MARKETPLACE_CHECKOUT_PAGE"
    if address_path:
        profile, status = load_json_profile(address_path)
        if status == "LOADED":
            return profile, "ADDRESS_PROFILE_FALLBACK"
    return None, "NOT_AVAILABLE"


def run_checkout_promo_debug(cookie_path, product_id, address_path=None):
    """Read-only checkout diagnostic. Do not print raw responses or credentials."""
    database = DATA_DIR / "products.sqlite3"
    product = get_product(database, product_id)
    if product is None:
        print("CHECKOUT PROMO DEBUG FAILED: product not found.")
        return 2
    address, _ = _checkout_address_for_product(database, product_id, address_path)
    if not isinstance(address, dict):
        print("CHECKOUT PROMO DEBUG FAILED: address unavailable.")
        return 2
    if inspect_cookie_file(cookie_path).get("status") != "READY":
        print("CHECKOUT PROMO DEBUG FAILED: cookie file not ready.")
        return 2
    if check_account_cookie(cookie_path).get("authentication") != "VALID":
        print("CHECKOUT PROMO DEBUG BLOCKED: authentication unverified.")
        return 2
    try:
        checkout = fetch_cart_info(cookie_path, address, product.get("marketplace_product_id"))
    except (CheckoutPageError, OSError, ValueError):
        print("CHECKOUT PROMO DEBUG FAILED: checkout lookup failed.")
        return 2
    source = checkout.get("checkout_cost_source") or {}
    response_promo = checkout.get("checkout_promo_diagnostics") or {}
    request_context = checkout.get("checkout_request_context") or {}
    request_promo = request_context.get("promo") if isinstance(request_context, dict) else {}
    request_promo = request_promo if isinstance(request_promo, dict) else {}
    request_vouchers = request_promo.get("selected_voucher_meta")
    print("CHECKOUT PROMO DEBUG")
    print("{:32} : {}".format("user_selected_voucher_flag", request_promo.get("is_user_selected_voucher", "NOT_RETURNED")))
    print("{:32} : {}".format("request_selected_voucher_count", len(request_vouchers) if isinstance(request_vouchers, list) else "NOT_RETURNED"))
    print("{:32} : {}".format("request_payment_code_present", bool(request_promo.get("attempted_promotion_payment_code"))))
    print("{:32} : {}".format("response_selected_voucher_count", response_promo.get("response_selected_voucher_count", "NOT_RETURNED")))
    for key in ("total_discount_amount", "total_shipping_discount"):
        print("{:32} : {}".format(key, response_promo.get(key, "NOT_RETURNED")))
    print("PRICE COMPONENTS")
    for i, component in enumerate(source.get("price_components") or [], 1):
        if not isinstance(component, dict):
            continue
        print("  {}: label={} final={} slashed={}".format(
            i, str(component.get("label") or "")[:100],
            component.get("final_price"), component.get("slashed_price")))
    print("Grand total                      : {}".format(source.get("observed_grand_total")))
    print("Shipping selected               : {}".format(source.get("shipping_options_selected")))
    print("Purchase protection             : {}".format(source.get("purchase_protection")))
    print("Order / payment                 : NOT EXECUTED")
    return 0


def run_checkout_cost_audit(cookie_path, product_id, address_path=None, select=None):
    """Audit checkout costs; optional payment selection updates only checkout widget state."""
    database = DATA_DIR / "products.sqlite3"
    product = get_product(database, product_id)
    if product is None:
        print("CHECKOUT COST AUDIT FAILED")
        print("reason               : Catalog product {} was not found.".format(product_id))
        return 2
    address, address_source = _checkout_address_for_product(database, product_id, address_path)
    if not isinstance(address, dict):
        print("CHECKOUT COST AUDIT FAILED")
        print("address              : NOT_AVAILABLE")
        print("note                 : Run add-to-cart/cart-sync with a valid address first, or pass --address-file.")
        return 2
    cookie_report = inspect_cookie_file(cookie_path)
    if cookie_report.get("status") != "READY":
        print("CHECKOUT COST AUDIT FAILED")
        print("cookie_file          : {}".format(cookie_report.get("status")))
        return 2
    account = check_account_cookie(cookie_path)
    if account.get("authentication") != "VALID":
        print("CHECKOUT COST AUDIT BLOCKED")
        print("authentication      : {}".format(account.get("authentication") or "UNVERIFIED"))
        return 2
    try:
        checkout = fetch_cart_info(cookie_path, address, product.get("marketplace_product_id"))
        selected_gateway = ""
        if select:
            requested = str(select).strip().upper()
            method = next((item for item in checkout.get("payment_methods") or []
                           if str(item.get("code") or "").upper() == requested), None)
            if method is None:
                raise CheckoutPageError("Gateway {} tidak tersedia pada checkout saat ini.".format(requested))
            if method.get("is_disabled"):
                raise CheckoutPageError("Gateway {} sedang dinonaktifkan.".format(requested))
            checkout = fetch_cart_info(
                cookie_path, address, product.get("marketplace_product_id"),
                selected_payment_method=method,
                checkout_request_context=checkout.get("checkout_request_context"),
            )
            selected_gateway = str(checkout.get("selected_payment_gateway") or "").upper()
            if selected_gateway != requested:
                raise CheckoutPageError(
                    "Pemilihan gateway belum terverifikasi; requested={} returned={}.".format(
                        requested, selected_gateway or "NOT_CONFIRMED"
                    )
                )
        update_cart_checkout_snapshot(database, product["id"], checkout)
        saved = save_checkout_cost_snapshot(database, product["id"], checkout)
    except (CheckoutPageError, OSError, ValueError) as exc:
        print("CHECKOUT COST AUDIT FAILED")
        print("reason               : {}".format(str(exc)[:240]))
        print("Cart mutation        : NOT EXECUTED")
        print("Order / payment      : NOT EXECUTED")
        return 2
    result = saved["calculation"]
    print("CHECKOUT COST AUDIT")
    print("Product              : {}".format(product.get("product_name")))
    print("Cart ID              : {}".format(checkout.get("cart_id") or "NOT_RETURNED"))
    print("Address source       : {}".format(address_source))
    print("Address label        : {}".format(address.get("address_name") or "SAVED CHECKOUT ADDRESS"))
    if select:
        print("Payment selected     : {} (VERIFIED)".format(selected_gateway))
    print("Snapshot ID          : {}".format(saved["id"]))
    print("Product subtotal     : {}".format(result["components"]["product_subtotal"]["amount"]))
    print("Shipping selected    : {}".format(result["components"]["shipping_selected"]["amount"]))
    print("Shipping insurance   : {}".format(result["components"]["shipping_insurance"]["amount"]))
    print("Purchase protection  : {}".format(result["components"]["purchase_protection"]["amount"]))
    print("Service fee          : {}".format(result["components"]["service_fee"]["amount"]))
    print("Gateway fee          : {}".format(result["components"]["payment_gateway_fee"]["amount"]))
    print("Observed grand total : {}".format(result["components"]["observed_grand_total"]["amount"]))
    print("Estimated total      : {}".format(result["estimated_total"]["amount"]))
    print("Estimate status      : {}".format(result["estimate_status"]))
    for label, key in (
        ("Product discount", "product_discount_observed"),
        ("Voucher observed", "aggregate_voucher_discount"),
        ("Voucher applied", "voucher_discount_applied"),
        ("Shipping discount", "aggregate_shipping_discount"),
        ("Gateway fee duplicate", "gateway_fee_duplicate_of_service_fee"),
    ):
        component = result["components"].get(key) or {}
        print("{:21}: {} ({})".format(label, component.get("amount"), component.get("status", "UNAVAILABLE")))
    print("Missing components  : {}".format(", ".join(result["missing_components"]) or "NONE"))
    print("Cart mutation        : NOT EXECUTED")
    print("Order / payment      : NOT EXECUTED")
    return 0



def run_final_checkout(cookie_path, product_id, address_path=None, select=None):
    """Build a final, read-only checkout review; never submits an order or payment."""
    database = DATA_DIR / "products.sqlite3"
    product = get_product(database, product_id)
    if product is None:
        print("FINAL CHECKOUT FAILED")
        print("reason               : Catalog product {} was not found.".format(product_id))
        return 2
    address, address_source = _checkout_address_for_product(database, product_id, address_path)
    if not isinstance(address, dict):
        print("FINAL CHECKOUT FAILED")
        print("address              : NOT_AVAILABLE")
        return 2
    cookie_report = inspect_cookie_file(cookie_path)
    if cookie_report.get("status") != "READY":
        print("FINAL CHECKOUT FAILED")
        print("cookie_file          : {}".format(cookie_report.get("status")))
        return 2
    account = check_account_cookie(cookie_path)
    if account.get("authentication") != "VALID":
        print("FINAL CHECKOUT BLOCKED")
        print("authentication      : {}".format(account.get("authentication") or "UNVERIFIED"))
        return 2
    try:
        checkout = fetch_cart_info(cookie_path, address, product.get("marketplace_product_id"))
        if select:
            requested = str(select).strip().upper()
            method = next((item for item in checkout.get("payment_methods") or []
                           if str(item.get("code") or "").upper() == requested), None)
            if method is None:
                raise CheckoutPageError("Gateway {} tidak tersedia pada checkout saat ini.".format(requested))
            if method.get("is_disabled"):
                raise CheckoutPageError("Gateway {} sedang dinonaktifkan.".format(requested))
            checkout = fetch_cart_info(
                cookie_path, address, product.get("marketplace_product_id"),
                selected_payment_method=method,
                checkout_request_context=checkout.get("checkout_request_context"),
            )
            returned = str(checkout.get("selected_payment_gateway") or "").upper()
            if returned != requested:
                raise CheckoutPageError(
                    "Pemilihan gateway belum terverifikasi; requested={} returned={}.".format(
                        requested, returned or "NOT_CONFIRMED"
                    )
                )
        update_cart_checkout_snapshot(database, product["id"], checkout)
        saved = save_checkout_cost_snapshot(database, product["id"], checkout)
    except (CheckoutPageError, OSError, ValueError) as exc:
        print("FINAL CHECKOUT FAILED")
        print("reason               : {}".format(str(exc)[:240]))
        print("Order / payment      : NOT EXECUTED")
        return 2

    result = saved["calculation"]
    review = evaluate_final_checkout(checkout, result)
    components = result.get("components") or {}
    print("FINAL CHECKOUT REVIEW")
    print("Product              : {}".format(product.get("product_name")))
    print("Cart ID              : {}".format(checkout.get("cart_id") or "NOT_RETURNED"))
    print("Quantity             : {}".format(checkout.get("quantity") or "NOT_RETURNED"))
    print("Address source       : {}".format(address_source))
    print("Address label        : {}".format(address.get("address_name") or "SAVED CHECKOUT ADDRESS"))
    print("Payment gateway      : {}".format(checkout.get("selected_payment_gateway") or "NOT_SELECTED"))
    print("Snapshot ID          : {}".format(saved["id"]))
    print("Product subtotal     : {}".format(components.get("product_subtotal", {}).get("amount")))
    print("Shipping selected    : {}".format(components.get("shipping_selected", {}).get("amount")))
    print("Shipping insurance   : {}".format(components.get("shipping_insurance", {}).get("amount")))
    print("Purchase protection  : {}".format(components.get("purchase_protection", {}).get("amount")))
    print("Service fee          : {}".format(components.get("service_fee", {}).get("amount")))
    print("Gateway fee          : {}".format(components.get("payment_gateway_fee", {}).get("amount")))
    print("Gateway fee duplicate: {}".format(components.get("gateway_fee_duplicate_of_service_fee", {}).get("status")))
    print("Voucher discount obs.: {}".format(components.get("aggregate_voucher_discount", {}).get("amount")))
    print("Voucher discount used: {}".format(components.get("voucher_discount_applied", {}).get("amount")))
    print("Shipping discount obs: {}".format(components.get("aggregate_shipping_discount", {}).get("amount")))
    print("Observed total       : {}".format(components.get("observed_grand_total", {}).get("amount")))
    print("Estimated total      : {}".format(result.get("estimated_total", {}).get("amount")))
    print("Reconciliation delta : {}".format(review.get("reconciliation_delta")))
    print("Estimate status      : {}".format(result.get("estimate_status")))
    print("Missing components   : {}".format(", ".join(result.get("missing_components") or []) or "NONE"))
    print("Checks:")
    for item in review["checks"]:
        print("  - {:24} {}".format(item["name"], item["status"]))
    print("FINAL REVIEW STATUS  : {}".format(review["status"]))
    if review.get("note"):
        print("Note                 : {}".format(review["note"]))
    print("Cart mutation        : NOT EXECUTED")
    print("Order / payment      : NOT EXECUTED")
    return 0 if review["status"] == "READY_FOR_MANUAL_REVIEW" else 2


def run_payment_methods(cookie_path, product_id, address_path=None, select=None):
    """List payment gateways or select one in checkout without placing an order."""
    database = DATA_DIR / "products.sqlite3"
    product = get_product(database, product_id)
    if product is None:
        print("PAYMENT METHODS FAILED")
        print("reason               : Catalog product {} was not found.".format(product_id))
        return 2
    address, address_source = _checkout_address_for_product(database, product_id, address_path)
    if not isinstance(address, dict):
        print("PAYMENT METHODS FAILED")
        print("address              : NOT_AVAILABLE")
        print("note                 : Run add-to-cart/cart-sync first, or pass --address-file.")
        return 2
    cookie_report = inspect_cookie_file(cookie_path)
    if cookie_report.get("status") != "READY":
        print("PAYMENT METHODS FAILED")
        print("cookie_file          : {}".format(cookie_report.get("status")))
        return 2
    account = check_account_cookie(cookie_path)
    if account.get("authentication") != "VALID":
        print("PAYMENT METHODS BLOCKED")
        print("authentication      : {}".format(account.get("authentication") or "UNVERIFIED"))
        return 2
    try:
        checkout = fetch_cart_info(cookie_path, address, product.get("marketplace_product_id"))
        selected_gateway = ""
        if select:
            requested = str(select).strip().upper()
            method = next((item for item in checkout.get("payment_methods") or []
                           if str(item.get("code") or "").upper() == requested), None)
            if method is None:
                raise CheckoutPageError("Gateway {} tidak tersedia pada checkout saat ini.".format(requested))
            if method.get("is_disabled"):
                raise CheckoutPageError("Gateway {} sedang dinonaktifkan.".format(requested))
            checkout = fetch_cart_info(
                cookie_path, address, product.get("marketplace_product_id"),
                selected_payment_method=method,
                checkout_request_context=checkout.get("checkout_request_context"),
            )
            selected_gateway = str(checkout.get("selected_payment_gateway") or "").upper()
            if selected_gateway != requested:
                raise CheckoutPageError(
                    "Pemilihan gateway belum terverifikasi; requested={} returned={}.".format(
                        requested, selected_gateway or "NOT_CONFIRMED"
                    )
                )
        update_cart_checkout_snapshot(database, product["id"], checkout)
    except (CheckoutPageError, OSError, ValueError) as exc:
        print("PAYMENT METHODS FAILED")
        print("reason               : {}".format(str(exc)[:240]))
        return 2
    methods = checkout.get("payment_methods") or []
    print("AVAILABLE PAYMENT METHODS")
    print("Product              : {}".format(product.get("product_name")))
    print("Cart ID              : {}".format(checkout.get("cart_id") or "NOT_RETURNED"))
    print("Address source       : {}".format(address_source))
    if not methods:
        print("methods              : NONE_RETURNED")
        return 2
    for method in methods:
        fee = sum(
            int(item.get("amount") or 0) for item in method.get("fee_details") or []
            if isinstance(item.get("amount"), (int, float)) and not isinstance(item.get("amount"), bool)
        )
        status = "DISABLED" if method.get("is_disabled") else "AVAILABLE"
        selected = " [PRESELECTED]" if method.get("preselect") else ""
        print("- {} ({}){} | {} | fee={}".format(
            method.get("name") or method.get("code"),
            method.get("code"), selected, status, fee
        ))
        for plan in method.get("installment_options") or []:
            print("    installment: {} | {}".format(
                plan.get("title") or plan.get("term"),
                "DISABLED" if plan.get("is_disabled") else "AVAILABLE"
            ))
    if select:
        print("Selection            : {} (VERIFIED)".format(selected_gateway))
    else:
        print("Selection            : NOT CHANGED (read-only discovery)")
    print("Order / payment      : NOT EXECUTED")
    return 0



def run_auto_order_plan(cookie_path, product_id, policy_path, address_path=None):
    """Refresh PDP and checkout evidence, then prepare (but never submit) an order."""
    database = DATA_DIR / "products.sqlite3"
    product = get_product(database, product_id)
    if product is None:
        print("AUTO-ORDER PLAN BLOCKED")
        print("reason               : Catalog product {} was not found.".format(product_id))
        return 2
    policy, policy_status = load_json_profile(policy_path)
    if policy_status != "LOADED":
        print("AUTO-ORDER PLAN BLOCKED")
        print("policy_file          : {}".format(policy_status))
        return 2

    cookie_report = inspect_cookie_file(cookie_path)
    if cookie_report.get("status") != "READY":
        print("AUTO-ORDER PLAN BLOCKED")
        print("cookie_file          : {}".format(cookie_report.get("status")))
        return 2
    account = check_account_cookie(cookie_path)
    if account.get("authentication") != "VALID":
        print("AUTO-ORDER PLAN BLOCKED")
        print("authentication       : {}".format(account.get("authentication") or "UNVERIFIED"))
        return 2

    # Refresh the PDP first; reject a response for a different marketplace item.
    pdp = probe_cookie_api(cookie_path, product["product_url"])
    metadata = pdp.get("product_metadata")
    expected_id = str(product.get("marketplace_product_id") or "")
    actual_id = str(metadata.get("product_id") or "") if isinstance(metadata, dict) else ""
    if pdp.get("status") != "API_OK" or not actual_id or (expected_id and actual_id != expected_id):
        print("AUTO-ORDER PLAN BLOCKED")
        print("PDP refresh           : FAILED_OR_IDENTITY_MISMATCH")
        print("expected product      : {}".format(expected_id or "NOT_SET"))
        print("returned product      : {}".format(actual_id or "NOT_RETURNED"))
        return 2
    fresh_price = metadata.get("price") if isinstance(metadata, dict) else None
    if isinstance(fresh_price, bool) or not isinstance(fresh_price, (int, float)) or fresh_price <= 0:
        print("AUTO-ORDER PLAN BLOCKED")
        print("PDP price             : NOT_VERIFIED")
        print("reason                : A fresh numeric PDP price is required; stale catalog price is not accepted.")
        return 2
    try:
        apply_product_snapshot(database, product_id, metadata)
    except (ValueError, KeyError, OSError) as exc:
        print("AUTO-ORDER PLAN BLOCKED")
        print("PDP snapshot          : {}".format(str(exc)[:180]))
        return 2
    product = get_product(database, product_id)
    history = get_product_history(database, product_id, limit=1)
    latest = history[0] if history else None

    address, address_source = _checkout_address_for_product(database, product_id, address_path)
    if not isinstance(address, dict):
        print("AUTO-ORDER PLAN BLOCKED")
        print("checkout address      : NOT_AVAILABLE")
        print("note                  : Run cart-sync/add-to-cart or pass --address-file.")
        return 2

    # Fetch live checkout again; do not rely on the previously saved cart/cost snapshot.
    try:
        checkout = fetch_cart_info(cookie_path, address, product.get("marketplace_product_id"))
        update_cart_checkout_snapshot(database, product["id"], checkout)
        saved_cost = save_checkout_cost_snapshot(database, product["id"], checkout)
    except (CheckoutPageError, OSError, ValueError) as exc:
        print("AUTO-ORDER PLAN BLOCKED")
        print("checkout refresh      : {}".format(str(exc)[:220]))
        print("Order submission      : NOT_EXECUTED")
        print("Payment execution     : NOT_EXECUTED (MANUAL ONLY)")
        return 2

    cost = saved_cost
    report = evaluate_auto_order_plan(
        product, latest, checkout, cost, policy, account_report=account
    )
    print("AUTONOMOUS ORDER PLAN #{}".format(product_id))
    print("Product               : {}".format(product.get("product_name")))
    print("Marketplace ID        : {}".format(product.get("marketplace_product_id") or "UNKNOWN"))
    print("Cart ID               : {}".format(checkout.get("cart_id") or "UNKNOWN"))
    print("Variant product ID    : {}".format(checkout.get("product_id") or "UNKNOWN"))
    print("Quantity              : {}".format(report.get("quantity") or "UNKNOWN"))
    print("Address source        : {}".format(address_source))
    print("Address label         : {}".format((checkout.get("checkout_address") or {}).get("address_name") or "SELECTED ADDRESS"))
    print("Payment gateway       : {}".format(checkout.get("selected_payment_gateway") or "NOT_SELECTED"))
    print("Observed total        : {}".format(report.get("observed_total") or "UNKNOWN"))
    print("Currency              : {}".format(report.get("currency") or "IDR"))
    print("Checkout snapshot     : {}".format(saved_cost.get("id") or "NOT_SAVED"))
    print("")
    for item in report["checks"]:
        print("  {:30} {}".format(item["name"], item["status"]))
        if item["status"] != "PASS":
            print("    {}".format(item["reason"]))
    print("")
    print("AUTO-ORDER PLAN       : {}".format(report["status"]))
    if report["status"] == "READY_FOR_TRANSACTION_AUTHORIZATION":
        context = checkout.get("checkout_request_context") or {}
        orders = context.get("orders") if isinstance(context, dict) else []
        shipping_ids = sorted({
            str(order.get("shipping", {}).get("tts_id"))
            for order in (orders or [])
            if isinstance(order, dict) and isinstance(order.get("shipping"), dict)
            and order["shipping"].get("tts_id")
        })
        address_data = checkout.get("checkout_address") or {}
        observed_total = report.get("observed_total")
        gateway = str(checkout.get("selected_payment_gateway") or "").strip().upper()
        if not address_data.get("address_id") or not shipping_ids or not gateway or not observed_total:
            print("Execution preparation : BLOCKED — transaction identity incomplete")
            return 2
        summary = {
            "product_id": str(product.get("marketplace_product_id")),
            "variant_product_id": (
                str(checkout.get("product_id"))
                if str(checkout.get("product_id")) != str(product.get("marketplace_product_id"))
                else None
            ),
            "cart_id": str(checkout.get("cart_id")),
            "quantity": int(checkout.get("quantity")),
            "gateway_code": gateway,
            "address_id": str(address_data.get("address_id")),
            "shipping_id": ",".join(shipping_ids),
            "total": int(observed_total),
            "currency": report.get("currency") or "IDR",
        }
        try:
            ledger = TransactionExecutor(DATA_DIR / "transaction_executions.sqlite3")
            execution = ledger.prepare(summary)
        except (ExecutionError, TypeError, ValueError) as exc:
            print("Execution preparation : BLOCKED")
            print("reason                : {}".format(str(exc)[:220]))
            return 2
        print("Execution ID          : {}".format(execution["execution_id"]))
        print("Idempotency key       : {}".format(execution["idempotency_key"]))
        print("Existing execution    : {}".format("NO" if execution["created"] else "YES"))
        print("Execution status      : {}".format(execution["status"]))
        print("Authorization phrase  : {}".format(execution["confirmation_phrase"]))
        print("Next                  : transaction-authorize {}".format(execution["execution_id"]))
    else:
        print("Execution preparation : NOT_CREATED")
    print("Order submission      : NOT_EXECUTED")
    print("Payment execution     : NOT_EXECUTED (MANUAL ONLY)")
    print("Note                  : {}".format(report["note"]))
    return 0 if report["status"] == "READY_FOR_TRANSACTION_AUTHORIZATION" else 2


def run_transaction_prepare(summary_path, ledger_path=None):
    """Create an idempotent local execution record from a reviewed checkout summary."""
    summary, status = load_json_profile(summary_path)
    if status != "LOADED":
        print("TRANSACTION PREPARE BLOCKED")
        print("summary_file         : {}".format(status))
        return 2
    ledger = TransactionExecutor(ledger_path or DATA_DIR / "transaction_executions.sqlite3")
    try:
        record = ledger.prepare(summary)
    except (ExecutionError, TypeError, ValueError) as exc:
        print("TRANSACTION PREPARE BLOCKED")
        print("reason               : {}".format(str(exc)))
        return 2
    print("TRANSACTION EXECUTION PREPARED")
    print("Execution ID         : {}".format(record["execution_id"]))
    print("Idempotency key      : {}".format(record["idempotency_key"]))
    print("Existing record      : {}".format("NO" if record["created"] else "YES"))
    print("Product ID           : {}".format(record["product_id"]))
    print("Variant product ID   : {}".format(record.get("variant_product_id") or "NONE"))
    print("Cart ID              : {}".format(record["cart_id"]))
    print("Quantity             : {}".format(record["quantity"]))
    print("Shipping selection   : {}".format(record["shipping_id"]))
    print("Payment gateway      : {}".format(record["gateway_code"]))
    print("Total                : {} {}".format(record["currency"], record["total"]))
    print("Status               : {}".format(record["status"]))
    print("Authorization phrase : {}".format(record["confirmation_phrase"]))
    print("Order submission     : NOT_EXECUTED")
    print("Payment execution    : NOT_EXECUTED (MANUAL ONLY)")
    return 0


def run_transaction_authorize(execution_id, ledger_path=None):
    ledger = TransactionExecutor(ledger_path or DATA_DIR / "transaction_executions.sqlite3")
    record = ledger.get(execution_id)
    if record is None:
        print("TRANSACTION AUTHORIZATION FAILED")
        print("reason               : Execution record not found.")
        return 2
    expected = "ORDER {} TOTAL {}".format(record["execution_id"], record["total"])
    print("TRANSACTION AUTHORIZATION")
    print("Execution ID         : {}".format(record["execution_id"]))
    print("Product ID           : {}".format(record["product_id"]))
    print("Variant product ID   : {}".format(record.get("variant_product_id") or "NONE"))
    print("Cart ID              : {}".format(record["cart_id"]))
    print("Quantity             : {}".format(record["quantity"]))
    print("Shipping selection   : {}".format(record["shipping_id"]))
    print("Total                : {} {}".format(record["currency"], record["total"]))
    print("Payment gateway      : {}".format(record["gateway_code"]))
    print("Current status       : {}".format(record["status"]))
    print("To authorize this exact transaction, type:")
    print(expected)
    supplied = input("> ")
    try:
        updated = ledger.authorize(execution_id, supplied)
    except ExecutionError as exc:
        print("AUTHORIZATION BLOCKED: {}".format(str(exc)))
        return 2
    print("Authorization        : {}".format(updated["status"]))
    print("Order submission     : NOT_EXECUTED")
    print("Payment execution    : NOT_EXECUTED (MANUAL ONLY)")
    return 0


def run_occ_capture(profile_dir=None, output_path=None, timeout_seconds=300, execution_id=None, ledger_path=None):
    """Open a persistent browser session and passively capture the user's OCC click."""
    profile_dir = profile_dir or DATA_DIR / "occ_browser_profile"
    output_path = output_path or DATA_DIR / "occ_capture.json"
    ledger = None
    if execution_id:
        ledger = TransactionExecutor(ledger_path or DATA_DIR / "transaction_executions.sqlite3")
        record = ledger.get(execution_id)
        if record is None or record.get("status") != "AUTHORIZED":
            print("OCC CAPTURE BLOCKED")
            print("reason               : Execution must exist and be AUTHORIZED.")
            return 2

    def mark_checkout_request(operation_name):
        if ledger is not None:
            ledger.mark_submission_started(execution_id)

    try:
        result = capture_checkout(
            profile_dir, output_path, timeout_seconds=timeout_seconds, headless=False,
            on_checkout_request=mark_checkout_request if ledger is not None else None,
            expected_execution=record if ledger is not None else None,
        )
    except (RuntimeError, ValueError, OSError, ExecutionError) as exc:
        print("OCC CAPTURE FAILED")
        print("reason               : {}".format(str(exc)[:240]))
        return 2
    operations = result.get("operations") or {}
    operation_name = next((
        name for name in ("checkout", "one_click_checkout")
        if (operations.get(name) or {}).get("response")
    ), None)
    observed = operations.get(operation_name) or {} if operation_name else {}
    response = observed.get("response") or {}
    payload = response.get("json") if isinstance(response, dict) else None
    first = payload[0] if isinstance(payload, list) and payload else payload
    root = (first.get("data") or {}) if isinstance(first, dict) else {}
    checkout_data = root.get(operation_name) if operation_name else None
    if isinstance(checkout_data, dict):
        header = checkout_data.get("header") or {}
        data = checkout_data.get("data") or {}
        nested = data.get("data") or {}
        parameter = nested.get("parameter") or {}
        if operation_name == "one_click_checkout":
            payment_parameter = data.get("payment_parameter") or {}
            redirect_param = payment_parameter.get("redirect_param") or {}
            form_object = redirect_param.get("form_object") or {}
            parameter = form_object.get("parameter") or {}
        print("Operation            : {}".format(operation_name))
        print("Checkout HTTP        : {}".format(response.get("http_status")))
        print("Checkout status      : {}".format(checkout_data.get("status") or "UNKNOWN"))
        print("Checkout success     : {}".format(data.get("success", "UNKNOWN")))
        print("Transaction ID       : {}".format(parameter.get("transaction_id") or "NOT_EXPORTED_OR_NOT_RETURNED"))
        print("Request ID           : {}".format(header.get("request_id") or "NOT_RETURNED"))
        print("Order verification   : NOT_VERIFIED")
        print("Important            : transaction_id is not treated as order_id.")
    print("Capture saved        : {}".format(output_path))
    print("Cookie/auth headers  : NOT_EXPORTED")
    print("Checkout validation  : {}".format(result.get("checkout_validation", {}).get("status", "NOT_CHECKED")))
    if result.get("blocked_final_mutations"):
        print("Final mutation        : BLOCKED — live checkout did not match authorization")
    print("Payment              : MANUAL ONLY")
    if execution_id and ledger is not None:
        current = ledger.get(execution_id)
        print("Execution status     : {}".format(current.get("status") if current else "NOT_FOUND"))
        print("Next                 : Verify the resulting order in Tokopedia before recording an order ID.")
    return 0 if response else 1


def run_transaction_confirm_order(execution_id, order_id, transaction_id=None, ledger_path=None):
    """Record an order ID only after the user has independently checked Tokopedia."""
    ledger = TransactionExecutor(ledger_path or DATA_DIR / "transaction_executions.sqlite3")
    record = ledger.get(execution_id)
    if record is None or record.get("status") != "SUBMISSION_UNKNOWN":
        print("ORDER CONFIRMATION BLOCKED")
        print("reason               : Execution must be SUBMISSION_UNKNOWN.")
        return 2
    expected = "CONFIRM ORDER {} {}".format(execution_id, order_id)
    print("ORDER VERIFICATION")
    print("Execution ID         : {}".format(execution_id))
    print("Order ID             : {}".format(order_id))
    print("Transaction ID       : {}".format(transaction_id or "NOT_PROVIDED"))
    print("Only continue if this order ID is visible in your Tokopedia order history.")
    print("Type exactly: {}".format(expected))
    if input("> ").strip() != expected:
        print("Order confirmation   : CANCELLED")
        return 2
    try:
        updated = ledger.mark_order_verified(execution_id, order_id, transaction_id)
    except (ExecutionError, ValueError) as exc:
        print("ORDER CONFIRMATION BLOCKED: {}".format(str(exc)))
        return 2
    print("Execution status     : {}".format(updated["status"]))
    print("Payment status        : MANUAL_PAYMENT_REQUIRED")
    print("Payment execution     : NOT_EXECUTED")
    return 0


def run_transaction_status(execution_id, ledger_path=None):
    ledger = TransactionExecutor(ledger_path or DATA_DIR / "transaction_executions.sqlite3")
    record = ledger.get(execution_id)
    if record is None:
        print("TRANSACTION STATUS")
        print("status               : NOT_FOUND")
        return 2
    for key in (
        "execution_id", "status", "product_id", "variant_product_id", "cart_id",
        "quantity", "gateway_code", "shipping_id", "total", "currency",
        "marketplace_transaction_id", "order_id", "payment_status",
        "created_at", "updated_at",
    ):
        print("{:22} : {}".format(key, record.get(key) or "NOT_AVAILABLE"))
    if record["status"] == "SUBMISSION_UNKNOWN":
        print("Retry policy          : BLOCKED — verify marketplace status first")
    return 0


def menu():
    while True:
        print("\n" + "=" * 42)
        print(" TOKOPEDIA BOT V2 - INITIALIZATION CLI")
        print("=" * 42)
        print("[1] System initialization")
        print("[2] Cookie file check")
        print("[3] Session status (offline)")
        print("[4] Parse product URL")
        print("[5] Save product details (manual)")
        print("[6] Cookie API check (read-only PDP request)")
        print("[0] Exit")
        choice = input("Select menu: ").strip()
        if choice == "1":
            run_init()
        elif choice == "2":
            run_cookie(input("Cookie file path: ").strip())
        elif choice == "3":
            run_session(input("Cookie file path: ").strip())
        elif choice == "4":
            run_product(input("Tokopedia product URL: ").strip())
        elif choice == "5":
            url = input("Tokopedia product URL: ").strip()
            name = input("Product name (manual): ").strip()
            try:
                price = int(input("Price in IDR (digits only): ").strip())
            except ValueError:
                print("Harga harus berupa angka bulat.")
                continue
            variants = [item.strip() for item in input(
                "Variants (separate with |, blank if none): "
            ).split("|") if item.strip()]
            availability = input(
                "Availability [unknown/in_stock/out_of_stock] (default unknown): "
            ).strip() or "unknown"
            run_product_init(url, name, price, variants, availability)
        elif choice == "6":
            cookie_path = input("Cookie file path: ").strip()
            product_url = input("Tokopedia product URL for read-only API probe: ").strip()
            run_cookie_api(cookie_path, product_url)
        elif choice == "0":
            return
        else:
            print("Pilihan tidak valid.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("init", help="Check local runtime prerequisites")
    cookie = sub.add_parser("cookie-check", help="Inspect a local cookie file without revealing its contents")
    cookie.add_argument("--file", default=None)
    account = sub.add_parser("cookie-account-check", help="Verify cookie login using Tokopedia Account GraphQL")
    account.add_argument("--file", required=True, help="Local Tokopedia cookie file")
    session = sub.add_parser("session-check", help="Show offline session verification status")
    session.add_argument("--file", default=None)
    cookie_api = sub.add_parser("cookie-api-check", help="Send a read-only PDP API request using a local cookie file")
    cookie_api.add_argument("--file", required=True)
    cookie_api.add_argument("--url", required=True, help="Tokopedia product URL used for the read-only PDP query")
    product = sub.add_parser("product-url", help="Parse a product URL without making a request")
    product.add_argument("url")
    product_init = sub.add_parser(
        "product-init", help="Save manually verified product details to the local catalog"
    )
    product_init.add_argument("url")
    product_init.add_argument("--name", required=True, help="Product name entered manually")
    product_init.add_argument("--price", required=True, type=int, help="Price in IDR, integer only")
    product_init.add_argument("--variant", action="append", default=[], help="Variant; repeat this option")
    product_init.add_argument(
        "--availability", choices=("unknown", "in_stock", "out_of_stock"),
        default="unknown"
    )

    product_check = sub.add_parser("product-check", help="Check a catalog product against read-only Tokopedia PDP and save its snapshot")
    product_check.add_argument("product_id", type=int)
    product_check.add_argument("--file", required=True, help="Local Tokopedia cookie file")
    price_check = sub.add_parser("price-check", help="Refresh PDP and compare latest product price with prior snapshot")
    price_check.add_argument("product_id", type=int)
    price_check.add_argument("--file", required=True, help="Local Tokopedia cookie file")
    stock_check = sub.add_parser("stock-check", help="Refresh PDP and compare product and variant stock with prior snapshot")
    stock_check.add_argument("product_id", type=int)
    stock_check.add_argument("--file", required=True, help="Local Tokopedia cookie file")
    checkout_preflight = sub.add_parser("checkout-preflight", help="Combine saved preparation and checkout evidence without marketplace mutation")
    checkout_preflight.add_argument("product_id", type=int)
    checkout_preflight.add_argument("--file", required=True, help="Local Tokopedia cookie file")
    checkout_preflight.add_argument("--address-file", help="Optional fallback AddressProfile.json")
    checkout_ready = sub.add_parser("checkout-ready", help="Assess local checkout preparation; does not place an order")
    checkout_ready.add_argument("product_id", type=int)
    checkout_ready.add_argument("--file", required=True, help="Local Tokopedia cookie file")
    checkout_ready.add_argument("--address-file", required=True, help="Path to the local AddressProfile.json profile")
    add_cart = sub.add_parser("add-to-cart", help="Explicitly add a catalog product to the marketplace cart")
    add_cart.add_argument("product_id", type=int)
    add_cart.add_argument("--file", required=True, help="Local Tokopedia cookie file")
    add_cart.add_argument("--address-file", required=True, help="Path to AddressProfile.json")
    add_cart.add_argument("--quantity", type=int, default=1)
    add_cart.add_argument("--variant-product-id", help="Verified child product ID from the PDP variant list")
    cart_sync = sub.add_parser("cart-sync", help="Read an existing marketplace cart and save it without adding a product")
    cart_sync.add_argument("product_id", type=int)
    cart_sync.add_argument("--file", required=True, help="Local Tokopedia cookie file")
    cart_sync.add_argument("--address-file", required=True, help="Path to AddressProfile.json")
    promo_debug = sub.add_parser("checkout-promo-debug", help="Inspect privacy-safe checkout promotion and cost metadata")
    promo_debug.add_argument("product_id", type=int)
    promo_debug.add_argument("--file", required=True)
    promo_debug.add_argument("--address-file")
    cost_audit = sub.add_parser("checkout-cost-audit", help="Capture a read-only checkout cost snapshot; does not place an order")
    cost_audit.add_argument("product_id", type=int)
    cost_audit.add_argument("--file", required=True, help="Local Tokopedia cookie file")
    cost_audit.add_argument("--address-file", help="Optional fallback AddressProfile.json; checkout-captured address is preferred")
    cost_audit.add_argument("--select", help="Select a currently available payment gateway, e.g. BRIVA; does not place an order")
    auto_order_plan = sub.add_parser("auto-order-plan", help="Evaluate autonomous order policy; does not submit an order or pay")
    auto_order_plan.add_argument("product_id", type=int)
    auto_order_plan.add_argument("--file", required=True, help="Local Tokopedia cookie file")
    auto_order_plan.add_argument("--policy-file", required=True, help="JSON policy with product/total caps, quantity cap, and evidence freshness")
    auto_order_plan.add_argument("--address-file", help="Optional fallback AddressProfile.json; saved checkout address is preferred")
    transaction_prepare = sub.add_parser("transaction-prepare", help="Create an idempotent local transaction record from a reviewed JSON summary; does not submit")
    transaction_prepare.add_argument("--summary-file", required=True, help="Local sanitized final transaction summary JSON")
    transaction_prepare.add_argument("--ledger-file", help="Optional local SQLite execution ledger path")
    transaction_authorize = sub.add_parser("transaction-authorize", help="Explicitly authorize one exact prepared transaction")
    transaction_authorize.add_argument("execution_id")
    transaction_authorize.add_argument("--ledger-file", help="Optional local SQLite execution ledger path")
    transaction_status = sub.add_parser("transaction-status", help="Inspect a local transaction execution record")
    transaction_status.add_argument("execution_id")
    transaction_status.add_argument("--ledger-file", help="Optional local SQLite execution ledger path")
    transaction_confirm = sub.add_parser("transaction-confirm-order", help="Record a manually verified Tokopedia order ID after an observed checkout submission")
    transaction_confirm.add_argument("execution_id")
    transaction_confirm.add_argument("--order-id", required=True)
    transaction_confirm.add_argument("--transaction-id")
    transaction_confirm.add_argument("--ledger-file", help="Optional local SQLite execution ledger path")
    occ_capture = sub.add_parser("occ-capture", help="Open a persistent logged-in browser; manually click checkout while V2 captures sanitized OCC traffic and stops")
    occ_capture.add_argument("--profile-dir", help="Local persistent Playwright browser profile")
    occ_capture.add_argument("--output", help="Local sanitized OCC capture output JSON")
    occ_capture.add_argument("--timeout", type=int, default=300, help="Maximum wait for the checkout response")
    occ_capture.add_argument("--execution-id", help="Optional AUTHORIZED execution; marks SUBMISSION_UNKNOWN when checkout mutation is observed")
    occ_capture.add_argument("--ledger-file", help="Optional local SQLite execution ledger path")
    final_checkout = sub.add_parser("final-checkout", help="Build a read-only final checkout review; never places an order or pays")
    final_checkout.add_argument("product_id", type=int)
    final_checkout.add_argument("--file", required=True, help="Local Tokopedia cookie file")
    final_checkout.add_argument("--address-file", help="Optional fallback AddressProfile.json")
    final_checkout.add_argument("--select", help="Select and verify an available payment gateway before review")
    payment_methods = sub.add_parser("payment-methods", help="List live checkout payment gateways and fees without selecting or paying")
    payment_methods.add_argument("product_id", type=int)
    payment_methods.add_argument("--file", required=True, help="Local Tokopedia cookie file")
    payment_methods.add_argument("--address-file", help="Optional fallback AddressProfile.json")
    payment_methods.add_argument("--select", help="Select a currently available payment gateway, e.g. BRIVA; does not place an order")
    product_priority = sub.add_parser("product-priority", help="Rank catalog products using explainable PDP signals")
    product_priority.add_argument("--limit", type=int, default=20, help="Maximum ranked products (default: 20)")
    product_variants = sub.add_parser("product-variants", help="Inspect saved PDP variant groups, options, and child products")
    product_variants.add_argument("product_id", type=int)
    product_history = sub.add_parser("product-history", help="Show append-only PDP snapshot history")
    product_history.add_argument("product_id", type=int)
    product_history.add_argument("--limit", type=int, default=20)
    product_changes = sub.add_parser("product-changes", help="Compare the two latest PDP snapshots")
    product_changes.add_argument("product_id", type=int)
    product_list = sub.add_parser("product-list", help="List products in the local catalog")
    product_show = sub.add_parser("product-show", help="Show one catalog product by local ID")
    product_show.add_argument("product_id", type=int)
    product_update = sub.add_parser("product-update", help="Update a local catalog product")
    product_update.add_argument("product_id", type=int)
    product_update.add_argument("--url")
    product_update.add_argument("--name")
    product_update.add_argument("--price", type=int)
    product_update.add_argument("--variant", action="append", default=[])
    product_update.add_argument("--clear-variants", action="store_true")
    product_update.add_argument("--availability", choices=("unknown", "in_stock", "out_of_stock"))
    product_remove = sub.add_parser("product-remove", help="Remove a product from the local catalog")
    product_remove.add_argument("product_id", type=int)
    product_remove.add_argument("--yes", action="store_true", help="Skip confirmation")
    args = parser.parse_args()
    if args.command is None:
        menu()
    elif args.command == "init":
        return run_init()
    elif args.command == "cookie-check":
        return run_cookie(args.file)
    elif args.command == "cookie-account-check":
        return run_account_check(args.file)
    elif args.command == "session-check":
        return run_session(args.file)
    elif args.command == "cookie-api-check":
        return run_cookie_api(args.file, args.url)
    elif args.command == "product-url":
        return run_product(args.url)
    elif args.command == "product-init":
        return run_product_init(
            args.url, args.name, args.price, args.variant, args.availability
        )

    elif args.command == "product-check":
        return run_product_check(args.file, args.product_id)
    elif args.command == "price-check":
        return run_price_check(args.file, args.product_id)
    elif args.command == "stock-check":
        return run_stock_check(args.file, args.product_id)
    elif args.command == "checkout-preflight":
        return run_checkout_preflight(args.file, args.product_id, args.address_file)
    elif args.command == "checkout-ready":
        return run_checkout_ready(args.file, args.product_id, args.address_file)
    elif args.command == "add-to-cart":
        return run_add_to_cart(args.file, args.product_id, args.address_file,
                               args.quantity, args.variant_product_id)
    elif args.command == "cart-sync":
        return run_cart_sync(args.file, args.product_id, args.address_file)
    elif args.command == "checkout-promo-debug":
        return run_checkout_promo_debug(args.file, args.product_id, args.address_file)
    elif args.command == "checkout-cost-audit":
        return run_checkout_cost_audit(args.file, args.product_id, args.address_file, args.select)
    elif args.command == "payment-methods":
        return run_payment_methods(args.file, args.product_id, args.address_file, args.select)
    elif args.command == "auto-order-plan":
        return run_auto_order_plan(args.file, args.product_id, args.policy_file, args.address_file)
    elif args.command == "transaction-prepare":
        return run_transaction_prepare(args.summary_file, args.ledger_file)
    elif args.command == "transaction-authorize":
        return run_transaction_authorize(args.execution_id, args.ledger_file)
    elif args.command == "transaction-status":
        return run_transaction_status(args.execution_id, args.ledger_file)
    elif args.command == "transaction-confirm-order":
        return run_transaction_confirm_order(args.execution_id, args.order_id, args.transaction_id, args.ledger_file)
    elif args.command == "occ-capture":
        return run_occ_capture(args.profile_dir, args.output, args.timeout, args.execution_id, args.ledger_file)
    elif args.command == "final-checkout":
        return run_final_checkout(args.file, args.product_id, args.address_file, args.select)
    elif args.command == "product-priority":
        return run_product_priority(max(0, args.limit))
    elif args.command == "product-variants":
        return run_product_variants(args.product_id)
    elif args.command == "product-history":
        return run_product_history(args.product_id, max(0, args.limit))
    elif args.command == "product-changes":
        return run_product_changes(args.product_id)
    elif args.command == "product-list":
        return run_product_list()
    elif args.command == "product-show":
        return run_product_show(args.product_id)
    elif args.command == "product-update":
        return run_product_update(
            args.product_id, args.url, args.name, args.price, args.variant,
            args.clear_variants, args.availability
        )
    elif args.command == "product-remove":
        return run_product_remove(args.product_id, args.yes)


if __name__ == "__main__":
    raise SystemExit(main() or 0)
