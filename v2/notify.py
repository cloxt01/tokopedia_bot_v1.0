"""Send opt-in reminders for local plans via Telegram Bot API."""
import argparse
import json
import os
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timezone, timedelta
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError
from dashboard import connect
from reminder import due


WIB = timezone(timedelta(hours=7))


def pending(now):
    with closing(connect()) as db:
        db.execute("CREATE TABLE IF NOT EXISTS reminders (plan_id INTEGER PRIMARY KEY, schedule TEXT NOT NULL)")
        rows = db.execute("SELECT id, data FROM plans").fetchall()
        sent = dict(db.execute("SELECT plan_id, schedule FROM reminders"))
    plans = [dict(json.loads(data), _id=pid) for pid, data in rows]
    return [p for p in due(plans, now) if sent.get(p["_id"]) != p["schedule"]]


def mark_sent(plan):
    with closing(connect()) as db:
        db.execute("CREATE TABLE IF NOT EXISTS reminders (plan_id INTEGER PRIMARY KEY, schedule TEXT NOT NULL)")
        db.execute("INSERT OR REPLACE INTO reminders(plan_id, schedule) VALUES (?, ?)",
                   (plan["_id"], plan["schedule"]))
        db.commit()


def send(plan, token, chat_id):
    message = f"Pengingat rencana: {plan['product']} / {plan['variant']}\nJadwal: {plan['schedule']}"
    payload = json.dumps({"chat_id": chat_id, "text": message}).encode()
    request = Request(f"https://api.telegram.org/bot{token}/sendMessage",
                      data=payload, headers={"Content-Type": "application/json"})
    with urlopen(request, timeout=15) as response:
        result = json.load(response)
    if not result.get("ok"):
        raise ValueError("Telegram menolak pesan")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID")
    if not args.dry_run and not (token and chat_id):
        parser.error("Set TELEGRAM_BOT_TOKEN dan TELEGRAM_CHAT_ID")
    print("=== V2 Notification Service ===", flush=True)
    print("Mode:", "DRY RUN" if args.dry_run else "ONCE" if args.once else "MONITOR", flush=True)
    print("Timezone: WIB (UTC+07:00)", flush=True)
    try:
        while True:
            now = datetime.now(timezone.utc)
            with closing(connect()) as db:
                db.execute("CREATE TABLE IF NOT EXISTS reminders (plan_id INTEGER PRIMARY KEY, schedule TEXT NOT NULL)")
                rows = db.execute("SELECT id, data FROM plans").fetchall()
                sent = dict(db.execute("SELECT plan_id, schedule FROM reminders"))
            plans = [dict(json.loads(data), _id=pid) for pid, data in rows]
            ready = [p for p in due(plans, now) if sent.get(p["_id"]) != p["schedule"]]
            upcoming = sorted((p for p in plans if datetime.fromisoformat(p["schedule"]) > now),
                              key=lambda p: datetime.fromisoformat(p["schedule"]))
            print(f"\n[{now.astimezone(WIB):%Y-%m-%d %H:%M:%S} WIB] Total: {len(plans)} | Upcoming: {len(upcoming)} | Due: {len(ready)}", flush=True)
            if upcoming:
                next_plan = upcoming[0]
                when = datetime.fromisoformat(next_plan["schedule"]).astimezone(WIB)
                seconds = max(0, int((when - now).total_seconds()))
                days, seconds = divmod(seconds, 86400)
                hours, seconds = divmod(seconds, 3600)
                minutes, seconds = divmod(seconds, 60)
                print(f"Next: {next_plan['product']} | {when:%Y-%m-%d %H:%M} WIB | {days}d {hours:02}:{minutes:02}:{seconds:02}", flush=True)
            for plan in ready:
                if args.dry_run:
                    print("Due:", plan["_id"], plan["product"], flush=True)
                    continue
                try:
                    send(plan, token, chat_id)
                    mark_sent(plan)
                    print("Sent:", plan["_id"], flush=True)
                except (URLError, HTTPError, ValueError, OSError):
                    print("Notifikasi gagal; akan dicoba lagi pada pemeriksaan berikutnya.", flush=True)
            if not ready:
                print("Tidak ada notifikasi jatuh tempo.", flush=True)
            if args.once or args.dry_run:
                break
            print("Monitoring aktif; cek lagi dalam 30 detik.", flush=True)
            time.sleep(30)
    except KeyboardInterrupt:
        print("Reminder stopped")


if __name__ == "__main__":
    main()
