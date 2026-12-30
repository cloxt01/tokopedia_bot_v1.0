"""Read-only stock comparison for product and PDP-returned variant snapshots."""
import json


def _metadata(snapshot):
    raw = snapshot.get("metadata_json")
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        try:
            value = json.loads(raw)
            return value if isinstance(value, dict) else {}
        except (TypeError, ValueError):
            return {}
    return {}


def _quantity(value):
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, dict):
        value = value.get("stock", value.get("value"))
    if isinstance(value, str):
        value = value.strip()
        if not value:
            return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number < 0 or not number.is_integer():
        return None
    return int(number)


def _observation(value, buyable=None, availability=None):
    quantity = _quantity(value)
    if quantity is not None:
        status = "IN_STOCK" if quantity > 0 else "OUT_OF_STOCK"
    elif buyable is True:
        status = "IN_STOCK"
    elif buyable is False:
        status = "OUT_OF_STOCK"
    elif availability in ("in_stock", "IN_STOCK"):
        status = "IN_STOCK"
    elif availability in ("out_of_stock", "OUT_OF_STOCK"):
        status = "OUT_OF_STOCK"
    else:
        status = "UNKNOWN"
    return {"quantity": quantity, "status": status}


def _variant_observations(snapshot):
    metadata = _metadata(snapshot)
    children = metadata.get("variant_children")
    if not isinstance(children, list):
        children = []
    result = {}
    for index, child in enumerate(children):
        if not isinstance(child, dict):
            continue
        identity = child.get("product_id")
        if identity in (None, ""):
            identity = child.get("option_name") or child.get("name") or "index-{}".format(index)
        identity = str(identity)
        stock = child.get("stock")
        buyable = stock.get("isBuyable") if isinstance(stock, dict) else None
        quantity_source = stock.get("stock", stock.get("value")) if isinstance(stock, dict) else stock
        result[identity] = {
            "name": child.get("name") or child.get("option_name") or identity,
            **_observation(quantity_source, buyable=buyable),
        }
    # Some PDP responses expose option stock but omit child product records.
    if not result:
        groups = metadata.get("variants")
        if isinstance(groups, list):
            for group_index, group in enumerate(groups):
                if not isinstance(group, dict):
                    continue
                group_name = group.get("identifier") or group.get("name") or str(group_index)
                options = group.get("options")
                if not isinstance(options, list):
                    continue
                for option_index, option in enumerate(options):
                    if not isinstance(option, dict):
                        continue
                    value = option.get("value")
                    if value is None:
                        continue
                    identity = "option:{}:{}".format(group_name, value)
                    result[identity] = {
                        "name": "{} / {}".format(group.get("name") or "Variant", value),
                        **_observation(option.get("stock")),
                    }
    return result


def _event(before, after):
    old_status, new_status = before["status"], after["status"]
    old_qty, new_qty = before["quantity"], after["quantity"]
    if old_status == "IN_STOCK" and new_status == "OUT_OF_STOCK":
        return "OUT_OF_STOCK"
    if old_status == "OUT_OF_STOCK" and new_status == "IN_STOCK":
        return "BACK_IN_STOCK"
    if old_qty is not None and new_qty is not None:
        if new_qty > old_qty:
            return "STOCK_UP"
        if new_qty < old_qty:
            return "STOCK_DOWN"
    return None


def evaluate_stock(previous, current):
    """Compare only stock values explicitly returned by PDP; unknown is never guessed."""
    current_meta = _metadata(current) if current else {}
    current_stock = current.get("stock_value") if current else None
    if current_stock is None:
        current_stock = current_meta.get("stock")
    current_availability = current.get("availability") if current else None
    current_observation = _observation(current_stock, availability=current_availability)
    current_variants = _variant_observations(current or {})
    has_current = (current_observation["status"] != "UNKNOWN"
                   or any(item["status"] != "UNKNOWN" or item["quantity"] is not None
                          for item in current_variants.values()))
    if not has_current:
        return {"status": "DATA_UNAVAILABLE", "changes": [],
                "current": current_observation, "variants": current_variants}
    if previous is None:
        return {"status": "BASELINE_SAVED", "changes": [],
                "current": current_observation, "variants": current_variants}

    old_stock = previous.get("stock_value")
    old_meta = _metadata(previous)
    if old_stock is None:
        old_stock = old_meta.get("stock")
    old_observation = _observation(old_stock, availability=previous.get("availability"))
    changes = []
    event = _event(old_observation, current_observation)
    if event:
        changes.append({"item": "product", "name": "Product", "event": event,
                        "before": old_observation, "after": current_observation})

    old_variants = _variant_observations(previous)
    previous_has_stock = (old_observation["status"] != "UNKNOWN"
                          or any(item["status"] != "UNKNOWN" or item["quantity"] is not None
                                 for item in old_variants.values()))
    if not previous_has_stock:
        return {"status": "BASELINE_SAVED", "changes": [],
                "previous": old_observation, "current": current_observation,
                "variants": current_variants}
    for identity in sorted(set(old_variants) & set(current_variants)):
        before, after = old_variants[identity], current_variants[identity]
        event = _event(before, after)
        if event:
            changes.append({"item": "variant", "identity": identity,
                            "name": after["name"], "event": event,
                            "before": before, "after": after})
    return {"status": "STOCK_CHANGED" if changes else "NO_CHANGE",
            "changes": changes, "previous": old_observation,
            "current": current_observation, "variants": current_variants}
