"""Read-only variant inspection for saved Tokopedia PDP snapshots."""
import json


def inspect_product_variants(product):
    """Build a variant report from a catalog product without making network calls."""
    if not isinstance(product, dict):
        return {"status": "PRODUCT_NOT_FOUND", "source": None, "variant_status": "UNKNOWN",
                "manual_variants": [], "groups": [], "children": []}

    manual = product.get("variants") or []
    raw_snapshot = product.get("pdp_snapshot_json")
    if not raw_snapshot:
        return {
            "status": "PDP_NOT_CHECKED",
            "source": "MANUAL" if manual else None,
            "variant_status": "UNKNOWN",
            "manual_variants": manual,
            "groups": [],
            "children": [],
            "note": "Belum ada snapshot PDP; varian manual bukan hasil verifikasi Tokopedia."
        }

    try:
        metadata = json.loads(raw_snapshot) if isinstance(raw_snapshot, str) else raw_snapshot
    except (TypeError, ValueError):
        metadata = None
    if not isinstance(metadata, dict):
        return {
            "status": "SNAPSHOT_INVALID", "source": "TOKOPEDIA_PDP_READ_ONLY",
            "variant_status": "UNKNOWN", "manual_variants": manual,
            "groups": [], "children": [],
            "note": "Snapshot PDP tidak dapat dibaca; jalankan product-check ulang."
        }

    variant_status = metadata.get("variant_status") or "UNKNOWN"
    raw_groups = metadata.get("variants")
    groups = []
    if isinstance(raw_groups, list):
        for group in raw_groups:
            if not isinstance(group, dict):
                continue
            options = group.get("options")
            clean_options = []
            if isinstance(options, list):
                for option in options:
                    if isinstance(option, dict):
                        clean_options.append({
                            "value": option.get("value"),
                            "stock": option.get("stock")
                        })
            groups.append({
                "name": group.get("name") or "Unnamed variant",
                "identifier": group.get("identifier"),
                "options": clean_options
            })

    children = []
    raw_children = metadata.get("variant_children")
    if isinstance(raw_children, list):
        for child in raw_children:
            if isinstance(child, dict):
                children.append({
                    "product_id": child.get("product_id"),
                    "name": child.get("name"),
                    "option_name": child.get("option_name"),
                    "price": child.get("price"),
                    "price_formatted": child.get("price_formatted"),
                    "stock": child.get("stock")
                })

    return {
        "status": "VARIANT_DATA_RECEIVED" if variant_status == "RETURNED"
                  else "NOT_APPLICABLE" if variant_status == "NOT_APPLICABLE"
                  else "VARIANT_DATA_UNKNOWN",
        "source": metadata.get("source") or "TOKOPEDIA_PDP_READ_ONLY",
        "variant_status": variant_status,
        "manual_variants": manual,
        "groups": groups,
        "children": children,
        "note": "Opsi dan stok hanya ditampilkan jika dikembalikan oleh PDP; nilai kosong tidak disimpulkan."
    }
