"""Explainable, read-only product prioritization for the local catalog."""
import math
import re
from datetime import datetime, timezone


WEIGHTS = {
    "rating": 25.0,
    "reviews": 20.0,
    "sold": 20.0,
    "freshness": 20.0,
    "data_quality": 15.0,
}


def _number(value):
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().lower().replace(",", ".")
    if not text:
        return None
    match = re.search(r"(\d+(?:\.\d+)?)\s*(rb|ribu|k|jt|juta)?", text)
    if not match:
        return None
    amount = float(match.group(1))
    suffix = match.group(2)
    return amount * (1_000_000 if suffix in ("jt", "juta") else 1000 if suffix in ("rb", "ribu", "k") else 1)


def _freshness_score(value, now):
    if not value:
        return None
    try:
        verified = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if verified.tzinfo is None:
            verified = verified.replace(tzinfo=timezone.utc)
        age_hours = max(0.0, (now - verified.astimezone(timezone.utc)).total_seconds() / 3600)
        return 100.0 * math.exp(-age_hours / 72.0)
    except (TypeError, ValueError, OverflowError):
        return None


def score_product(product, now=None):
    """Return a 0-100 score and reasons; unavailable signals are not fabricated."""
    now = now or datetime.now(timezone.utc)
    signals = {}
    reasons = []

    rating = _number(product.get("rating"))
    if rating is not None and 0 <= rating <= 5:
        signals["rating"] = rating / 5.0 * 100.0
        reasons.append("rating {:.1f}/5".format(rating))

    reviews = _number(product.get("review_count"))
    if reviews is not None and reviews >= 0:
        signals["reviews"] = min(100.0, math.log1p(reviews) / math.log1p(500) * 100.0)
        reasons.append("{} reviews".format(int(reviews)))

    sold = _number(product.get("sold_label"))
    if sold is not None and sold >= 0:
        signals["sold"] = min(100.0, math.log1p(sold) / math.log1p(5000) * 100.0)
        reasons.append("{} sold (parsed label)".format(int(sold)))

    freshness = _freshness_score(product.get("verified_at"), now)
    if freshness is not None:
        signals["freshness"] = freshness
        reasons.append("PDP verified recently")

    completeness_fields = (
        "marketplace_product_id", "shop_name", "category", "currency",
        "rating", "review_count", "sold_label", "verified_at",
    )
    present = sum(product.get(key) not in (None, "") for key in completeness_fields)
    if product.get("source") == "TOKOPEDIA_PDP_READ_ONLY":
        signals["data_quality"] = present / len(completeness_fields) * 100.0
        reasons.append("PDP data completeness {}/{}".format(present, len(completeness_fields)))

    if not signals:
        score = 0.0
    else:
        weight_total = sum(WEIGHTS[key] for key in signals)
        score = sum(signals[key] * WEIGHTS[key] for key in signals) / weight_total

    if score >= 75:
        priority = "HIGH"
    elif score >= 50:
        priority = "MEDIUM"
    else:
        priority = "LOW"

    return {
        "product_id": product.get("id"),
        "product_name": product.get("product_name") or "Unnamed product",
        "score": round(score, 2),
        "priority": priority,
        "signals_used": list(signals),
        "reasons": reasons or ["No usable PDP signals; score is not evidence of product quality."],
    }


def rank_products(products, limit=None, now=None):
    ranked = [score_product(item, now=now) for item in products]
    ranked.sort(key=lambda item: (-item["score"], item["product_id"] or 0))
    return ranked if limit is None else ranked[:max(0, limit)]
