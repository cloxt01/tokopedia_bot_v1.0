"""Autonomous order policy gate.

Builds a deterministic execution plan from fresh, verified evidence. This module
never submits an order, performs payment, handles OTP/PIN, or retries mutations.
"""
from datetime import datetime, timezone


def _positive_int(value):
    if isinstance(value, bool):
        return None
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 and str(number) == str(value).strip() else None


def _timestamp(value):
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def evaluate_auto_order_plan(
    product, latest_snapshot, checkout, cost_snapshot, policy,
    account_report=None, now=None,
):
    """Return PASS/BLOCKED checks for a prospective order; no side effects.

    Required policy keys: max_product_price, max_total, max_quantity,
    max_evidence_age_seconds. Optional keys: expected_variant_product_id.
    """
    product = product if isinstance(product, dict) else {}
    snapshot = latest_snapshot if isinstance(latest_snapshot, dict) else {}
    checkout = checkout if isinstance(checkout, dict) else {}
    cost_snapshot = cost_snapshot if isinstance(cost_snapshot, dict) else {}
    calculation = cost_snapshot.get("calculation")
    calculation = calculation if isinstance(calculation, dict) else {}
    components = calculation.get("components")
    components = components if isinstance(components, dict) else {}
    policy = policy if isinstance(policy, dict) else {}
    account_report = account_report if isinstance(account_report, dict) else {}
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)

    checks = []

    def add(name, passed, reason):
        checks.append({"name": name, "status": "PASS" if passed else "BLOCKED",
                       "reason": reason})

    product_id = str(product.get("marketplace_product_id") or "")
    cart_product_id = str(checkout.get("product_id") or "")
    expected_variant = str(policy.get("expected_variant_product_id") or "")
    identity_ok = bool(product_id and cart_product_id and (
        cart_product_id == product_id or
        (expected_variant and cart_product_id == expected_variant)
    ))
    add("product_identity", identity_ok,
        "Cart product matches the catalog product or explicitly configured variant."
        if identity_ok else "Cart product identity does not match the configured product/variant.")

    quantity = _positive_int(checkout.get("quantity"))
    max_quantity = _positive_int(policy.get("max_quantity"))
    add("quantity_limit", bool(quantity and max_quantity and quantity <= max_quantity),
        "Quantity is a positive integer within the configured cap."
        if quantity and max_quantity and quantity <= max_quantity
        else "Quantity or max_quantity is invalid, or the quantity cap is exceeded.")

    stock = snapshot.get("stock_value")
    stock_count = _positive_int(stock)
    availability = str(snapshot.get("availability") or "").lower()
    stock_ok = (stock_count is not None and quantity is not None and stock_count >= quantity) or (
        availability in ("in_stock", "available") and stock_count is None
    )
    add("stock", stock_ok,
        "Latest PDP observation indicates enough stock."
        if stock_ok else "Stock is unavailable, insufficient, or not verifiable.")

    price = _positive_int(snapshot.get("price"))
    price_cap = _positive_int(policy.get("max_product_price"))
    add("product_price_cap", bool(price and price_cap and price <= price_cap),
        "Latest product price is within the configured cap."
        if price and price_cap and price <= price_cap
        else "Product price or configured price cap is missing/invalid, or the cap is exceeded.")

    observed = (components.get("observed_grand_total") or {}).get("amount")
    estimated = (calculation.get("estimated_total") or {}).get("amount")
    total_cap = _positive_int(policy.get("max_total"))
    total_ok = (
        isinstance(observed, int) and not isinstance(observed, bool) and observed > 0
        and isinstance(estimated, int) and not isinstance(estimated, bool)
        and observed == estimated and total_cap is not None and observed <= total_cap
        and calculation.get("estimate_status") == "COMPLETE"
    )
    add("total_cap_and_reconciliation", total_ok,
        "Observed and estimated totals match and remain within the configured cap."
        if total_ok else "Checkout total blocked: status={}, estimated={}, observed={}, cap={}, missing={}.".format(
            calculation.get("estimate_status"), estimated, observed, total_cap,
            ",".join(calculation.get("missing_components") or []) or "NONE"))

    # Explicit no-voucher policy: never authorize a checkout with a selected
    # voucher or an observed aggregate promotion. Automatic discounts may also
    # trigger this conservative gate; do not invent an undiscounted total.
    strategy = policy.get("voucher_strategy")
    if strategy is not None:
        context = checkout.get("checkout_request_context") or {}
        promo = context.get("promo") if isinstance(context, dict) else None
        promo = promo if isinstance(promo, dict) else {}
        vouchers = promo.get("selected_voucher_meta")
        aggregate = components.get("aggregate_voucher_discount") or {}
        discount = aggregate.get("amount") if isinstance(aggregate, dict) else None
        shipping_promo = components.get("aggregate_shipping_discount") or {}
        shipping_discount = shipping_promo.get("amount") if isinstance(shipping_promo, dict) else None
        no_voucher = (
            strategy == "none" and isinstance(vouchers, list) and not vouchers
            and promo.get("is_user_selected_voucher") is False
            and not promo.get("attempted_promotion_payment_code")
            and discount == 0 and shipping_discount == 0
        )
        reasons = []
        if strategy != "none":
            reasons.append("unsupported strategy: " + str(strategy))
        if not isinstance(vouchers, list):
            reasons.append("selected voucher metadata unavailable")
        elif vouchers:
            reasons.append("selected voucher present")
        if promo.get("is_user_selected_voucher") is not False:
            reasons.append("voucher selection state unknown or selected")
        if promo.get("attempted_promotion_payment_code"):
            reasons.append("promotion payment code present")
        if discount is None:
            reasons.append("aggregate voucher discount unavailable")
        elif discount != 0:
            reasons.append("aggregate voucher discount: {}".format(discount))
        if shipping_discount is None:
            reasons.append("aggregate shipping discount unavailable")
        elif shipping_discount != 0:
            reasons.append("aggregate shipping discount: {}".format(shipping_discount))
        add("voucher_policy", no_voucher,
            "No selected voucher or aggregate promotion observed."
            if no_voucher else "; ".join(reasons) or "No-promotion evidence contradictory.")

    max_age = _positive_int(policy.get("max_evidence_age_seconds"))
    captured = _timestamp(snapshot.get("captured_at") or snapshot.get("verified_at"))
    age = (now - captured).total_seconds() if captured else None
    freshness_ok = bool(max_age and age is not None and 0 <= age <= max_age)
    add("evidence_freshness", freshness_ok,
        "PDP evidence is within the configured freshness window."
        if freshness_ok else "PDP evidence timestamp is missing, future-dated, or stale.")

    address = checkout.get("checkout_address")
    address_ok = isinstance(address, dict) and all(
        address.get(key) not in (None, "") for key in ("address_id", "district_id", "postal_code")
    )
    add("shipping_address", address_ok,
        "A selected checkout address is present." if address_ok else
        "Selected checkout address is incomplete.")

    context = checkout.get("checkout_request_context") or {}
    orders = context.get("orders") if isinstance(context, dict) else None
    shipping_ok = isinstance(orders, list) and bool(orders) and all(
        isinstance(order, dict) and isinstance(order.get("shipping"), dict)
        and order["shipping"].get("tts_id") for order in orders
    )
    add("shipping_selection", shipping_ok,
        "A shipping service is selected for every checkout order."
        if shipping_ok else "Shipping selection is missing or incomplete.")

    gateway = str(checkout.get("selected_payment_gateway") or "").strip()
    add("payment_method", bool(gateway),
        "A payment method is selected." if gateway else "No payment method is selected.")

    auth_ok = account_report.get("authentication") == "VALID"
    add("account_authentication", auth_ok,
        "Marketplace account session is authenticated." if auth_ok else
        "Marketplace account authentication is not verified.")

    blocked = [item["name"] for item in checks if item["status"] != "PASS"]
    return {
        "status": "BLOCKED" if blocked else "READY_FOR_TRANSACTION_AUTHORIZATION",
        "checks": checks,
        "blocking_checks": blocked,
        "product_id": product_id or None,
        "cart_id": checkout.get("cart_id"),
        "quantity": quantity,
        "observed_total": observed,
        "currency": calculation.get("currency") or "IDR",
        "order_submission": "NOT_EXECUTED",
        "payment_execution": "NOT_EXECUTED",
        "note": (
            "Plan only. A READY result is not an order authorization; a separate "
            "transaction-specific authorization is required before purchase submission."
        ),
    }
