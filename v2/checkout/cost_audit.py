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


def calculate_checkout_cost(source):
    """Calculate transparent components from normalized checkout API observations.

    Aggregate voucher totals are recorded but deliberately not subtracted because
    their scope can overlap product and shipping discounts. Payment gateway fees
    are never included unless a future verified selected-payment contract exists.
    """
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
    for component in source.get("price_components") or []:
        if not isinstance(component, dict):
            continue
        label = str(component.get("label") or "").lower()
        if "layanan" in label or "service fee" in label or "biaya administrasi" in label:
            amount = _amount(component.get("final_price"))
            if amount is not None:
                service_components.append(amount)
    if service_components:
        service_fee = sum(service_components)

    selected_gateway = source.get("selected_payment_gateway")
    selected_gateway = selected_gateway if isinstance(selected_gateway, dict) else None
    gateway_fee = _amount(selected_gateway.get("fee")) if selected_gateway else None

    components = {
        "product_subtotal": _observed(subtotal),
        "product_discount_observed": _observed(product_discount),
        "shipping_selected": _observed(shipping_total if shipping_available else None),
        "shipping_discount_observed": _observed(shipping_discount_total if shipping_available else None),
        "shipping_insurance": _observed(insurance_total if insurance_complete and shipping_available else None),
        "purchase_protection": _observed(protection_fee),
        "service_fee": _observed(service_fee),
        "payment_gateway_fee": _observed(gateway_fee),
        "observed_grand_total": _observed(source.get("observed_grand_total")),
        "aggregate_voucher_discount": _observed(
            (source.get("promo_observations") or {}).get("total_discount_amount")
            if isinstance(source.get("promo_observations"), dict) else None
        ),
        "aggregate_shipping_discount": _observed(
            (source.get("promo_observations") or {}).get("total_shipping_discount")
            if isinstance(source.get("promo_observations"), dict) else None
        ),
    }

    required = ["product_subtotal", "shipping_selected", "shipping_insurance",
                "purchase_protection", "service_fee"]
    if selected_gateway:
        required.append("payment_gateway_fee")
    missing = [name for name in required if components[name]["amount"] is None]
    estimated_total = None
    if not missing:
        estimated_total = (
            components["product_subtotal"]["amount"]
            - (components["product_discount_observed"]["amount"] or 0)
            + components["shipping_selected"]["amount"]
            + components["shipping_insurance"]["amount"]
            + components["purchase_protection"]["amount"]
            + components["service_fee"]["amount"]
            + (components["payment_gateway_fee"]["amount"] or 0)
        )
    return {
        "currency": source.get("currency") or "IDR",
        "components": components,
        "estimated_total": _observed(estimated_total),
        "estimate_status": "COMPLETE" if not missing else "PARTIAL",
        "missing_components": missing,
        "discount_policy": "Aggregate voucher totals are observations only; not subtracted to prevent overlap.",
        "payment_policy": (
            "Selected gateway and fee are included from checkout response."
            if selected_gateway and gateway_fee is not None
            else "Payment gateway fee excluded because no verified selected gateway fee is available."
        ),
        "grand_total_policy": "API grand_total is stored as an observation, not treated as a payable final amount.",
    }
