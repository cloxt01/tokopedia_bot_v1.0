"""Change detection for append-only, read-only PDP snapshots."""
import json


def _snapshot_metadata(snapshot):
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


def _variant_identity(child, index):
    product_id = child.get("product_id")
    if product_id not in (None, ""):
        return str(product_id)
    option = child.get("option_name")
    if isinstance(option, (list, dict)):
        option = json.dumps(option, ensure_ascii=False, sort_keys=True)
    return str(option or child.get("name") or "index-{}".format(index))


def _variant_values(snapshot):
    metadata = _snapshot_metadata(snapshot)
    children = metadata.get("variant_children")
    if not isinstance(children, list):
        return {}
    result = {}
    for index, child in enumerate(children):
        if not isinstance(child, dict):
            continue
        identity = _variant_identity(child, index)
        stock = child.get("stock")
        if isinstance(stock, dict):
            stock_value = stock.get("stock")
            buyable = stock.get("isBuyable")
        else:
            stock_value = stock
            buyable = None
        result[identity] = {
            "name": child.get("name"),
            "option_name": child.get("option_name"),
            "price": child.get("price"),
            "stock": stock_value,
            "is_buyable": buyable,
        }
    return result


def _variant_changes(previous, current):
    old_variants = _variant_values(previous)
    new_variants = _variant_values(current)
    changes = []
    for identity in sorted(set(old_variants) | set(new_variants)):
        before = old_variants.get(identity)
        after = new_variants.get(identity)
        if before is None or after is None:
            changes.append({
                "field": "variant[{}].presence".format(identity),
                "before": before is not None,
                "after": after is not None,
                "kind": "CHANGED",
            })
            continue
        for field in ("price", "stock", "is_buyable"):
            old_value, new_value = before.get(field), after.get(field)
            if old_value != new_value and (old_value is not None or new_value is not None):
                change = {
                    "field": "variant[{}].{}".format(identity, field),
                    "before": old_value,
                    "after": new_value,
                    "kind": "CHANGED",
                }
                if (field == "price" and isinstance(old_value, (int, float))
                        and not isinstance(old_value, bool)
                        and isinstance(new_value, (int, float))
                        and not isinstance(new_value, bool)):
                    change["delta"] = new_value - old_value
                    change["direction"] = "UP" if new_value > old_value else "DOWN"
                changes.append(change)
    return changes


def compare_snapshots(previous, current):
    """Compare product-level fields and PDP-returned variant child fields."""
    changes = []
    if previous is None or current is None:
        return changes

    old_currency = previous.get("currency")
    new_currency = current.get("currency")
    old_price = previous.get("price")
    new_price = current.get("price")
    if old_currency != new_currency and (old_currency or new_currency):
        changes.append({
            "field": "currency", "before": old_currency,
            "after": new_currency, "kind": "CHANGED",
        })
    if old_price != new_price and (old_price is not None or new_price is not None):
        change = {
            "field": "price", "before": old_price, "after": new_price,
            "kind": "CHANGED",
        }
        if (isinstance(old_price, (int, float)) and not isinstance(old_price, bool)
                and isinstance(new_price, (int, float)) and not isinstance(new_price, bool)
                and old_price > 0 and old_currency == new_currency):
            delta = new_price - old_price
            change["delta"] = delta
            change["delta_percent"] = round(delta / old_price * 100.0, 2)
            change["direction"] = "UP" if delta > 0 else "DOWN"
        changes.append(change)

    fields = ("rating", "review_count", "sold_label", "availability", "stock_value")
    for field in fields:
        before, after = previous.get(field), current.get(field)
        if before != after and (before is not None or after is not None):
            changes.append({
                "field": field, "before": before,
                "after": after, "kind": "CHANGED",
            })
    changes.extend(_variant_changes(previous, current))
    return changes


def latest_changes(history):
    """History may be newest-first; compare the two newest distinct captures."""
    if len(history) < 2:
        return {
            "status": "BASELINE_ONLY",
            "previous": None,
            "current": history[0] if history else None,
            "changes": [],
        }
    ordered = sorted(history, key=lambda row: (row.get("captured_at") or "", row.get("id") or 0))
    previous, current = ordered[-2], ordered[-1]
    changes = compare_snapshots(previous, current)
    return {
        "status": "CHANGES_DETECTED" if changes else "NO_CHANGE",
        "previous": previous,
        "current": current,
        "changes": changes,
    }
