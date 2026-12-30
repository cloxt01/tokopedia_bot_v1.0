"""Normalize read-only Tokopedia PDP fields into a safe CLI report."""
from datetime import datetime, timezone


def extract_product_metadata(payload, product_url=None):
    first = payload[0] if isinstance(payload, list) and payload else payload
    data = first.get("data", {}) if isinstance(first, dict) else {}
    layout = data.get("pdpGetLayout", {}) if isinstance(data, dict) else {}
    basic = layout.get("basicInfo", {}) if isinstance(layout, dict) else {}
    result = {
        "product_name": layout.get("name"),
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
        "rating": None,
        "review_count": None,
        "sold_label": None,
        "availability": "UNKNOWN",
        "source": "TOKOPEDIA_PDP_READ_ONLY",
        "verified_at": datetime.now(timezone.utc).isoformat(),
        "data_status": "PARTIAL",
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
    if isinstance(components, list):
        for component in components:
            if not isinstance(component, dict):
                continue
            block = component.get("data")
            if not isinstance(block, dict):
                continue
            price = block.get("price")
            if isinstance(price, dict) and result["price"] is None:
                result["price"] = price.get("value")
                result["currency"] = price.get("currency")
                result["price_formatted"] = price.get("priceFmt")
                result["discount_percent"] = price.get("discPercentage")
            stock = block.get("stock")
            if isinstance(stock, dict):
                result["stock"] = stock.get("value")
                result["stock_wording"] = stock.get("stockWording")
                if stock.get("useStock") is True and isinstance(stock.get("value"), (int, float)):
                    result["availability"] = "IN_STOCK" if stock["value"] > 0 else "OUT_OF_STOCK"
            variants = block.get("variants")
            if isinstance(variants, list):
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
    required = ("product_name", "product_id", "shop_name")
    if all(result.get(key) not in (None, "") for key in required):
        result["data_status"] = "METADATA_RECEIVED"
    return result
