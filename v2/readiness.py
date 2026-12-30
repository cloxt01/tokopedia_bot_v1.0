"""Local purchase planning only; no marketplace requests or checkout."""
import argparse
import json
from datetime import datetime
from pathlib import Path


def evaluate(plan):
    """Return issues for a manually maintained purchase plan."""
    issues = []
    if not isinstance(plan.get("product"), str) or not plan["product"].strip():
        issues.append("Nama produk belum diisi")
    if not isinstance(plan.get("variant"), str) or not plan["variant"].strip():
        issues.append("Varian belum dipilih")
    for field in ("price", "budget", "balance"):
        value = plan.get(field)
        if type(value) is not int or value < 0:
            issues.append(f"{field} harus bilangan bulat non-negatif")
    if all(type(plan.get(k)) is int and plan[k] >= 0 for k in ("price", "budget", "balance")):
        if plan["price"] > plan["budget"]:
            issues.append("Harga melebihi anggaran")
        if plan["price"] > plan["balance"]:
            issues.append("Saldo tidak mencukupi")
    for field in ("address_ready", "payment_ready"):
        if plan.get(field) is not True:
            issues.append(f"{field} belum dikonfirmasi")
    try:
        schedule = datetime.fromisoformat(plan["schedule"])
        if schedule.tzinfo is None:
            raise ValueError("timezone required")
    except (KeyError, TypeError, ValueError):
        issues.append("Jadwal harus ISO 8601 dengan zona waktu")
    return issues


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path, help="File JSON rencana pembelian")
    args = parser.parse_args()
    try:
        plan = json.loads(args.plan.read_text(encoding="utf-8"))
        if not isinstance(plan, dict):
            raise ValueError("Rencana harus berupa objek JSON")
        issues = evaluate(plan)
    except (OSError, ValueError) as exc:
        parser.exit(2, f"Error: {exc}\n")
    print(json.dumps({"ready": not issues, "issues": issues}, ensure_ascii=False, indent=2))
    return int(bool(issues))


if __name__ == "__main__":
    raise SystemExit(main())
