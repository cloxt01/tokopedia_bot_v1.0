"""Change detection for append-only, read-only PDP snapshots."""


def compare_snapshots(previous, current):
    """Describe observable field changes between two consecutive PDP snapshots."""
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
