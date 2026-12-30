"""Read-only final checkout readiness and reconciliation checks."""


def evaluate_final_checkout(checkout, calculation):
    """Evaluate whether the latest checkout snapshot is internally complete.

    This is a review gate only. It does not authorize or perform order submission.
    """
    checkout = checkout if isinstance(checkout, dict) else {}
    calculation = calculation if isinstance(calculation, dict) else {}
    components = calculation.get("components") or {}
    address = checkout.get("checkout_address")
    context = checkout.get("checkout_request_context") or {}
    orders = context.get("orders") if isinstance(context, dict) else []
    gateway = str(checkout.get("selected_payment_gateway") or "").strip()

    def amount(name):
        item = components.get(name)
        return item.get("amount") if isinstance(item, dict) else None

    checks = [
        {"name": "cart_identity", "status": "PASS" if all(
            checkout.get(key) not in (None, "") for key in
            ("cart_id", "product_id", "quantity", "shop_id", "warehouse_id")
        ) else "BLOCKED"},
        {"name": "checkout_address", "status": "PASS" if isinstance(address, dict) and all(
            address.get(key) not in (None, "") for key in
            ("address_id", "district_id", "postal_code")
        ) else "BLOCKED"},
        {"name": "shipping_selection", "status": "PASS" if isinstance(orders, list) and bool(orders)
         and all(isinstance(order, dict) and order.get("shipping", {}).get("tts_id")
                 for order in orders) else "BLOCKED"},
        {"name": "payment_gateway", "status": "PASS" if gateway else "BLOCKED"},
        {"name": "cost_estimate", "status": "PASS" if calculation.get("estimate_status") == "COMPLETE"
         and amount("product_subtotal") is not None else "BLOCKED"},
        {"name": "observed_grand_total", "status": "PASS" if amount("observed_grand_total") is not None
         else "BLOCKED"},
    ]
    estimated = (calculation.get("estimated_total") or {}).get("amount")
    observed = amount("observed_grand_total")
    delta = observed - estimated if observed is not None and estimated is not None else None
    if delta is None:
        reconciliation = "UNKNOWN"
    elif delta == 0:
        reconciliation = "PASS"
    else:
        reconciliation = "REVIEW_REQUIRED"
    checks.append({"name": "total_reconciliation", "status": reconciliation})

    blocked = any(item["status"] == "BLOCKED" for item in checks)
    mismatch = reconciliation == "REVIEW_REQUIRED"
    if blocked:
        status = "BLOCKED"
        note = "Lengkapi komponen checkout yang belum tersedia sebelum final review."
    elif mismatch:
        status = "REVIEW_REQUIRED"
        note = (
            "Observed total dan estimasi belum cocok. Periksa diskon/voucher dan cakupan "
            "setiap komponen; selisih tidak dialokasikan otomatis."
        )
    elif reconciliation == "UNKNOWN":
        status = "BLOCKED"
        note = "Total belum dapat direkonsiliasi karena ada nilai yang tidak tersedia."
    else:
        status = "READY_FOR_MANUAL_REVIEW"
        note = "Snapshot konsisten untuk pemeriksaan manual; tidak ada order atau pembayaran yang dijalankan."

    return {
        "status": status,
        "checks": checks,
        "reconciliation_delta": delta,
        "note": note,
        "order_submission": "NOT_EXECUTED",
        "payment_execution": "NOT_EXECUTED",
    }
