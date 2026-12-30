"""Conservative, read-only checkout cost calculations.

Amounts not explicitly observed remain None. The module never submits orders.
"""
from decimal import Decimal, InvalidOperation


def _amount(value):
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float, Decimal)):
        try:
            number = Decimal(str(value))
        except InvalidOperation:
            return None
        if number.is_finite() and number >= 0 and number == number.to_integral_value():
            return int(number)
        return None
    if isinstance(value, str):
        raw = value.strip()
        if not raw:
            return None
        digits = "".join(char for char in raw if char.isdigit())
        if not digits:
            return None
        try:
            return int(digits)
        except ValueError:
            return None
    return None


def _observed(value):
    amount = _amount(value)
    return {"amount": amount, "status": "OBSERVED" if amount is not None else "UNAVAILABLE"}


def _normalize_label(value):
    return " ".join(str(value or "").strip().lower().split())


def calculate_checkout_cost(source):
    """Calculate checkout totals while avoiding known fee/discount double counts."""
    source = source if isinstance(source, dict) else {}
    quantity = source.get("quantity")
    if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
        quantity = None

    unit = _amount(source.get("unit_price"))
    original = _amount(source.get("original_unit_price"))
    subtotal = unit * quantity if unit is not None and quantity is not None else None
    product_discount = (
        (original - unit) * quantity
        if original is not None and unit is not None and quantity is not None and original > unit
        else (0 if original is not None and unit is not None and quantity is not None else None)
    )

    selected_shipping = source.get("shipping_options_selected")
    if not isinstance(selected_shipping, list):
        selected_shipping = []
        shipping_available = False
    else:
        shipping_available = bool(selected_shipping)
    shipping_total = 0
    insurance_total = 0
    shipping_discount_total = 0
    insurance_complete = True
    for option in selected_shipping:
        if not isinstance(option, dict):
            shipping_available = False
            continue
        sale = _amount(option.get("sale_price"))
        normal = _amount(option.get("normal_price"))
        chosen = sale if sale is not None else normal
        if chosen is None:
            shipping_available = False
        else:
            shipping_total += chosen
        if sale is not None and normal is not None and normal > sale:
            shipping_discount_total += normal - sale
        insurance = option.get("insurance")
        if isinstance(insurance, dict):
            if insurance.get("is_selected") is True:
                fee = _amount(insurance.get("price"))
                if fee is None:
                    insurance_complete = False
                else:
                    insurance_total += fee
            elif insurance.get("is_selected") is not False:
                insurance_complete = False
        else:
            insurance_complete = False

    protection = source.get("purchase_protection")
    if isinstance(protection, dict) and protection.get("is_selected") is True:
        protection_fee = _amount(protection.get("protection_price"))
    elif isinstance(protection, dict) and protection.get("is_selected") is False:
        protection_fee = 0
    else:
        protection_fee = None

    service_fee = None
    service_components = []
    service_lines = []
    for component in source.get("price_components") or []:
        if not isinstance(component, dict):
            continue
        label = str(component.get("label") or "")
        normalized = _normalize_label(label)
        if ("layanan" in normalized or "service fee" in normalized
                or "biaya administrasi" in normalized or "biaya jasa aplikasi" in normalized):
            amount = _amount(component.get("final_price"))
            if amount is not None:
                service_components.append(amount)
                service_lines.append({"label": label, "amount": amount, "normalized_label": normalized})
    if service_components:
        service_fee = sum(service_components)

    selected_gateway = source.get("selected_payment_gateway")
    selected_gateway = selected_gateway if isinstance(selected_gateway, dict) else None
    gateway_fee = _amount(selected_gateway.get("fee")) if selected_gateway else None
    gateway_fee_details = selected_gateway.get("fee_details") if selected_gateway else []
    gateway_fee_details = gateway_fee_details if isinstance(gateway_fee_details, list) else []
    gateway_fee_lines = [
        {"label": str(item.get("title") or ""),
         "amount": _amount(item.get("amount")),
         "normalized_label": _normalize_label(item.get("title"))}
        for item in gateway_fee_details if isinstance(item, dict)
    ]
    duplicate_gateway_fee = bool(
        gateway_fee_lines and service_lines and any(
            line["amount"] is not None and line["amount"] == service["amount"]
            and line["normalized_label"] and line["normalized_label"] == service["normalized_label"]
            for line in gateway_fee_lines for service in service_lines
        )
    )

    promo = source.get("promo_observations")
    promo = promo if isinstance(promo, dict) else {}
    voucher_discount = _amount(promo.get("total_discount_amount"))
    # Do not subtract aggregate voucher discount if an item-level markdown
    # already accounts for a product discount; its scope may overlap.
    voucher_discount_applied = (
        voucher_discount if voucher_discount is not None and product_discount == 0 else 0
    )

    components = {
        "product_subtotal": _observed(subtotal),
        "product_discount_observed": _observed(product_discount),
        "shipping_selected": _observed(shipping_total if shipping_available else None),
        "shipping_discount_observed": _observed(shipping_discount_total if shipping_available else None),
        "shipping_insurance": _observed(insurance_total if insurance_complete and shipping_available else None),
        "purchase_protection": _observed(protection_fee),
        "service_fee": _observed(service_fee),
        "payment_gateway_fee": _observed(gateway_fee),
        "gateway_fee_duplicate_of_service_fee": {
            "amount": gateway_fee if duplicate_gateway_fee else 0,
            "status": "DETECTED" if duplicate_gateway_fee else "NOT_DETECTED",
        },
        "voucher_discount_applied": _observed(voucher_discount_applied),
        "observed_grand_total": _observed(source.get("observed_grand_total")),
        "aggregate_voucher_discount": _observed(voucher_discount),
        "aggregate_shipping_discount": _observed(promo.get("total_shipping_discount")),
    }

    required = ["product_subtotal", "shipping_selected", "shipping_insurance",
                "purchase_protection", "service_fee"]
    if selected_gateway:
        required.append("payment_gateway_fee")
    missing = [name for name in required if components[name]["amount"] is None]
    estimated_total = None
    if not missing:
        # unit_price is the current checkout/PDP price. When original_unit_price
        # is higher, the markdown is already reflected in product_subtotal;
        # retain it as an observation, but never subtract it a second time.
        estimated_total = (
            components["product_subtotal"]["amount"]
            + components["shipping_selected"]["amount"]
            + components["shipping_insurance"]["amount"]
            + components["purchase_protection"]["amount"]
            + components["service_fee"]["amount"]
            + (components["payment_gateway_fee"]["amount"] or 0)
            - (components["gateway_fee_duplicate_of_service_fee"]["amount"] or 0)
            - (components["voucher_discount_applied"]["amount"] or 0)
        )
    return {
        "currency": source.get("currency") or "IDR",
        "components": components,
        "estimated_total": _observed(estimated_total),
        "estimate_status": "COMPLETE" if not missing else "PARTIAL",
        "missing_components": missing,
        "discount_policy": (
            "unit_price is the current price and already reflects item markdown; product markdown is informational. "
            "Aggregate voucher discount is applied only when no item-level markdown exists. Selected shipping "
            "sale_price already reflects shipping discount; aggregate shipping discount is informational."
        ),
        "payment_policy": (
            "Gateway fee is included unless an identical fee label and amount are already present "
            "in checkout service-fee components."
        ),
        "grand_total_policy": "API grand_total is stored as an observation and used only for reconciliation.",
    }
