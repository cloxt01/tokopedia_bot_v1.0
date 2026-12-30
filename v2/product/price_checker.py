"""Price-only comparison for read-only Tokopedia PDP snapshots."""


def evaluate_price(previous, current):
    """Classify the latest observed PDP price against the prior snapshot."""
    if not isinstance(current, dict):
        return {"status": "DATA_UNAVAILABLE", "reason": "Current PDP snapshot is unavailable."}
    current_price = current.get("price")
    current_currency = current.get("currency")
    if isinstance(current_price, bool) or not isinstance(current_price, (int, float)) or current_price <= 0:
        return {"status": "DATA_UNAVAILABLE", "reason": "PDP did not return a valid numeric product price.",
                "current_price": current_price, "current_currency": current_currency}
    if not isinstance(previous, dict):
        return {"status": "BASELINE_SAVED", "previous_price": None, "current_price": current_price,
                "previous_currency": None, "current_currency": current_currency}
    previous_price = previous.get("price")
    previous_currency = previous.get("currency")
    if isinstance(previous_price, bool) or not isinstance(previous_price, (int, float)) or previous_price <= 0:
        return {"status": "BASELINE_SAVED", "previous_price": previous_price, "current_price": current_price,
                "previous_currency": previous_currency, "current_currency": current_currency}
    if previous_currency != current_currency and (previous_currency or current_currency):
        return {"status": "CURRENCY_CHANGED", "previous_price": previous_price, "current_price": current_price,
                "previous_currency": previous_currency, "current_currency": current_currency}
    delta = current_price - previous_price
    status = "NO_CHANGE" if delta == 0 else ("PRICE_UP" if delta > 0 else "PRICE_DOWN")
    result = {"status": status, "previous_price": previous_price, "current_price": current_price,
              "previous_currency": previous_currency, "current_currency": current_currency, "delta": delta}
    if previous_currency and current_currency and previous_currency == current_currency:
        result["delta_percent"] = round(delta / previous_price * 100.0, 2)
    return result
