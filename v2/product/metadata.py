"""Normalize read-only Tokopedia PDP fields into a safe CLI report."""
from datetime import datetime, timezone


def extract_product_metadata(payload, product_url=None):
    first = payload[0] if isinstance(payload, list) and payload else payload
    data = first.get("data", {}) if isinstance(first, dict) else {}
    layout = data.get("pdpGetLayout", {}) if isinstance(data, dict) else {}
    basic = layout.get("basicInfo", {}) if isinstance(layout, dict) else {}
    layout_name = layout.get("name")
    result = {
        "product_name": layout_name if layout_name and layout_name.lower() not in {
            "default layout", "default"
        } else None,
        "product_id": basic.get("id"),
        "shop_id": basic.get("shopID"),
        "shop_name": basic.get("shopName"),
        "product_url": product_url or basic.get("url"),
        "category": None,
        "price": None,
        "currency": None,
        "price_formatted": None,
        "discount_percent": None,
        "stock": None,
        "stock_wording": None,
        "variants": [],
        "variant_children": [],
        "variant_status": "UNKNOWN",
        "component_diagnostics": [],
        "rating": None,
        "review_count": None,
        "sold_label": None,
        "availability": "UNKNOWN",
        "source": "TOKOPEDIA_PDP_READ_ONLY",
        "verified_at": datetime.now(timezone.utc).isoformat(),
        "data_status": "IDENTITY_ONLY",
    }
    category = basic.get("category")
    if isinstance(category, dict):
        result["category"] = category.get("title") or category.get("name")
    stats = basic.get("stats")
    if isinstance(stats, dict):
        result["rating"] = stats.get("rating")
        result["review_count"] = stats.get("countReview")
    tx_stats = basic.get("txStats")
    if isinstance(tx_stats, dict):
        result["sold_label"] = tx_stats.get("itemSoldFmt")

    components = layout.get("components", [])
    result["layout_keys"] = sorted(str(key) for key in layout.keys()) if isinstance(layout, dict) else []
    result["layout_component_count"] = len(components) if isinstance(components, list) else None
    if isinstance(components, list):
        for component in components:
            if not isinstance(component, dict):
                continue
            raw_block = component.get("data")
            if isinstance(raw_block, dict):
                blocks = [raw_block]
            elif isinstance(raw_block, list):
                blocks = [item for item in raw_block if isinstance(item, dict)]
            else:
                blocks = []
            result["component_diagnostics"].append({
                "component": component.get("name"),
                "type": component.get("type"),
                "data_type": type(raw_block).__name__,
                "data_fields": sorted({str(key) for item in blocks for key in item.keys()}),
                "data_length": len(raw_block) if isinstance(raw_block, (list, tuple)) else None,
                "data_item_types": sorted(set(type(item).__name__ for item in raw_block))[:5] if isinstance(raw_block, (list, tuple)) else [],
                "data_item_fields": sorted({str(key) for item in blocks for key in item.keys()}),
            })
            for block in blocks:
                # Tokopedia places the actual product title in ProductHighlight data.name.
                block_name = block.get("name")
                if isinstance(block_name, str) and block_name.strip() and not result["product_name"]:
                    result["product_name"] = block_name.strip()
                price = block.get("price")
                stock = block.get("stock")
                if component.get("name") == "product_content":
                    def safe_fields(value, allowed):
                        if not isinstance(value, dict):
                            return {"type": type(value).__name__}
                        return {
                            key: value.get(key)
                            for key in allowed
                            if isinstance(value.get(key), (str, int, float, bool))
                            or value.get(key) is None
                        }
                    result.setdefault("price_stock_diagnostics", []).append({
                        "price": safe_fields(
                            price, ("value", "currency", "priceFmt", "slashPriceFmt",
                                    "discPercentage")
                        ),
                        "stock": safe_fields(
                            stock, ("useStock", "value", "stockWording")
                        ),
                    })
                if isinstance(price, dict) and result["price"] is None:
                    result["price"] = price.get("value")
                    result["currency"] = price.get("currency")
                    result["price_formatted"] = price.get("priceFmt")
                    currency = result["currency"]
                    if (currency is None or str(currency).strip().upper() in ("", "UNKNOWN", "N/A")) and isinstance(result["price_formatted"], str):
                        if result["price_formatted"].strip().startswith("Rp"):
                            result["currency"] = "IDR"
                    result["discount_percent"] = price.get("discPercentage")
                stock = block.get("stock")
                if isinstance(stock, dict):
                    result["stock"] = stock.get("value")
                    result["stock_wording"] = stock.get("stockWording")
                    stock_value = stock.get("value")
                    if stock.get("useStock") is True:
                        try:
                            numeric_stock = float(stock_value) if isinstance(stock_value, (int, float, str)) and str(stock_value).strip() else None
                        except (TypeError, ValueError):
                            numeric_stock = None
                        if numeric_stock is not None:
                            result["availability"] = "IN_STOCK" if numeric_stock > 0 else "OUT_OF_STOCK"
                variants = block.get("variants")
                variant_info = block.get("variant")
                if isinstance(variant_info, dict) and variant_info.get("isVariant") is False:
                    result["variant_status"] = "NOT_APPLICABLE"
                elif isinstance(variants, list):
                    result["variant_status"] = "RETURNED"
                    for variant in variants:
                        if not isinstance(variant, dict):
                            continue
                        options = variant.get("option", [])
                        if not isinstance(options, list):
                            options = []
                        result["variants"].append({
                            "name": variant.get("name"),
                            "identifier": variant.get("identifier"),
                            "options": [
                                {"value": option.get("value"), "stock": option.get("stock")}
                                for option in options if isinstance(option, dict)
                            ],
                        })
                children = block.get("children")
                if isinstance(children, list):
                    for child in children:
                        if isinstance(child, dict):
                            result["variant_children"].append({
                                "product_id": child.get("productID"),
                                "name": child.get("productName"),
                                "option_name": child.get("optionName"),
                                "price": child.get("price"),
                                "price_formatted": child.get("priceFmt"),
                                "stock": child.get("stock"),
                            })

    has_identity = all(result.get(key) not in (None, "") for key in (
        "product_id", "shop_name"
    ))
    has_name = bool(result.get("product_name"))
    has_price = result.get("price") is not None
    if has_identity and has_name and has_price:
        result["data_status"] = "METADATA_RECEIVED"
    elif has_identity and has_name:
        result["data_status"] = "METADATA_PARTIAL"
    elif has_identity:
        result["data_status"] = "IDENTITY_ONLY"
    else:
        result["data_status"] = "INCOMPLETE"
    return result
