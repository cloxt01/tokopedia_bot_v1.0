# Telegram reminders

Create a bot with Telegram's BotFather and obtain your own chat ID. Keep the token private; never commit it. Start a chat with your bot first.

PowerShell (current session):
```powershell
$env:TELEGRAM_BOT_TOKEN="your-bot-token"
$env:TELEGRAM_CHAT_ID="your-chat-id"
python v2/notify.py --dry-run
python v2/notify.py
```

The worker checks local plans every 30 seconds and sends a reminder when their schedule has passed. Keep the process running. Use --once to check once. Dry run does not send or mark reminders. Existing overdue plans are also eligible. A successful send is recorded in SQLite to avoid normal repeat sends; failed sends are retried. Changing the schedule makes a new reminder eligible. Run only one worker per database; a crash after sending but before recording can cause a duplicate. This is a local prototype, not a guaranteed delivery service.

No marketplace connection or automatic purchase is performed. Keep the dashboard and worker using the same local database.
