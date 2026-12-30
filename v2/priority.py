"""Rank manually entered purchase plans; no marketplace access."""
import argparse
import json
from pathlib import Path
from readiness import evaluate


def rank(plans):
    if not isinstance(plans, list) or any(not isinstance(p, dict) for p in plans):
        raise ValueError("Input harus berupa daftar objek")
    for plan in plans:
        priority = plan.get("priority")
        if type(priority) is not int or not 1 <= priority <= 5:
            raise ValueError("priority harus bilangan bulat 1-5")
    results = [{"plan": p, "issues": evaluate(p)} for p in plans]
    return sorted(results, key=lambda r: (bool(r["issues"]), r["plan"]["priority"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    args = parser.parse_args()
    try:
        result = rank(json.loads(args.file.read_text(encoding="utf-8")))
    except (OSError, ValueError) as exc:
        parser.exit(2, f"Error: {exc}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
