"""Unified, local-first checkout preflight gate.

This combines existing preparation checks with the latest saved checkout and
cost-audit snapshots. It performs no marketplace mutation or checkout request.
"""
from .final_review import evaluate_final_checkout
from .preparation import build_readiness


def evaluate_checkout_preflight(
    product, latest_snapshot, cookie_report, account_report,
    cart, address, cost_snapshot,
):
    """Combine preparation and final-review evidence into one conservative gate."""
    preparation = build_readiness(
        product, latest_snapshot, cookie_report, account_report, cart, address
    )
    checks = {
        "preparation": preparation.get("checks", {}),
        "final_checkout": [],
    }

    if not isinstance(cost_snapshot, dict):
        checks["final_checkout"].append({
            "name": "checkout_cost_snapshot", "status": "BLOCKED",
            "reason": "No saved checkout cost snapshot is available.",
        })
        final_review = None
    else:
        checkout = cart if isinstance(cart, dict) else {}
        calculation = cost_snapshot.get("calculation")
        final_review = evaluate_final_checkout(checkout, calculation)
        checks["final_checkout"] = [
            dict(item) for item in final_review.get("checks", [])
        ]

    preparation_blocked = preparation.get("status") != "READY"
    final_status = final_review.get("status") if final_review else "BLOCKED"
    if preparation_blocked or final_status == "BLOCKED":
        status = "BLOCKED"
    elif final_status == "REVIEW_REQUIRED":
        status = "REVIEW_REQUIRED"
    elif final_status == "READY_FOR_MANUAL_REVIEW":
        status = "READY_FOR_MANUAL_REVIEW"
    else:
        status = "BLOCKED"

    blocking = list(preparation.get("blocking_checks") or [])
    if final_review is None:
        blocking.append("checkout_cost_snapshot")
    elif final_status == "BLOCKED":
        blocking.extend(
            "final_checkout." + item["name"]
            for item in final_review.get("checks", [])
            if item.get("status") == "BLOCKED"
        )

    return {
        "status": status,
        "checks": checks,
        "blocking_checks": blocking,
        "preparation_status": preparation.get("status"),
        "final_checkout_status": final_status,
        "reconciliation_delta": (
            final_review.get("reconciliation_delta") if final_review else None
        ),
        "cost_snapshot_id": cost_snapshot.get("id") if isinstance(cost_snapshot, dict) else None,
        "note": (
            "Menggabungkan bukti lokal terakhir; bukan jaminan stok atau harga tetap tersedia. "
            "Tidak ada cart mutation, order submission, atau pembayaran."
        ),
        "cart_mutation": "NOT_EXECUTED",
        "order_submission": "NOT_EXECUTED",
        "payment_execution": "NOT_EXECUTED",
    }
