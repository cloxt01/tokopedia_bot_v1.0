"""Local reminders for manually maintained plans."""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path


def due(plans, now):
    if now.tzinfo is None:
        raise ValueError("Waktu harus memiliki zona waktu")
    if not isinstance(plans, list):
        raise ValueError("Input harus berupa daftar")
    result = []
    for plan in plans:
        if not isinstance(plan, dict):
            raise ValueError("Rencana harus berupa objek")
        try:
            when = datetime.fromisoformat(plan["schedule"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("Jadwal tidak valid") from exc
        if when.tzinfo is None:
            raise ValueError("Jadwal harus memiliki zona waktu")
        if when <= now:
            result.append(plan)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    args = parser.parse_args()
    try:
        plans = json.loads(args.file.read_text(encoding="utf-8"))
        result = due(plans, datetime.now(timezone.utc))
    except (OSError, ValueError) as exc:
        parser.exit(2, f"Error: {exc}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
